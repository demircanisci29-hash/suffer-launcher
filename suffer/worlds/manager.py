"""World management (Qt-free). World data is only ever touched after explicit user action and, where files are replaced,
the originals are kept (undo folder) or a backup is made first."""
from __future__ import annotations
import datetime as dt
import json
import os
import re
import shutil
import stat
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from ..utils.safepath import UnsafePathError, safe_join
from .nbt import NBTError, read_gzip_nbt

Progress = Callable[[int, int, str], None]
BACKUP_META = "suffer-world-backup.json"
FORMAT = 1
MAX_ENTRIES, MAX_TOTAL = 400_000, 64 * 1024 ** 3
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
GAME_MODES = {0: "Survival", 1: "Creative", 2: "Adventure", 3: "Spectator"}


class WorldError(Exception):
    pass


class Cancelled(WorldError):
    pass


def _check(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled("Cancelled")


@dataclass
class WorldInfo:
    folder: str
    path: Path
    name: str
    version: str = ""
    game_mode: str = ""
    hardcore: bool = False
    last_played: Optional[dt.datetime] = None
    modified: Optional[dt.datetime] = None
    icon: Optional[Path] = None
    readable: bool = True

    @property
    def sort_key(self):
        return self.last_played or self.modified or dt.datetime.min


def read_world(path: Path) -> Optional[WorldInfo]:
    path = Path(path)
    lvl = path / "level.dat"
    if not lvl.is_file() or path.is_symlink():
        return None
    mtime = dt.datetime.fromtimestamp(lvl.stat().st_mtime)
    icon = path / "icon.png"
    info = WorldInfo(path.name, path, path.name, modified=mtime, icon=icon if icon.is_file() else None)
    try:
        data = read_gzip_nbt(lvl).get("Data", {})
        info.name = str(data.get("LevelName") or path.name)
        info.version = str((data.get("Version") or {}).get("Name", "")) if isinstance(data.get("Version"), dict) else ""
        info.game_mode = GAME_MODES.get(data.get("GameType"), "")
        info.hardcore = bool(data.get("hardcore", 0))
        lp = data.get("LastPlayed")
        if isinstance(lp, int) and lp > 0:
            info.last_played = dt.datetime.fromtimestamp(lp / 1000)
    except (NBTError, OSError, ValueError, OverflowError):
        info.readable = False                                   # still listed; the user can open/back it up
    return info


def list_worlds(instance_dir: Path) -> list[WorldInfo]:
    saves = Path(instance_dir) / "saves"
    out = []
    if saves.is_dir():
        for p in saves.iterdir():
            if p.is_dir() and (w := read_world(p)):
                out.append(w)
    return sorted(out, key=lambda w: w.sort_key, reverse=True)


def folder_size(path: Path) -> int:
    total = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
        for f in files:
            try:
                total += (Path(root) / f).stat().st_size
            except OSError:
                pass
    return total


def clean_name(name: str) -> str:
    n = _BAD.sub("_", name).strip(" .")[:100]
    return n or "World"


def unique_folder(saves: Path, name: str) -> str:
    base, n, cand = clean_name(name), 1, clean_name(name)
    while (saves / cand).exists():
        n += 1
        cand = f"{base} ({n})"
    return cand


def _world_dir(instance_dir: Path, folder: str) -> Path:
    try:
        p = safe_join(Path(instance_dir) / "saves", folder)
    except UnsafePathError as e:
        raise WorldError(str(e)) from e
    if p.parent != (Path(instance_dir) / "saves").resolve() or not (p / "level.dat").is_file():
        raise WorldError("That folder is not a Minecraft world.")
    return p


def _walk(base: Path):
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
        for f in files:
            p = Path(root) / f
            if f != "session.lock" and not p.is_symlink():
                yield p, p.relative_to(base).as_posix()


def _extract(z: zipfile.ZipFile, prefix: str, dest: Path, progress, cancel, strip: str = ""):
    infos = [i for i in z.infolist() if i.filename.startswith(prefix) and not i.is_dir()]
    if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_TOTAL:
        raise WorldError("The archive is too large.")
    for n, info in enumerate(infos):
        _check(cancel)
        if (info.external_attr >> 16) & 0o170000 == stat.S_IFLNK:
            raise WorldError(f"The archive contains a symbolic link and was rejected: {info.filename!r}")
        rel = info.filename[len(prefix):]
        try:
            target = safe_join(dest, rel)
        except UnsafePathError as e:
            raise WorldError(f"The archive contains an unsafe path and was rejected ({e}).") from e
        target.parent.mkdir(parents=True, exist_ok=True)
        with z.open(info) as s, open(target, "wb") as d:
            shutil.copyfileobj(s, d, 1 << 20)
        if progress:
            progress(n + 1, len(infos), rel)


# ---------------------------------------------------------------- backups
@dataclass
class WorldBackup:
    path: Path
    created: str
    size: int
    label: str
    level_name: str


def backup_world(instance_dir: Path, folder: str, backups_root: Path, label: str = "", progress: Optional[Progress] = None,
                 cancel: Optional[threading.Event] = None) -> Path:
    src = _world_dir(instance_dir, folder)
    dest_dir = Path(backups_root) / clean_name(folder)
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    lab = "".join(c for c in label if c.isalnum() or c in "-_ ")[:40].strip().replace(" ", "_")
    dest = dest_dir / (f"{stamp}-{lab}.zip" if lab else f"{stamp}.zip")
    n = 1
    while dest.exists():
        dest = dest_dir / f"{stamp}-{n}.zip"; n += 1
    info = read_world(src)
    files = list(_walk(src))
    tmp = dest.with_name(dest.name + ".part")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(BACKUP_META, json.dumps({"format": FORMAT, "world": folder, "level_name": info.name if info else folder, "label": label,
                                                "created": dt.datetime.now().isoformat(timespec="seconds")}))
            for i, (p, rel) in enumerate(files):
                _check(cancel)
                z.write(p, "files/" + rel)
                if progress:
                    progress(i + 1, len(files), rel)
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)
    return dest


