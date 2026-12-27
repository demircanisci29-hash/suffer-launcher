"""Account list (non-secret metadata in accounts.json) + secrets in the SecretStore + session resolution."""
from __future__ import annotations
import json
import logging
import os
import threading
import time
from dataclasses import dataclass, asdict, fields
from pathlib import Path
from typing import Callable, Optional

import requests
from urllib.parse import urlparse

from .microsoft import AuthError, DeviceCode, MicrosoftAuth
from .secrets import SecretStore
from .session import AuthSession, offline_session, offline_uuid, valid_offline_name
from ..utils.logging_setup import register_secret

log = logging.getLogger(__name__)
REFRESH_MARGIN = 120          # renew the Minecraft token this many seconds before it expires


@dataclass
class Account:
    id: str
    type: str                  # "microsoft" | "offline"
    username: str
    uuid: str
    added: float = 0.0
    last_used: float = 0.0
    needs_login: bool = False
    skin_file: str = ""        # cached skin png (not secret)

    @property
    def is_offline(self) -> bool:
        return self.type == "offline"

    @property
    def kind_label(self) -> str:
        return "Offline" if self.is_offline else "Microsoft"


class AccountStore:
    """accounts.json holds NO tokens - only names, uuids and flags."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.accounts: list[Account] = []
        self.active_id: str = ""
        self._lock = threading.RLock()
        self.load()

    def load(self):
        with self._lock:
            self.accounts, self.active_id = [], ""
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return
            known = {f.name for f in fields(Account)}
            for d in data.get("accounts", []) if isinstance(data, dict) else []:
                try:
                    self.accounts.append(Account(**{k: v for k, v in d.items() if k in known}))
                except TypeError:
                    continue
            self.active_id = data.get("active", "") if isinstance(data, dict) else ""
            if self.active_id and not self.get(self.active_id):
                self.active_id = ""

    def save(self):
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"active": self.active_id, "accounts": [asdict(a) for a in self.accounts]}, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)

    def get(self, aid: str) -> Optional[Account]:
        return next((a for a in self.accounts if a.id == aid), None)

    def active(self) -> Optional[Account]:
        return self.get(self.active_id)

    def upsert(self, acc: Account, make_active: bool = False) -> Account:
        with self._lock:
            old = self.get(acc.id)
            if old:
                acc.added = old.added
                self.accounts[self.accounts.index(old)] = acc
            else:
                acc.added = acc.added or time.time()
                self.accounts.append(acc)
            if make_active or not self.active_id:
                self.active_id = acc.id
            self.save()
            return acc

    def set_active(self, aid: str):
        with self._lock:
            if self.get(aid):
                self.active_id = aid
                self.save()

    def remove(self, aid: str):
        with self._lock:
            acc = self.get(aid)
            if acc:
                self.accounts.remove(acc)
                if self.active_id == aid:
                    self.active_id = self.accounts[0].id if self.accounts else ""
                self.save()


class AccountManager:
    def __init__(self, store: AccountStore, secrets: SecretStore, auth_factory: Callable[[], MicrosoftAuth] | None = None,
                 now: Callable[[], float] = time.time, skin_dir: Path | None = None, http_get=requests.get):
        self.store, self.secrets, self.auth_factory, self.now = store, secrets, auth_factory, now
        self.skin_dir = Path(skin_dir) if skin_dir else None
        self.http_get = http_get

    # ------------------------------------------------------------ offline
    def add_offline(self, name: str, make_active: bool = False) -> Account:
        if not valid_offline_name(name):
            raise AuthError("Offline usernames must be 3-16 characters: letters, digits and underscore.")
        acc = Account(f"offline:{name.lower()}", "offline", name, offline_uuid(name))
        return self.store.upsert(acc, make_active)

    # ------------------------------------------------------------ microsoft
    def _need_auth(self) -> MicrosoftAuth:
        if self.auth_factory is None:
            raise AuthError("Microsoft sign-in is not configured (no application ID).")
        return self.auth_factory()

    def _save_secrets(self, aid: str, refresh: str, mc_token: str, expires_at: float):
        self.secrets.set(f"account:{aid}", json.dumps({"refresh_token": refresh, "mc_token": mc_token, "mc_expires_at": expires_at}))

    def login_microsoft(self, on_code: Callable[[DeviceCode], None], cancel: Optional[threading.Event] = None,
                        interval_scale: float = 1.0) -> Account:
        auth = self._need_auth()
        dc = auth.request_device_code()
        on_code(dc)
        ms = auth.poll_for_token(dc, cancel, interval_scale)
        mc = auth.minecraft_login(ms.access_token)
        acc = Account(mc.uuid, "microsoft", mc.username, mc.uuid, last_used=self.now())
        self._save_secrets(acc.id, ms.refresh_token, mc.access_token, mc.expires_at)       # secrets first, metadata second
        self._fetch_skin(acc, mc.skin_url)
        return self.store.upsert(acc, make_active=True)

    SKIN_HOST = "textures.minecraft.net"

    def _fetch_skin(self, acc: Account, url: str):
        """Cache the skin for the account list. Only Mojang's texture host, always over https, small real PNGs only."""
        if not (url and self.skin_dir):
            return
        u = urlparse(url)
        if (u.hostname or "").lower() != self.SKIN_HOST or u.scheme not in ("http", "https"):
            return
        safe_url = f"https://{self.SKIN_HOST}{u.path}"             # the API often returns http:// - upgrade it
        try:
            r = self.http_get(safe_url, timeout=10, stream=True)
            data = r.raw.read(1_000_000 + 1, decode_content=True) if r.status_code == 200 else b""
            if 0 < len(data) <= 1_000_000 and data[:8] == b"\x89PNG\r\n\x1a\n":          # only keep a real, small PNG
                self.skin_dir.mkdir(parents=True, exist_ok=True)
                p = self.skin_dir / f"{acc.uuid}.png"
                p.write_bytes(data)
                acc.skin_file = str(p)
        except (requests.RequestException, OSError):
            pass

    # ------------------------------------------------------------ sessions
    def session_for(self, aid: str) -> AuthSession:
        acc = self.store.get(aid)
        if acc is None:
            raise AuthError("The selected account no longer exists.")
        if acc.is_offline:
            return offline_session(acc.username)
        raw = self.secrets.get(f"account:{acc.id}")
        try:
            blob = json.loads(raw) if raw else {}
        except ValueError:
            blob = {}
        if not blob.get("refresh_token"):
            acc.needs_login = True; self.store.upsert(acc)
            raise AuthError(f"Please sign in again with {acc.username}'s Microsoft account.", needs_login=True)
        tok, exp = blob.get("mc_token", ""), float(blob.get("mc_expires_at", 0))
        if not tok or exp - self.now() <= REFRESH_MARGIN:
            auth = self._need_auth()
            try:
                ms = auth.refresh(blob["refresh_token"])
                mc = auth.minecraft_login(ms.access_token)
            except AuthError as e:
                if e.needs_login:
                    acc.needs_login = True; self.store.upsert(acc)
                raise
            self._save_secrets(acc.id, ms.refresh_token, mc.access_token, mc.expires_at)  # refresh tokens rotate
            tok = mc.access_token
            acc.username, acc.needs_login, acc.last_used = mc.username, False, self.now()
            self.store.upsert(acc)
        else:
            register_secret(tok)
            acc.last_used = self.now(); self.store.upsert(acc)
        return AuthSession(acc.username, acc.uuid, tok, "msa")

    def remove(self, aid: str):
        self.secrets.delete(f"account:{aid}")
        acc = self.store.get(aid)
        if acc and acc.skin_file:
            try:
                Path(acc.skin_file).unlink(missing_ok=True)
            except OSError:
                pass
        self.store.remove(aid)


def ensure_default_account(manager: AccountManager, legacy_offline_name: str = "Player") -> Optional[Account]:
    """First start / upgrade from 0.3-0.4dev: there is no account yet -> create an offline one so Play keeps working."""
    if manager.store.accounts:
        return None
    try:
        return manager.add_offline(legacy_offline_name, make_active=True)
    except AuthError:
        return manager.add_offline("Player", make_active=True)
