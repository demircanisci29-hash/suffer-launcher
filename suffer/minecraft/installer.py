"""Installs a Minecraft version (client jar, libraries, natives, assets, log config). Everything is verified."""
from __future__ import annotations
import json
import logging
import shutil
import threading
import zipfile
from pathlib import Path
from typing import Callable, Optional

from ..downloads.engine import Downloader, DownloadItem, DownloadError, Progress
from ..utils.safepath import safe_extract_zip, safe_join
from .endpoints import DEFAULT, Endpoints
from .metadata import VersionMeta, merge_inherited
from .paths import GamePaths
from .progress import ProgressEvent
from .versions import VersionManifest

log = logging.getLogger(__name__)
Emit = Callable[[ProgressEvent], None]


class InstallError(Exception):
    pass


class Installer:
    def __init__(self, paths: GamePaths, dl: Downloader, endpoints: Endpoints = DEFAULT):
        self.paths, self.dl, self.ep = paths, dl, endpoints

    # ---------------------------------------------------------- metadata
    def resolve_raw(self, vid: str, manifest: Optional[VersionManifest], cancel=None, _depth: int = 0) -> dict:
        if _depth > 5:
            raise InstallError(f"Version inheritance too deep at {vid}")
        jf = self.paths.version_json(vid)
        if not jf.is_file():
            entry = manifest.get(vid) if manifest else None
            if entry is None:
                raise InstallError(f"Unknown Minecraft version '{vid}' (and no local metadata)")
            self.dl.download(DownloadItem(entry.url, jf, sha1=entry.sha1 or None), cancel)
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except (ValueError, OSError) as e:
            jf.unlink(missing_ok=True)
            raise InstallError(f"Corrupt version metadata for {vid}: {e}") from e
        if data.get("inheritsFrom"):
            parent = self.resolve_raw(data["inheritsFrom"], manifest, cancel, _depth + 1)
            data = merge_inherited(data, parent)
        return data

    def meta(self, vid: str, manifest: Optional[VersionManifest] = None, cancel=None) -> VersionMeta:
        return VersionMeta(self.resolve_raw(vid, manifest, cancel))

    # ---------------------------------------------------------- install
    def install(self, vid: str, emit: Optional[Emit] = None, cancel: Optional[threading.Event] = None,
                manifest: Optional[VersionManifest] = None) -> VersionMeta:
        emit = emit or (lambda e: None)
        p = self.paths
        emit(ProgressEvent("metadata", f"Reading metadata for {vid}…", -1))
        meta = self.meta(vid, manifest, cancel)
        items: dict[Path, DownloadItem] = {}

        def add(it: DownloadItem):
            items.setdefault(it.dest, it)

        cd = meta.client_download
        jar = p.version_jar(meta.jar_id)
        if cd:
            add(DownloadItem(cd["url"], jar, sha1=cd.get("sha1"), size=cd.get("size"), name=f"{meta.jar_id}.jar"))
        elif not jar.is_file():
            raise InstallError(f"Client jar for {meta.jar_id} is missing and the metadata has no download")

        natives: list = []
        for lib in meta.libraries(default_repo=self.ep.libraries):
            for art in (lib.artifact, lib.native):
                if art:
                    dest = safe_join(p.libraries, art.path)
                    add(DownloadItem(art.url, dest, sha1=art.sha1, size=art.size, name=Path(art.path).name))
            if lib.native:
                natives.append((safe_join(p.libraries, lib.native.path), lib.extract_exclude))

        idx_data = {}
        ai = meta.asset_index
        if ai:
            idx_path = p.assets / "indexes" / f"{ai['id']}.json"
            self.dl.download(DownloadItem(ai["url"], idx_path, sha1=ai.get("sha1"), size=ai.get("size")), cancel)
            idx_data = json.loads(idx_path.read_text(encoding="utf-8"))
            seen = set()
            for name, obj in idx_data.get("objects", {}).items():
                h = obj["hash"]
                if h in seen:
                    continue
                seen.add(h)
                add(DownloadItem(f"{self.ep.resources}/{h[:2]}/{h}", p.assets / "objects" / h[:2] / h, sha1=h,
                                 size=obj["size"], quick=True, name=name))
        lc = meta.logging_client
        if lc and lc.get("file", {}).get("url"):
            f = lc["file"]
            add(DownloadItem(f["url"], safe_join(p.assets / "log_configs", f["id"]), sha1=f.get("sha1"), size=f.get("size")))

        def on_dl(pr: Progress):
            emit(ProgressEvent("download", f"Downloading {pr.current or 'files'}  ({pr.files_done}/{pr.files_total})",
                               5 + pr.percent * 0.9, pr.speed_bps, pr.eta_s, pr.bytes_done, pr.bytes_total))

        emit(ProgressEvent("download", f"Downloading {len(items)} files…", 5))
        try:
            self.dl.download_all(list(items.values()), on_dl, cancel)
        except DownloadError as e:
            raise InstallError(str(e)) from e

        emit(ProgressEvent("natives", "Extracting native libraries…", 96))
        ndir = p.natives_dir(meta.id)
        if ndir.exists():
            shutil.rmtree(ndir, ignore_errors=True)
        ndir.mkdir(parents=True, exist_ok=True)
        for path, excl in natives:
            with zipfile.ZipFile(path) as z:
                safe_extract_zip(z, ndir, skip=lambda n, ex=excl: any(n.startswith(e) for e in ex))
        emit(ProgressEvent("metadata", "Ready", 100))
        return meta

    # ---------------------------------------------------------- helpers for launch
    def logging_arg(self, meta: VersionMeta) -> list[str]:
        lc = meta.logging_client
        if not lc or "file" not in lc:
            return []
        path = safe_join(self.paths.assets / "log_configs", lc["file"]["id"])
        arg = lc.get("argument", "-Dlog4j.configurationFile=${path}")
        return [arg.replace("${path}", str(path))] if path.is_file() else []

    def asset_dirs(self, meta: VersionMeta, game_dir: Path) -> str:
        """Materialise legacy asset layouts; returns the directory for ${game_assets}."""
        idx_file = self.paths.assets / "indexes" / f"{meta.asset_index_id}.json"
        if not idx_file.is_file():
            return str(self.paths.assets)
        idx = json.loads(idx_file.read_text(encoding="utf-8"))
        virtual = idx.get("virtual") or idx.get("map_to_resources")
        if not virtual:
            return str(self.paths.assets)
        target = self.paths.assets / "virtual" / meta.asset_index_id
        for name, obj in idx.get("objects", {}).items():
            src = self.paths.assets / "objects" / obj["hash"][:2] / obj["hash"]
            for base in ([target] + ([game_dir / "resources"] if idx.get("map_to_resources") else [])):
                dst = safe_join(base, name)
                if not dst.exists() and src.is_file():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, dst)
        return str(target)
