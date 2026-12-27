from __future__ import annotations
import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import defaultdict, deque

SCRYPT = dict(n=2 ** 14, r=8, p=1, dklen=32)
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}$")
_DUMMY_SALT = b"\x00" * 16


def hash_password(password: str, salt: bytes | None = None) -> tuple[bytes, bytes]:
    salt = salt or secrets.token_bytes(16)
    return salt, hashlib.scrypt(password.encode("utf-8"), salt=salt, **SCRYPT)


def verify_password(password: str, salt: bytes, expected: bytes) -> bool:
    return hmac.compare_digest(hashlib.scrypt(password.encode("utf-8"), salt=salt, **SCRYPT), expected)


def burn_time(password: str) -> None:
    """Unknown e-mail: spend the same time as a real check so response time does not reveal which e-mails exist."""
    hashlib.scrypt(password.encode("utf-8"), salt=_DUMMY_SALT, **SCRYPT)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()          # only the hash is stored server-side


def valid_email(e: str) -> bool:
    return bool(e) and len(e) <= 254 and bool(EMAIL_RE.match(e))


def password_problem(p: str) -> str | None:
    if not isinstance(p, str) or len(p) < 10:
        return "The password must be at least 10 characters long."
    if len(p) > 200:
        return "The password is too long."
    if len(set(p)) < 4:
        return "The password is too simple."
    return None


class SlidingLimiter:
    """In-memory failure counter: `limit` events per `window` seconds per key."""

    def __init__(self, limit: int, window: float, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._d: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _trim(self, q: deque):
        now = self.clock()
        while q and now - q[0] > self.window:
            q.popleft()

    def blocked(self, key: str) -> float:
        """Seconds until allowed again (0 = not blocked)."""
        with self._lock:
            q = self._d[key]
            self._trim(q)
            return max(0.0, self.window - (self.clock() - q[0])) if len(q) >= self.limit else 0.0

    def hit(self, key: str):
        with self._lock:
            q = self._d[key]
            self._trim(q)
            q.append(self.clock())

    def reset(self, key: str):
        with self._lock:
            self._d.pop(key, None)
