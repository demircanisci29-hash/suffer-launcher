"""Minimal, defensive NBT reader (enough for level.dat). Bounded depth, size and list lengths; never raises on hostile input
other than NBTError."""
from __future__ import annotations
import gzip
import io
import struct
import zlib
from pathlib import Path

MAX_UNCOMPRESSED = 16 * 1024 * 1024
MAX_DEPTH = 48
MAX_LIST = 1_000_000


class NBTError(ValueError):
    pass


class _R:
    def __init__(self, data: bytes):
        self.b, self.i = data, 0

    def take(self, n: int) -> bytes:
        if n < 0 or self.i + n > len(self.b):
            raise NBTError("Truncated NBT data")
        v = self.b[self.i:self.i + n]
        self.i += n
        return v

    def unpack(self, fmt: str):
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))[0]

    def string(self) -> str:
        return self.take(self.unpack(">H")).decode("utf-8", "replace")


def _payload(r: _R, tag: int, depth: int):
    if depth > MAX_DEPTH:
        raise NBTError("NBT nested too deeply")
    if tag == 1: return r.unpack(">b")
    if tag == 2: return r.unpack(">h")
    if tag == 3: return r.unpack(">i")
    if tag == 4: return r.unpack(">q")
    if tag == 5: return r.unpack(">f")
    if tag == 6: return r.unpack(">d")
    if tag == 7:
        n = r.unpack(">i"); r.take(n); return f"<{n} bytes>"
    if tag == 8: return r.string()
    if tag == 9:
        t, n = r.unpack(">b"), r.unpack(">i")
        if n < 0 or n > MAX_LIST or (t == 0 and n > 0):
            raise NBTError("Invalid NBT list")
        return [_payload(r, t, depth + 1) for _ in range(n)]
    if tag == 10:
        out = {}
        while True:
            t = r.unpack(">b")
            if t == 0:
                return out
            name = r.string()                                   # NOTE: must be read BEFORE the payload (a[b()] = c() evaluates c() first)
            out[name] = _payload(r, t, depth + 1)
    if tag == 11:
        n = r.unpack(">i"); r.take(4 * n if 0 <= n <= MAX_LIST else -1); return f"<{n} ints>"
    if tag == 12:
        n = r.unpack(">i"); r.take(8 * n if 0 <= n <= MAX_LIST else -1); return f"<{n} longs>"
    raise NBTError(f"Unknown NBT tag {tag}")


def parse(data: bytes) -> dict:
    r = _R(data)
    if r.unpack(">b") != 10:
        raise NBTError("Not a compound NBT file")
    r.string()
    return _payload(r, 10, 0)


def read_gzip_nbt(path: Path) -> dict:
    try:
        with gzip.open(path, "rb") as f:
            raw = f.read(MAX_UNCOMPRESSED + 1)
    except (OSError, EOFError, zlib.error) as e:
        raise NBTError(f"Cannot read {Path(path).name}: {e}") from e
    if len(raw) > MAX_UNCOMPRESSED:
        raise NBTError("NBT file is unreasonably large")
    return parse(raw)
