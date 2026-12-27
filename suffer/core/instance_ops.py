"""Instance operations (Qt-free): duplicate, export/import, backup/restore, custom icon.
All archive reads go through safe_join (no path traversal), symlink entries are rejected, sizes are bounded,
and nothing replaces user data until the replacement has been fully written (rollback on failure)."""
from __future__ import annotations
import datetime as dt
import json
import logging
import os
import shutil
import stat
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional

from ..utils.safepath import UnsafePathError, safe_join
from .instances import Instance, InstanceStore, LOADERS

log = logging.getLogger(__name__)
Progress = Callable[[int, int, str], None]          # done, total, current file
MANIFEST = "suffer-instance.json"
BACKUP_META = "suffer-backup.json"
FORMAT = 1
NOISE_DIRS = {"logs", "crash-reports"}               # never copied / backed up
DEFAULT_EXPORT = ("mods", "mod-sets", "config", "resourcepacks", "shaderpacks", "options.txt", "servers.dat",
                  ".suffer_modsets.json", "mods-registry.json", "mods-history.json")
MAX_ENTRIES, MAX_TOTAL = 200_000, 64 * 1024 ** 3


class InstanceOpError(Exception):
    pass


class Cancelled(InstanceOpError):
    pass


def _check(cancel: Optional[threading.Event]):
    if cancel is not None and cancel.is_set():
        raise Cancelled("Cancelled")


def _files(base: Path, top: Iterable[str] | None = None, skip_noise: bool = True) -> list[tuple[Path, str]]:
    """(absolute, relative-posix) for every regular file below base (optionally limited to the given top-level names)."""
    out = []
    base = Path(base)
    if not base.is_dir():
        return out
    names = None if top is None else set(top)
    for root, dirs, files in os.walk(base):
        rel_root = Path(root).relative_to(base)
        if skip_noise and rel_root == Path("."):
            dirs[:] = [d for d in dirs if d not in NOISE_DIRS]
        if names is not None and rel_root == Path("."):
            dirs[:] = [d for d in dirs if d in names]
        for f in files:
            if f.endswith(".part") or f.startswith("hs_err_pid"):
                continue
            rel = (rel_root / f)
            if names is not None and rel_root == Path(".") and f not in names:
                continue
            p = Path(root) / f
            if p.is_symlink():
                continue
            out.append((p, rel.as_posix()))
    return out


# ------------------------------------------------------------------ duplicate
def duplicate_instance(store: InstanceStore, iid: str, new_name: str, progress: Optional[Progress] = None,
                       cancel: Optional[threading.Event] = None) -> Instance:
    src = store.get(iid)
    if src is None:
        raise InstanceOpError("Instance not found")
    new_name = new_name.strip()
    if not new_name:
        raise InstanceOpError("Enter a name for the copy")
    new = Instance(name=new_name, mc_version=src.mc_version, loader=src.loader, ram_mb=src.ram_mb, java_path=src.java_path,
                   jvm_args=src.jvm_args, ram_min_mb=src.ram_min_mb, loader_version=src.loader_version,
                   custom_icon=src.custom_icon)
    src_dir, dst = store.path_for(src), store.path_for(new)
    files = _files(src_dir)
    try:
        dst.mkdir(parents=True, exist_ok=False)
        for i, (p, rel) in enumerate(files):
            _check(cancel)
            target = safe_join(dst, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, target)
            if progress:
                progress(i + 1, len(files), rel)
        for sub in ("mods", "resourcepacks", "saves"):
            (dst / sub).mkdir(parents=True, exist_ok=True)
    except BaseException:
        shutil.rmtree(dst, ignore_errors=True)                      # never leave a half-copied instance behind
        raise
    store.items.append(new)
    store.save()
    return new


# ------------------------------------------------------------------ export / import
def export_instance(store: InstanceStore, iid: str, dest_zip: Path, include: Iterable[str] = DEFAULT_EXPORT,
                    progress: Optional[Progress] = None, cancel: Optional[threading.Event] = None) -> Path:
    inst = store.get(iid)
    if inst is None:
        raise InstanceOpError("Instance not found")
    from .. import __version__
    manifest = {"format": FORMAT, "name": inst.name, "mc_version": inst.mc_version, "loader": inst.loader,
                "loader_version": inst.loader_version, "ram_mb": inst.ram_mb, "ram_min_mb": inst.ram_min_mb,
                "jvm_args": inst.jvm_args, "custom_icon": inst.custom_icon, "exported_with": f"SufferLauncher {__version__}",
                "included": sorted(set(include))}                    # java_path is machine specific -> intentionally not exported
    files = _files(store.path_for(inst), set(include) | ({inst.custom_icon} if inst.custom_icon else set()))
    dest_zip = Path(dest_zip)
    tmp = dest_zip.with_name(dest_zip.name + ".part")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(MANIFEST, json.dumps(manifest, indent=1))
            for i, (p, rel) in enumerate(files):
                _check(cancel)
                z.write(p, "files/" + rel)
                if progress:
                    progress(i + 1, len(files), rel)
        os.replace(tmp, dest_zip)
    finally:
        tmp.unlink(missing_ok=True)
    return dest_zip


