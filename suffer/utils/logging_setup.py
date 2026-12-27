"""Logging with secret redaction. Tokens/passwords must never reach a log file or the console."""
from __future__ import annotations
import logging
import re
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

_PATTERNS = [
    re.compile(r"(--accessToken\s+)\S+", re.I),
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-~+/=]+", re.I),
    re.compile(r"((?:access_token|refresh_token|accessToken|id_token|client_secret|password|xsts_token|"
               r"authorization|\"Token\")[\"']?\s*[:=]\s*[\"']?)[^\s\"',}&]+", re.I),
]
_secrets: set[str] = set()
_lock = threading.Lock()


def register_secret(value: str) -> None:
    if value and len(value) >= 8:
        with _lock:
            _secrets.add(value)


def redact(text: str, extra=()) -> str:
    for p in _PATTERNS:
        text = p.sub(lambda m: m.group(1) + "***", text)
    with _lock:
        known = list(_secrets)
    for s in list(extra) + known:
        if s and len(s) >= 8:
            text = text.replace(s, "***")
    return text


def redact_command(cmd: list[str]) -> list[str]:
    out, hide = [], False
    for a in cmd:
        out.append("***" if hide else a)
        hide = a == "--accessToken"
    return out


class RedactingFormatter(logging.Formatter):
    def format(self, record):          # also covers exception tracebacks
        return redact(super().format(record))


def setup_logging(level: str = "INFO", log_dir: Path | None = None, console: bool = True) -> Path | None:
    root = logging.getLogger()
    for h in list(root.handlers):
        if getattr(h, "_suffer", False):
            root.removeHandler(h)
    root.setLevel(getattr(logging, str(level).upper(), logging.INFO))
    fmt = RedactingFormatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    path = None
    if log_dir:
        log_dir.mkdir(parents=True, exist_ok=True)
        path = log_dir / "launcher.log"
        fh = RotatingFileHandler(path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt); fh._suffer = True; root.addHandler(fh)
    if console:
        ch = logging.StreamHandler(sys.stderr)
        ch.setFormatter(fmt); ch._suffer = True; root.addHandler(ch)
    return path
