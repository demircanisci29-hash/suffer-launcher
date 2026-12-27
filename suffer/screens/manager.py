"""Screenshot management (Qt-free). Destructive operations validate every path against the screenshots folder."""
from __future__ import annotations
import datetime as dt
import shutil
from dataclasses import dataclass
from pathlib import Path

from ..utils.safepath import UnsafePathError, safe_join

EXTS = (".png", ".jpg", ".jpeg")


class ScreenshotError(Exception):
    pass


@dataclass(frozen=True)
class Shot:
    path: Path
    name: str
    modified: dt.datetime
    size: int


def shots_dir(instance_dir: Path) -> Path:
    return Path(instance_dir) / "screenshots"


def list_screenshots(instance_dir: Path) -> list[Shot]:
    d = shots_dir(instance_dir)
    out = []
    if d.is_dir():
        for p in d.iterdir():
            if p.suffix.lower() in EXTS and p.is_file() and not p.is_symlink():
                st = p.stat()
                out.append(Shot(p, p.name, dt.datetime.fromtimestamp(st.st_mtime), st.st_size))
    return sorted(out, key=lambda s: s.modified, reverse=True)


def _inside(instance_dir: Path, path: Path) -> Path:
    try:
        p = safe_join(shots_dir(instance_dir), Path(path).name)
    except UnsafePathError as e:
        raise ScreenshotError(str(e)) from e
    if Path(path).resolve() != p or p.suffix.lower() not in EXTS:
        raise ScreenshotError(f"Not a screenshot of this instance: {Path(path).name}")
    return p


def unique_path(folder: Path, name: str) -> Path:
    p = Path(folder) / Path(name).name
    n = 1
    while p.exists():
        p = Path(folder) / f"{Path(name).stem} ({n}){Path(name).suffix}"; n += 1
    return p


def export_screenshots(instance_dir: Path, paths: list[Path], dest_dir: Path) -> list[Path]:
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for src in paths:
        p = _inside(instance_dir, src)
        target = unique_path(dest_dir, p.name)                              # never overwrites existing files
        shutil.copyfile(p, target)
        out.append(target)
    return out


def delete_screenshots(instance_dir: Path, paths: list[Path]) -> int:
    checked = [_inside(instance_dir, p) for p in paths]                     # validate everything before deleting anything
    n = 0
    for p in checked:
        p.unlink(missing_ok=True)
        n += 1
    return n