def list_world_backups(backups_root: Path, folder: str) -> list[WorldBackup]:
    d = Path(backups_root) / clean_name(folder)
    out = []
    for p in sorted(d.glob("*.zip"), reverse=True) if d.is_dir() else []:
        try:
            with zipfile.ZipFile(p) as z:
                m = json.loads(z.read(BACKUP_META).decode("utf-8"))
            out.append(WorldBackup(p, str(m.get("created", "")), p.stat().st_size, str(m.get("label", "")), str(m.get("level_name", ""))))
        except (OSError, KeyError, ValueError, zipfile.BadZipFile):
            continue
    return out


def restore_world(instance_dir: Path, folder: str, zip_path: Path, progress: Optional[Progress] = None,
                  cancel: Optional[threading.Event] = None) -> Optional[Path]:
    """Replace (or recreate) the world `folder` with the backup. The replaced world is moved to world-restore-undo/. Returns that path."""
    base = Path(instance_dir)
    try:
        saves = base / "saves"
        target = safe_join(saves, clean_name(folder))
    except UnsafePathError as e:
        raise WorldError(str(e)) from e
    try:
        z = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as e:
        raise WorldError(f"The backup is not a valid archive ({e}).") from e
    tmp = base / ".world-restore-tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    with z:
        try:
            meta = json.loads(z.read(BACKUP_META).decode("utf-8"))
        except (KeyError, ValueError):
            raise WorldError("This is not a Suffer world backup.") from None
        if meta.get("format") != FORMAT:
            raise WorldError("This backup was made by an incompatible version.")
        try:
            tmp.mkdir(parents=True)
            _extract(z, "files/", tmp, progress, cancel)
            if not (tmp / "level.dat").is_file():
                raise WorldError("The backup does not contain a world (level.dat missing).")
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    undo = None
    try:
        saves.mkdir(parents=True, exist_ok=True)
        if target.exists():
            undo = base / "world-restore-undo" / f"{target.name}-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}"
            undo.parent.mkdir(parents=True, exist_ok=True)
            os.replace(target, undo)
        os.replace(tmp, target)
    except OSError as e:
        if undo and undo.exists() and not target.exists():
            os.replace(undo, target)                                         # roll back
        shutil.rmtree(tmp, ignore_errors=True)
        raise WorldError(f"Could not restore ({e}). Close Minecraft and try again; your world was not changed.") from e
    return undo


def delete_backup(path: Path):
    Path(path).unlink(missing_ok=True)


# ---------------------------------------------------------------- export / import / delete
def export_world(instance_dir: Path, folder: str, dest_zip: Path, progress: Optional[Progress] = None,
                 cancel: Optional[threading.Event] = None) -> Path:
    """Standard layout (one top-level folder) so the zip can also be unpacked straight into any saves folder."""
    src = _world_dir(instance_dir, folder)
    files = list(_walk(src))
    tmp = Path(dest_zip).with_name(Path(dest_zip).name + ".part")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for i, (p, rel) in enumerate(files):
                _check(cancel)
                z.write(p, f"{src.name}/{rel}")
                if progress:
                    progress(i + 1, len(files), rel)
        os.replace(tmp, dest_zip)
    finally:
        tmp.unlink(missing_ok=True)
    return Path(dest_zip)


def import_world(instance_dir: Path, zip_path: Path, progress: Optional[Progress] = None, cancel: Optional[threading.Event] = None) -> str:
    """Add a world from a zip (level.dat at the root or inside exactly one top-level folder). Never overwrites: a name clash gets a suffix."""
    base = Path(instance_dir)
    try:
        z = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as e:
        raise WorldError(f"Cannot open the archive ({e}).") from e
    with z:
        names = [i.filename for i in z.infolist() if not i.is_dir()]
        if "level.dat" in names:
            prefix, guess = "", Path(zip_path).stem
        else:
            tops = {n.split("/", 1)[0] for n in names if "/" in n}
            cands = [t for t in tops if f"{t}/level.dat" in names]
            if len(cands) != 1:
                raise WorldError("No Minecraft world found in this archive (level.dat missing, or more than one world inside).")
            prefix, guess = cands[0] + "/", cands[0]
        saves = base / "saves"
        saves.mkdir(parents=True, exist_ok=True)
        folder = unique_folder(saves, guess)
        tmp = base / ".world-import-tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            tmp.mkdir(parents=True)
            _extract(z, prefix, tmp, progress, cancel)
            os.replace(tmp, saves / folder)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            shutil.rmtree(saves / folder, ignore_errors=True) if (saves / folder).exists() and not any((saves / folder).iterdir()) else None
            raise
    return folder


def delete_world(instance_dir: Path, folder: str) -> None:
    """Permanently delete one world folder. Only a direct, non-symlink child of saves/ that contains level.dat is accepted."""
    p = _world_dir(instance_dir, folder)
    if (Path(instance_dir) / "saves" / folder).is_symlink():
        raise WorldError("Refusing to delete a symbolic link.")
    shutil.rmtree(p)
