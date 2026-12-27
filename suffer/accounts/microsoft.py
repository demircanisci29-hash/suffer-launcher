"""Microsoft -> Xbox Live -> XSTS -> Minecraft Services authentication (OAuth 2.0 device-code flow).
Public client: NO client secret exists or is needed. The Azure application (client) id is configuration, not code, and
must be approved by Mojang (https://aka.ms/mce-reviewappid) before Minecraft Services accepts it."""
from __future__ import annotations
import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import requests

from ..utils.logging_setup import register_secret

log = logging.getLogger(__name__)
SCOPE = "XboxLive.signin offline_access"


class AuthError(Exception):
    """Message is always safe and readable to show to the user (never contains tokens)."""

    def __init__(self, message: str, needs_login: bool = False):
        super().__init__(message)
        self.needs_login = needs_login


@dataclass
class MsEndpoints:
    device_code: str = "https://login.microsoftonline.com/consumers/oauth2/v2.0/devicecode"
    token: str = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
    xbl: str = "https://user.auth.xboxlive.com/user/authenticate"
    xsts: str = "https://xsts.auth.xboxlive.com/xsts/authorize"
    mc_login: str = "https://api.minecraftservices.com/authentication/login_with_xbox"
    mc_profile: str = "https://api.minecraftservices.com/minecraft/profile"


@dataclass
class DeviceCode:
    user_code: str
    verification_uri: str
    device_code: str
    interval: float
    expires_in: float


@dataclass
class MsTokens:
    access_token: str
    refresh_token: str
    expires_in: float


@dataclass
class McLogin:
    access_token: str
    expires_at: float
    username: str
    uuid: str                 # dashed
    skin_url: str = ""


XERR = {
    2148916227: "This Microsoft account was banned from Xbox services.",
    2148916233: "This Microsoft account has no Xbox profile yet. Sign in once at xbox.com to create one, then try again.",
    2148916235: "Xbox services are not available in your country/region.",
    2148916236: "Xbox requires adult verification for this account (needed in some regions).",
    2148916237: "Xbox requires adult verification for this account (needed in some regions).",
    2148916238: "This is a child account. Add it to a Microsoft family group (and allow online play) to use Minecraft.",
}


def dashed(uuid_hex: str) -> str:
    h = uuid_hex.replace("-", "")
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}" if len(h) == 32 else uuid_hex


