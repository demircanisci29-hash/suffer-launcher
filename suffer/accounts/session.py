"""What the game needs to authenticate. Phase 4 adds real Microsoft accounts on top of this."""
from __future__ import annotations
import hashlib
import re
import uuid
from dataclasses import dataclass

_NAME_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")


@dataclass(frozen=True)
class AuthSession:
    username: str
    uuid: str                     # dashed
    access_token: str
    user_type: str                # "msa" | "legacy"
    client_id: str = ""
    xuid: str = ""
    is_offline: bool = False

    def __repr__(self) -> str:    # never leak the token through repr()/logging
        return f"AuthSession(username={self.username!r}, uuid={self.uuid!r}, offline={self.is_offline}, token=***)"


def valid_offline_name(name: str) -> bool:
    return bool(_NAME_RE.match(name or ""))


def offline_uuid(name: str) -> str:
    """Same algorithm as Java's UUID.nameUUIDFromBytes("OfflinePlayer:<name>") (what servers use in offline mode)."""
    b = bytearray(hashlib.md5(("OfflinePlayer:" + name).encode("utf-8")).digest())
    b[6] = (b[6] & 0x0F) | 0x30
    b[8] = (b[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(b)))


def offline_session(name: str) -> AuthSession:
    if not valid_offline_name(name):
        raise ValueError("Offline usernames must be 3-16 characters: letters, digits and underscore")
    return AuthSession(name, offline_uuid(name), "0", "legacy", is_offline=True)
