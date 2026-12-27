"""Secure local secret storage (refresh tokens, Minecraft access tokens). Passwords are never handled at all.

Backends, best first:
  * DpapiSecretStore  - Windows: encrypted with the user's Windows login (CryptProtectData); file holds ciphertext only
  * KeyringSecretStore - macOS Keychain / Linux Secret Service / Windows Credential Manager (if `keyring` is installed)
  * MemorySecretStore  - nothing persistent is available: secrets live in RAM only (user signs in again next start)
Tokens are never written in plaintext."""
from __future__ import annotations
import base64
import json
import logging
import os
import sys
import threading
from pathlib import Path
from typing import Optional, Protocol

log = logging.getLogger(__name__)


class SecretStore(Protocol):
    persistent: bool
    description: str

    def get(self, key: str) -> Optional[str]: ...
    def set(self, key: str, value: str) -> None: ...
    def delete(self, key: str) -> None: ...


class MemorySecretStore:
    persistent = False
    description = "memory only (no secure storage available; you will have to sign in again after restarting)"

    def __init__(self):
        self._d: dict[str, str] = {}

    def get(self, key): return self._d.get(key)
    def set(self, key, value): self._d[key] = value
    def delete(self, key): self._d.pop(key, None)


class WindowsDpapi:
    """CryptProtectData / CryptUnprotectData through ctypes (no third-party dependency). Windows only."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        class BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
        self._ct, self._BLOB = ctypes, BLOB
        self._crypt32, self._kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32   # type: ignore[attr-defined]

    def _call(self, fn, data: bytes) -> bytes:
        ct, BLOB = self._ct, self._BLOB
        buf = ct.create_string_buffer(data, len(data))
        bin_ = BLOB(len(data), ct.cast(buf, ct.POINTER(ct.c_char)))
        bout = BLOB()
        if not fn(ct.byref(bin_), None, None, None, None, 0x1, ct.byref(bout)):          # CRYPTPROTECT_UI_FORBIDDEN
            raise ct.WinError()                                                          # type: ignore[attr-defined]
        try:
            return ct.string_at(bout.pbData, bout.cbData)
        finally:
            self._kernel32.LocalFree(bout.pbData)

    def encrypt(self, data: bytes) -> bytes:
        return self._call(self._crypt32.CryptProtectData, data)

    def decrypt(self, data: bytes) -> bytes:
        return self._call(self._crypt32.CryptUnprotectData, data)


class EncryptedFileSecretStore:
    """JSON file {key: base64(ciphertext)} with a pluggable cipher (encrypt/decrypt bytes). Atomic writes, 0600 on POSIX."""
    persistent = True

    def __init__(self, path: Path, cipher, description: str = "encrypted file"):
        self.path, self.cipher, self.description = Path(path), cipher, description
        self._lock = threading.Lock()

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        if os.name != "nt":
            os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)

    def get(self, key):
        with self._lock:
            blob = self._load().get(key)
        if blob is None:
            return None
        try:
            return self.cipher.decrypt(base64.b64decode(blob)).decode("utf-8")
        except Exception:  # noqa: BLE001 - wrong user / corrupt entry: behave as "not stored"
            log.warning("could not decrypt stored secret %r", key.split(":")[0])
            return None

    def set(self, key, value):
        with self._lock:
            data = self._load()
            data[key] = base64.b64encode(self.cipher.encrypt(value.encode("utf-8"))).decode("ascii")
            self._save(data)

    def delete(self, key):
        with self._lock:
            data = self._load()
            if data.pop(key, None) is not None:
                self._save(data)


class KeyringSecretStore:
    persistent = True
    description = "operating-system keychain"
    SERVICE = "SufferLauncher"

    def __init__(self, keyring_module=None):
        import keyring as kr
        self.kr = keyring_module or kr

    def get(self, key): return self.kr.get_password(self.SERVICE, key)
    def set(self, key, value): self.kr.set_password(self.SERVICE, key, value)

    def delete(self, key):
        try:
            self.kr.delete_password(self.SERVICE, key)
        except Exception:  # noqa: BLE001
            pass


def default_secret_store(data_dir: Path) -> SecretStore:
    if sys.platform == "win32":
        try:
            return EncryptedFileSecretStore(Path(data_dir) / "secrets.dat", WindowsDpapi(),
                                            "Windows data protection (encrypted for your Windows user)")
        except Exception:  # noqa: BLE001
            log.exception("Windows DPAPI unavailable")
    try:
        import keyring
        from keyring.backends import fail
        if not isinstance(keyring.get_keyring(), fail.Keyring):
            return KeyringSecretStore()
    except Exception:  # noqa: BLE001
        pass
    log.warning("no secure credential storage available; Microsoft tokens will be kept in memory only")
    return MemorySecretStore()