def _read_manifest(z: zipfile.ZipFile, name: str, fmt_key: str = MANIFEST) -> dict:
    try:
        data = json.loads(z.read(fmt_key).decode("utf-8"))
    except (KeyError, ValueError, UnicodeDecodeError):
        raise InstanceOpError(f"{name} is not a valid Suffer Launcher archive (manifest missing or unreadable)") from None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise InstanceOpError("This archive was made by an incompatible version")
    return data


def _extract_files(z: zipfile.ZipFile, prefix: str, dest: Path, progress, cancel):
    infos = [i for i in z.infolist() if i.filename.startswith(prefix) and not i.is_dir()]
    if len(infos) > MAX_ENTRIES:
        raise InstanceOpError("Archive contains too many files")
    if sum(i.file_size for i in infos) > MAX_TOTAL:
        raise InstanceOpError("Archive is too large")
    for i, info in enumerate(infos):
        _check(cancel)
        if (info.external_attr >> 16) & 0o170000 == stat.S_IFLNK:
            raise InstanceOpError(f"The archive contains a symbolic link and was rejected: {info.filename!r}")
        try:
            target = safe_join(dest, info.filename[len(prefix):])
        except UnsafePathError as e:
            raise InstanceOpError(f"The archive contains an unsafe path and was rejected ({e})") from e
        target.parent.mkdir(parents=True, exist_ok=True)
        with z.open(info) as s, open(target, "wb") as d:
            shutil.copyfileobj(s, d, 1 << 20)
        if progress:
            progress(i + 1, len(infos), info.filename[len(prefix):])


def import_instance(store: InstanceStore, zip_path: Path, new_name: str = "", progress: Optional[Progress] = None,
                    cancel: Optional[threading.Event] = None) -> Instance:
    try:
        z = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as e:
        raise InstanceOpError(f"Cannot open the archive: {e}") from e
    with z:
        m = _read_manifest(z, Path(zip_path).name)
        try:
            name = (new_name or str(m["name"])).strip()
            loader = m.get("loader") if m.get("loader") in LOADERS else "Vanilla"
            inst = Instance(name=name or "Imported instance", mc_version=str(m["mc_version"]), loader=loader,
                            loader_version=str(m.get("loader_version", "")), ram_mb=int(m.get("ram_mb", 0)),
                            ram_min_mb=int(m.get("ram_min_mb", 0)), jvm_args=str(m.get("jvm_args", "")))
        except (KeyError, ValueError, TypeError):
            raise InstanceOpError("The archive's instance description is incomplete") from None
        icon = str(m.get("custom_icon", ""))
        if icon and (Path(icon).name == icon):
            inst.custom_icon = icon
        dst = store.path_for(inst)
        try:
            dst.mkdir(parents=True, exist_ok=False)
            _extract_files(z, "files/", dst, progress, cancel)
            for sub in ("mods", "resourcepacks", "saves"):
                (dst / sub).mkdir(exist_ok=True)
        except BaseException:
            shutil.rmtree(dst, ignore_errors=True)
            raise
    store.items.append(inst)
    store.save()
    return inst


# ------------------------------------------------------------------ backup / restore
@dataclass
class BackupInfo:
    path: Path
    created: str
    size: int
    label: str = ""
    mc_version: str = ""
    loader: str = ""


def backup_instance(store: InstanceStore, iid: str, label: str = "", progress: Optional[Progress] = None,
                    cancel: Optional[threading.Event] = None) -> Path:
    inst = store.get(iid)
    if inst is None:
        raise InstanceOpError("Instance not found")
    folder = store.backups_dir / iid
    folder.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    safe_label = "".join(c for c in label if c.isalnum() or c in "-_ ")[:40].strip().replace(" ", "_")
    dest = folder / (f"{stamp}-{safe_label}.zip" if safe_label else f"{stamp}.zip")
    n = 1
    while dest.exists():
        dest = folder / f"{stamp}-{n}.zip"; n += 1
    meta = {"format": FORMAT, "name": inst.name, "mc_version": inst.mc_version, "loader": inst.loader,
            "loader_version": inst.loader_version, "created": dt.datetime.now().isoformat(timespec="seconds"), "label": label}
    files = _files(store.path_for(inst))
    tmp = dest.with_name(dest.name + ".part")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(BACKUP_META, json.dumps(meta, indent=1))
            for i, (p, rel) in enumerate(files):
                _check(cancel)
                z.write(p, "files/" + rel)
                if progress:
                    progress(i + 1, len(files), rel)
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)
    return dest


