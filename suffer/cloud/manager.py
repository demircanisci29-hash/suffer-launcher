"""Facade used by the UI: configuration, sign-in (token kept in the secret store), sync, conflicts and backups."""
from __future__ import annotations
import os
import tempfile
import threading
from pathlib import Path
from typing import Callable, Optional

import requests

from ..accounts.secrets import SecretStore
from .backups import download_and_restore, list_worlds, make_archive, upload_backup
from .client import CloudClient, CloudError, normalize_url
from .state import SyncState
from .sync import LocalData, SyncEngine, SyncResult

TOKEN_KEY = "cloud_token"


class CloudManager:
    def __init__(self, settings, secrets: SecretStore, state_path: Path, local: LocalData, session: Optional[requests.Session] = None,
                 env=os.environ):
        self.settings, self.secrets, self.local, self.session, self.env = settings, secrets, local, session, env
        self.state = SyncState(state_path)
        self._client: Optional[CloudClient] = None
        self._lock = threading.Lock()                         # one sync at a time

    # ------------------------------------------------------------ configuration
    def url(self) -> str:
        return (self.env.get("SUFFER_CLOUD_URL") or self.settings.cloud_url or "").strip()

    @property
    def configured(self) -> bool:
        return bool(self.url())

    @property
    def signed_in(self) -> bool:
        return bool(self.secrets.get(TOKEN_KEY))

    def enabled(self) -> tuple:
        s = self.settings
        return tuple(c for c, on in (("settings", s.cloud_sync_settings), ("instances", s.cloud_sync_instances), ("profiles", s.cloud_sync_profiles)) if on)

    def client(self) -> CloudClient:
        if not self.configured:
            raise CloudError("Suffer Cloud is not configured. Enter your server address first.")
        if self._client is None or self._client.base != normalize_url(self.url()):
            self._client = CloudClient(self.url(), self.secrets.get(TOKEN_KEY) or "", self.state.device_id, session=self.session)
        else:
            self._client.set_token(self.secrets.get(TOKEN_KEY) or "")
        return self._client

    # ------------------------------------------------------------ account
    def _signed(self, email: str, d: dict):
        if self.settings.cloud_email and self.settings.cloud_email.lower() != email.lower():
            self.state.reset_account()                         # a different cloud account: never mix two accounts' sync state
        self.secrets.set(TOKEN_KEY, d["token"])
        self.settings.cloud_email = email.lower()

    def register(self, email: str, password: str) -> dict:
        c = self.client(); d = c.register(email, password); self._signed(email, d); return c.account()

    def login(self, email: str, password: str) -> dict:
        c = self.client(); d = c.login(email, password); self._signed(email, d); return c.account()

    def logout(self):
        try:
            if self.signed_in:
                self.client().logout()
        except CloudError:
            pass                                               # offline logout: the token is still dropped locally
        self.secrets.delete(TOKEN_KEY)
        self._client = None

    def account(self) -> dict:
        return self.client().account()

    def delete_account(self, password: str):
        self.client().delete_account(password)
        self.secrets.delete(TOKEN_KEY); self.state.reset_account(); self.settings.cloud_email = ""

    # ------------------------------------------------------------ sync
    def sync(self) -> SyncResult:
        if not self.signed_in:
            r = SyncResult(); r.errors.append("Sign in to Suffer Cloud first."); r.needs_login = True; return r
        with self._lock:
            res = SyncEngine(self.client(), self.state, self.local).sync(self.enabled())
        if res.needs_login:
            self.secrets.delete(TOKEN_KEY)                     # expired/revoked token: ask for a fresh sign-in
        return res

    def pending(self) -> int:
        """Local changes not yet in the cloud (the offline queue). Needs no network and no client."""
        return SyncEngine(None, self.state, self.local).pending_count(self.enabled()) if self.enabled() else 0

    def conflicts(self) -> list:
        return SyncEngine(None, self.state, self.local).conflicts()

    def engine(self) -> SyncEngine:
        return SyncEngine(self.client(), self.state, self.local)

    def resolve(self, key: str, choice: str) -> str:
        with self._lock:
            return self.engine().resolve(key, choice)

    # ------------------------------------------------------------ backups
    def create_backup(self, inst, instance_dir: Path, kind: str, worlds: list[str], label: str, max_bytes: int = 512 * 1024 ** 2,
                      progress: Callable[[int, str], None] | None = None, cancel=None) -> str:
        with tempfile.TemporaryDirectory(prefix="suffer-cloud-") as td:
            z = make_archive(instance_dir, inst.name, inst.mc_version, inst.loader, kind, worlds, Path(td) / "backup.zip", max_bytes,
                             (lambda d, t, f: progress(int(50 * d / max(t, 1)), f"Packing {f}")) if progress else None, cancel)
            return upload_backup(self.client(), z, label or f"{inst.name} {kind}", inst.id, kind,
                                 {"instance_name": inst.name, "mc_version": inst.mc_version, "loader": inst.loader, "worlds": worlds},
                                 (lambda a, b: progress(50 + int(50 * a / max(b, 1)), "Uploading")) if progress else None)

    def list_backups(self) -> list:
        return self.client().list_backups()

    def delete_backup(self, backup_id: str):
        self.client().delete_backup(backup_id)

    def restore_backup(self, backup: dict, instance_dir: Path, progress=None, cancel=None) -> Path:
        with tempfile.TemporaryDirectory(prefix="suffer-cloud-") as td:
            return download_and_restore(self.client(), backup, instance_dir, Path(td),
                                        (lambda d, t, f: progress(int(100 * d / max(t, 1)), f)) if progress else None, cancel)

    @staticmethod
    def worlds_of(instance_dir: Path) -> list[str]:
        return list_worlds(instance_dir)
