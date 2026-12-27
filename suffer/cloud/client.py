"""HTTP client for Suffer Cloud. HTTPS is required except for loopback development servers."""
from __future__ import annotations
import hashlib
import ipaddress
import os
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlparse

import requests

from .. import __version__
from ..utils.logging_setup import register_secret

Progress = Callable[[int, int], None]


class CloudError(Exception):
    """Message is always readable and never contains tokens/passwords."""

    def __init__(self, message: str, code: str = "", status: int = 0, needs_login: bool = False):
        super().__init__(message)
        self.code, self.status, self.needs_login = code, status, needs_login


class CloudOffline(CloudError):
    """The server could not be reached (as opposed to rejecting a request)."""


def normalize_url(url: str, allow_insecure: bool = False) -> str:
    u = urlparse((url or "").strip())
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise CloudError("Enter the cloud server address, e.g. https://cloud.example.com")
    host = u.hostname.lower()
    loopback = host == "localhost"
    try:
        loopback = loopback or ipaddress.ip_address(host).is_loopback
    except ValueError:
        pass
    if u.scheme != "https" and not (loopback or allow_insecure):
        raise CloudError("The cloud server must use https:// (plain http is only allowed for localhost development).")
    return f"{u.scheme}://{u.netloc}{u.path.rstrip('/')}"


class _Reader:
    """File wrapper that reports upload progress and gives requests a length (so it streams instead of buffering)."""

    def __init__(self, f, size: int, cb: Optional[Progress]):
        self.f, self.size, self.sent, self.cb = f, size, 0, cb

    def __len__(self):
        return self.size

    def read(self, n=-1):
        b = self.f.read(n)
        self.sent += len(b)
        if self.cb:
            self.cb(self.sent, self.size)
        return b


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


class CloudClient:
    def __init__(self, base_url: str, token: str = "", device_id: str = "", allow_insecure: bool = False,
                 session: Optional[requests.Session] = None, timeout: float = 20.0):
        self.base = normalize_url(base_url, allow_insecure)
        self.token, self.device_id, self.timeout = token, device_id, timeout
        self.s = session or requests.Session()
        self.s.headers["User-Agent"] = f"SufferLauncher/{__version__}"
        if token:
            register_secret(token)

    def set_token(self, token: str):
        self.token = token
        if token:
            register_secret(token)

    # ------------------------------------------------------------ http
    def _req(self, method: str, path: str, *, ok=(200, 201), stream=False, **kw):
        headers = kw.pop("headers", {})
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            r = self.s.request(method, self.base + path, headers=headers, timeout=self.timeout, stream=stream, **kw)
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            raise CloudOffline("Cannot reach the cloud server. Changes are kept and will sync when it is back.") from e
        except requests.RequestException as e:
            raise CloudError(f"Cloud request failed ({type(e).__name__}).") from e
        if r.status_code in ok:
            return r
        try:
            d = r.json()
        except ValueError:
            d = {}
        code, msg = d.get("error", ""), d.get("message") or f"The cloud server answered with an error ({r.status_code})."
        if r.status_code == 401 and code == "unauthorized":
            raise CloudError(msg, code, 401, needs_login=True)
        if r.status_code == 429 and r.headers.get("Retry-After"):
            msg += f" (try again in {r.headers['Retry-After']} s)"
        raise CloudError(msg, code, r.status_code)

    # ------------------------------------------------------------ public api
    def health(self) -> dict:
        return self._req("GET", "/v1/health").json()

    def register(self, email: str, password: str) -> dict:
        d = self._req("POST", "/v1/auth/register", json={"email": email, "password": password, "device_id": self.device_id}).json()
        self.set_token(d["token"]); return d

    def login(self, email: str, password: str) -> dict:
        d = self._req("POST", "/v1/auth/login", json={"email": email, "password": password, "device_id": self.device_id}).json()
        self.set_token(d["token"]); return d

    def logout(self):
        try:
            self._req("POST", "/v1/auth/logout")
        finally:
            self.token = ""

    def account(self) -> dict:
        return self._req("GET", "/v1/account").json()

    def delete_account(self, password: str):
        self._req("DELETE", "/v1/account", json={"password": password}); self.token = ""

    def changes(self, since: int, limit: int = 500) -> dict:
        return self._req("GET", "/v1/sync/changes", params={"since": since, "limit": limit}).json()

    def push(self, ops: list) -> list:
        return self._req("POST", "/v1/sync/push", json={"device_id": self.device_id, "ops": ops}).json()["results"]

    # ------------------------------------------------------------ blobs / backups
    def put_blob(self, path: Path, progress: Optional[Progress] = None) -> str:
        path = Path(path)
        sha, size = file_sha256(path), path.stat().st_size
        with open(path, "rb") as f:
            self._req("PUT", f"/v1/blobs/{sha}", data=_Reader(f, size, progress), headers={"Content-Length": str(size), "Content-Type": "application/octet-stream"})
        return sha

    def get_blob(self, sha256: str, dest: Path, progress: Optional[Progress] = None, max_bytes: int = 4 * 1024 ** 3) -> Path:
        dest = Path(dest)
        tmp = dest.with_name(dest.name + ".part")
        h, got = hashlib.sha256(), 0
        r = self._req("GET", f"/v1/blobs/{sha256}", stream=True)
        total = int(r.headers.get("Content-Length") or 0)
        try:
            with r, open(tmp, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    got += len(chunk)
                    if got > max_bytes:
                        raise CloudError("The backup is larger than the allowed size.")
                    h.update(chunk); f.write(chunk)
                    if progress:
                        progress(got, total)
            if h.hexdigest() != sha256:
                raise CloudError("The downloaded backup is corrupted (checksum mismatch) and was discarded.")
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
        return dest

    def create_backup(self, name: str, instance_id: str, kind: str, sha256: str, meta: dict) -> str:
        return self._req("POST", "/v1/backups", json={"name": name, "instance_id": instance_id, "kind": kind, "blob_sha256": sha256, "meta": meta}).json()["id"]

    def list_backups(self) -> list:
        return self._req("GET", "/v1/backups").json()["backups"]

    def delete_backup(self, backup_id: str):
        self._req("DELETE", f"/v1/backups/{backup_id}")