def list_backups(store: InstanceStore, iid: str) -> list[BackupInfo]:
    out = []
    folder = store.backups_dir / iid
    for p in sorted(folder.glob("*.zip"), reverse=True) if folder.is_dir() else []:
        try:
            with zipfile.ZipFile(p) as z:
                m = json.loads(z.read(BACKUP_META).decode("utf-8"))
            out.append(BackupInfo(p, str(m.get("created", "")), p.stat().st_size, str(m.get("label", "")),
                                  str(m.get("mc_version", "")), str(m.get("loader", ""))))
        except (OSError, KeyError, ValueError, zipfile.BadZipFile):
            continue
    return out


def delete_backup(path: Path) -> None:
    Path(path).unlink(missing_ok=True)


def restore_backup(store: InstanceStore, iid: str, zip_path: Path, progress: Optional[Progress] = None,
                   cancel: Optional[threading.Event] = None) -> Instance:
    """Replace the instance's files with the backup. The current files are only removed after the backup has been fully
    extracted; if anything fails the original folder is put back."""
    inst = store.get(iid)
    if inst is None:
        raise InstanceOpError("Instance not found")
    try:
        z = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as e:
        raise InstanceOpError(f"Cannot open the backup: {e}") from e
    cur = store.path_for(inst)
    tmp = cur.with_name(cur.name + ".restore-tmp")
    old = cur.with_name(cur.name + ".pre-restore")
    for leftover in (tmp, old):
        if leftover.exists():
            shutil.rmtree(leftover, ignore_errors=True)
    with z:
        meta = _read_manifest(z, Path(zip_path).name, BACKUP_META)
        try:
            tmp.mkdir(parents=True)
            _extract_files(z, "files/", tmp, progress, cancel)
            for sub in ("mods", "resourcepacks", "saves"):
                (tmp / sub).mkdir(exist_ok=True)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    try:
        if cur.exists():
            os.replace(cur, old)
        os.replace(tmp, cur)
    except OSError as e:
        if old.exists() and not cur.exists():
            os.replace(old, cur)                                    # roll back
        shutil.rmtree(tmp, ignore_errors=True)
        raise InstanceOpError(f"Could not restore ({e}). Close Minecraft and try again; your files were not changed.") from e
    shutil.rmtree(old, ignore_errors=True)
    inst.mc_version = str(meta.get("mc_version", inst.mc_version))
    inst.loader = meta.get("loader") if meta.get("loader") in LOADERS else inst.loader
    inst.loader_version = str(meta.get("loader_version", inst.loader_version))
    store.save()
    return inst


# ------------------------------------------------------------------ custom artwork
_MAGIC = {b"\x89PNG\r\n\x1a\n": ".png", b"\xff\xd8\xff": ".jpg"}


def set_custom_icon(store: InstanceStore, iid: str, image: Path, max_bytes: int = 2 * 1024 * 1024) -> Instance:
    inst = store.get(iid)
    if inst is None:
        raise InstanceOpError("Instance not found")
    image = Path(image)
    try:
        size = image.stat().st_size
        with image.open("rb") as f:
            head = f.read(32)
    except OSError as e:
        raise InstanceOpError(f"Cannot read the image: {e}") from e
    ext = next((e for m, e in _MAGIC.items() if head.startswith(m)), None)
    if ext is None:
        raise InstanceOpError("Use a PNG or JPEG image.")
    if size > max_bytes:
        raise InstanceOpError("The image is larger than 2 MB.")
    if ext == ".png" and len(head) >= 24:
        import struct
        w, h = struct.unpack(">II", head[16:24])
        if w > 2048 or h > 2048:
            raise InstanceOpError("The image is larger than 2048×2048 pixels.")
    d = store.path_for(inst)
    d.mkdir(parents=True, exist_ok=True)
    clear_custom_icon(store, iid, save=False)
    shutil.copyfile(image, d / f"icon{ext}")
    inst.custom_icon = f"icon{ext}"
    store.save()
    return inst


def clear_custom_icon(store: InstanceStore, iid: str, save: bool = True) -> None:
    inst = store.get(iid)
    if inst and inst.custom_icon:
        (store.path_for(inst) / inst.custom_icon).unlink(missing_ok=True)
        inst.custom_icon = ""
        if save:
            store.save()
