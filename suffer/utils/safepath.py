"""Path-safety helpers: no write outside an intended base directory, no zip-slip."""
from __future__ import annotations
import stat
import zipfile
from pathlib import Path
from typing import Callable


class UnsafePathError(ValueError):
    pass


def safe_join(base: Path | str, *parts: str) -> Path:
    base_r = Path(base).resolve()
    target = base_r.joinpath(*parts).resolve()
    if target != base_r and base_r not in target.parents:
        raise UnsafePathError(f"Path escapes base directory: {'/'.join(parts)!r}")
    return target


def safe_extract_zip(zf: zipfile.ZipFile, dest: Path | str, skip: Callable[[str], bool] = lambda n: False,
                     max_total: int = 2 * 1024 ** 3) -> list[Path]:
    """Extract with traversal / symlink / zip-bomb protection. Raises UnsafePathError on a hostile entry."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    total, out = 0, []
    for info in zf.infolist():
        name = info.filename
        if skip(name):
            continue
        mode = (info.external_attr >> 16) & 0o170000
        if mode == stat.S_IFLNK:
            raise UnsafePathError(f"Symlink entry in archive: {name!r}")
        target = safe_join(dest, name)              # raises on ../ or absolute paths
        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        total += info.file_size
        if total > max_total:
            raise UnsafePathError("Archive too large (possible zip bomb)")
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(target, "wb") as dst:
            while chunk := src.read(1 << 16):
                dst.write(chunk)
        out.append(target)
    return out