class MicrosoftAuth:
    def __init__(self, client_id: str, endpoints: MsEndpoints | None = None, session: Optional[requests.Session] = None,
                 now: Callable[[], float] = time.time, timeout: float = 20.0):
        if not client_id:
            raise AuthError("No Microsoft application (client) ID is configured.")
        self.client_id, self.ep, self.now, self.timeout = client_id, endpoints or MsEndpoints(), now, timeout
        self.session = session or requests.Session()

    # ------------------------------------------------------------ helpers
    def _req(self, method: str, url: str, **kw):
        try:
            return self.session.request(method, url, timeout=self.timeout, **kw)
        except requests.RequestException as e:
            raise AuthError(f"Could not reach the sign-in service ({type(e).__name__}). Check your internet connection.") from e

    @staticmethod
    def _json(r) -> dict:
        try:
            d = r.json()
            return d if isinstance(d, dict) else {}
        except ValueError:
            return {}

    # ------------------------------------------------------------ step 1: device code
    def request_device_code(self) -> DeviceCode:
        r = self._req("POST", self.ep.device_code, data={"client_id": self.client_id, "scope": SCOPE})
        d = self._json(r)
        if r.status_code != 200 or "device_code" not in d:
            desc = d.get("error_description", "")
            if "AADSTS70002" in desc or "AADSTS7000218" in desc:
                raise AuthError("The Azure app is not set up as a public client. In Azure → Authentication enable "
                                "“Allow public client flows”.")
            raise AuthError(f"Microsoft rejected the sign-in request ({r.status_code}). Check the application (client) ID.")
        return DeviceCode(d["user_code"], d.get("verification_uri", "https://www.microsoft.com/link"), d["device_code"],
                          float(d.get("interval", 5)), float(d.get("expires_in", 900)))

    def poll_for_token(self, dc: DeviceCode, cancel: Optional[threading.Event] = None, interval_scale: float = 1.0) -> MsTokens:
        interval = dc.interval
        deadline = self.now() + dc.expires_in
        cancel = cancel or threading.Event()
        while True:
            if cancel.wait(max(0.0, interval * interval_scale)):
                raise AuthError("Sign-in cancelled.")
            if self.now() > deadline:
                raise AuthError("The sign-in code expired. Start again.")
            r = self._req("POST", self.ep.token, data={"grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                                                      "client_id": self.client_id, "device_code": dc.device_code})
            d = self._json(r)
            if r.status_code == 200 and "access_token" in d:
                return self._tokens(d)
            err = d.get("error", "")
            if err == "authorization_pending":
                continue
            if err == "slow_down":
                interval += 5
                continue
            if err in ("expired_token", "code_expired"):
                raise AuthError("The sign-in code expired. Start again.")
            if err in ("authorization_declined", "access_denied"):
                raise AuthError("Sign-in was declined.")
            raise AuthError(f"Sign-in failed ({err or r.status_code}).")

    def refresh(self, refresh_token: str) -> MsTokens:
        r = self._req("POST", self.ep.token, data={"grant_type": "refresh_token", "client_id": self.client_id,
                                                  "refresh_token": refresh_token, "scope": SCOPE})
        d = self._json(r)
        if r.status_code == 200 and "access_token" in d:
            return self._tokens(d, fallback_refresh=refresh_token)
        if d.get("error") in ("invalid_grant", "interaction_required", "invalid_request"):
            raise AuthError("Your Microsoft session expired. Please sign in again.", needs_login=True)
        raise AuthError(f"Could not refresh the Microsoft session ({d.get('error') or r.status_code}).")

    @staticmethod
    def _tokens(d: dict, fallback_refresh: str = "") -> MsTokens:
        t = MsTokens(d["access_token"], d.get("refresh_token") or fallback_refresh, float(d.get("expires_in", 3600)))
        register_secret(t.access_token); register_secret(t.refresh_token)       # never reach a log
        return t

    # ------------------------------------------------------------ steps 2-5: Xbox -> XSTS -> Minecraft -> profile
    def minecraft_login(self, ms_access_token: str) -> McLogin:
        hdr = {"Accept": "application/json", "Content-Type": "application/json"}
        r = self._req("POST", self.ep.xbl, headers=hdr, json={"Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com",
                      "RpsTicket": "d=" + ms_access_token}, "RelyingParty": "http://auth.xboxlive.com", "TokenType": "JWT"})
        d = self._json(r)
        if r.status_code != 200 or "Token" not in d:
            raise AuthError(f"Xbox Live sign-in failed ({r.status_code}).")
        xbl = d["Token"]; register_secret(xbl)

        r = self._req("POST", self.ep.xsts, headers=hdr, json={"Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl]},
                      "RelyingParty": "rp://api.minecraftservices.com/", "TokenType": "JWT"})
        d = self._json(r)
        if r.status_code != 200 or "Token" not in d:
            code = d.get("XErr")
            raise AuthError(XERR.get(code, f"Xbox authorisation failed ({code or r.status_code})."))
        xsts, uhs = d["Token"], d["DisplayClaims"]["xui"][0]["uhs"]; register_secret(xsts)

        r = self._req("POST", self.ep.mc_login, headers=hdr, json={"identityToken": f"XBL3.0 x={uhs};{xsts}"})
        d = self._json(r)
        if r.status_code == 403:
            raise AuthError("Minecraft Services rejected this application (“Invalid app registration”). The Azure app id must be "
                            "approved by Mojang: https://aka.ms/mce-reviewappid")
        if r.status_code != 200 or "access_token" not in d:
            raise AuthError(f"Minecraft sign-in failed ({r.status_code}).")
        mc_token, expires = d["access_token"], float(d.get("expires_in", 86400)); register_secret(mc_token)

        r = self._req("GET", self.ep.mc_profile, headers={"Authorization": f"Bearer {mc_token}"})
        if r.status_code == 404:
            raise AuthError("This Microsoft account does not own Minecraft: Java Edition (no profile found).")
        d = self._json(r)
        if r.status_code != 200 or "id" not in d:
            raise AuthError(f"Could not read the Minecraft profile ({r.status_code}).")
        skins = [s for s in d.get("skins", []) if s.get("state") == "ACTIVE"] or d.get("skins", [])
        return McLogin(mc_token, self.now() + expires, d["name"], dashed(d["id"]), skins[0].get("url", "") if skins else "")
