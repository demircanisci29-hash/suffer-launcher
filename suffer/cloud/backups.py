"""Cloud backups of an instance's config files and worlds (never mods, never tokens or account data)."""
from __future__ import annotations
import datetime as dt
import json
import os
import re
import shutil
import stat
import threading
import zipfile
from pathlib import Path
from typing import Callable, Optional

from ..utils.safepath import UnsafePathError, safe_join
from .client import CloudClient, CloudError, file_sha256

MANIFEST = "suffer-cloud-backup.json"
FORMAT = 1
CONFIG_ITEMS = ("config", "options.txt", "servers.dat")
Progress = Callable[[int, int, str], None]
_WORLD = re.compile(r"^[^/\\\0]{1,120}$")


class BackupError(CloudError):
    pass


def list_worlds(instance_dir: Path) -> list[str]:
    saves = Path(instance_dir) / "saves"
    return sorted(p.name for p in saves.iterdir() if p.is_dir() and not p.is_symlink()) if saves.is_dir() else []


def _walk(base: Path, rel_top: str):
    p = base / rel_top
    if p.is_file() and not p.is_symlink():
        yield p, rel_top
    elif p.is_dir() and not p.is_symlink():
        for root, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
            for f in files:
                fp = Path(root) / f
                if not fp.is_symlink():
                    yield fp, fp.relative_to(base).as_posix()


def make_archive(instance_dir: Path, instance_name: str, mc_version: str, loader: str, kind: str, worlds: list[str], dest: Path,
                 max_bytes: int = 512 * 1024 ** 2, progress: Optional[Progress] = None, cancel: Optional[threading.Event] = None) -> Path:
    if kind not in ("config", "world", "full"):
        raise BackupError("Unknown backup type.")
    base = Path(instance_dir)
    tops = (list(CONFIG_ITEMS) if kind in ("config", "full") else []) + (["saves/" + w for w in worlds] if kind in ("world", "full") else [])
    for w in worlds:
        if not _WORLD.match(w) or w in (".", ".."):
            raise BackupError(f"Invalid world name: {w!r}")
    files = [x for t in tops for x in _walk(base, t)]
    if not files:
        raise BackupError("There is nothing to back up for this selection.")
    total = sum(p.stat().st_size for p, _ in files)
    if total > max_bytes:
        raise BackupError(f"This selection is {total / 1024 ** 2:.0f} MB; the cloud accepts at most {max_bytes / 1024 ** 2:.0f} MB per backup. Choose fewer worlds.")
    manifest = {"format": FORMAT, "instance_name": instance_name, "mc_version": mc_version, "loader": loader, "kind": kind, "worlds": worlds,
                "created": dt.datetime.now().isoformat(timespec="seconds")}
    tmp = Path(dest).with_name(Path(dest).name + ".part")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(MANIFEST, json.dumps(manifest))
            for i, (p, rel) in enumerate(files):
                if cancel is not None and cancel.is_set():
                    raise BackupError("Cancelled")
                z.write(p, "files/" + rel)
                if progress:
                    progress(i + 1, len(files), rel)
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)
    return Path(dest)


def upload_backup(client: CloudClient, zip_path: Path, name: str, instance_id: str, kind: str, meta: dict,
                  progress: Optional[Callable[[int, int], None]] = None) -> str:
    sha = client.put_blob(zip_path, progress)
    return client.create_backup(name, instance_id, kind, sha, meta)


def _allowed(rel: str) -> bool:
    parts = rel.split("/")
    if parts[0] in ("options.txt", "servers.dat"):
        return len(parts) == 1
    if parts[0] == "config":
        return True
    return parts[0] == "saves" and len(parts) >= 3 and bool(_WORLD.match(parts[1]))


def restore_archive(zip_path: Path, instance_dir: Path, progress: Optional[Progress] = None, cancel: Optional[threading.Event] = None) -> Path:
    """Extract into a temp folder first (path-safe, whitelisted names only), then swap it in. Everything that gets replaced is kept in
    `cloud-restore-undo-<time>` inside the instance so the restore can be undone by hand. Returns that folder."""
    base = Path(instance_dir)
    try:
        z = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as e:
        raise BackupError(f"The backup file is not a valid archive ({e}).") from e
    tmp = base / ".cloud-restore-tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    with z:
        try:
            meta = json.loads(z.read(MANIFEST).decode("utf-8"))
        except (KeyError, ValueError):
            raise BackupError("This is not a Suffer Cloud backup.") from None
        if not isinstance(meta, dict) or meta.get("format") != FORMAT:
            raise BackupError("This backup was made by an incompatible version.")
        infos = [i for i in z.infolist() if i.filename.startswith("files/") and not i.is_dir()]
        try:
            tmp.mkdir(parents=True)
            for n, info in enumerate(infos):
                if cancel is not None and cancel.is_set():
                    raise BackupError("Cancelled")
                rel = info.filename[len("files/"):]
                if (info.external_attr >> 16) & 0o170000 == stat.S_IFLNK or not _allowed(rel):
                    raise BackupError(f"The backup contains an unexpected entry ({rel!r}) and was rejected.")
                try:
                    target = safe_join(tmp, rel)
                except UnsafePathError as e:
                    raise BackupError(f"The backup contains an unsafe path and was rejected ({e}).") from e
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as s, open(target, "wb") as d:
                    shutil.copyfileobj(s, d, 1 << 20)
                if progress:
                    progress(n + 1, len(infos), rel)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    targets = [Path("config"), Path("options.txt"), Path("servers.dat")] + [Path("saves") / w.name for w in (tmp / "saves").iterdir()] if (tmp / "saves").is_dir() else \
              [Path("config"), Path("options.txt"), Path("servers.dat")]
    targets = [t for t in targets if (tmp / t).exists()]
    undo = base / f"cloud-restore-undo-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}"
    moved: list[tuple[Path, Path]] = []
    try:
        for t in targets:
            cur = base / t
            if cur.exists():
                (undo / t).parent.mkdir(parents=True, exist_ok=True)
                os.replace(cur, undo / t); moved.append((undo / t, cur))
            cur.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp / t, cur)
    except OSError as e:
        for src, dst in reversed(moved):                                      # put the originals back
            try:
                if dst.exists():
                    shutil.rmtree(dst, ignore_errors=True) if dst.is_dir() else dst.unlink()
                os.replace(src, dst)
            except OSError:
                pass
        shutil.rmtree(tmp, ignore_errors=True)
        raise BackupError(f"Could not restore ({e}). Close Minecraft and try again; your files were put back.") from e
    shutil.rmtree(tmp, ignore_errors=True)
    return undo


def download_and_restore(client: CloudClient, backup: dict, instance_dir: Path, workdir: Path, progress=None, cancel=None) -> Path:
    workdir.mkdir(parents=True, exist_ok=True)
    z = workdir / f"{backup['id']}.zip"
    try:
        client.get_blob(backup["blob_sha256"], z, (lambda a, b: progress(a, max(b, 1), "Downloading backup")) if progress else None)
        return restore_archive(z, instance_dir, progress, cancel)
    finally:
        z.unlink(missing_ok=True)
