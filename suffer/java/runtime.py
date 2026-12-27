"""Download the official Mojang Java runtime (the same ones the vanilla launcher uses)."""
from __future__ import annotations
import logging
import os
import platform
import sys
import threading
from pathlib import Path
from typing import Callable, Optional

from ..downloads.engine import Downloader, DownloadItem, DownloadError
from ..minecraft.endpoints import DEFAULT, Endpoints
from ..minecraft.paths import GamePaths
from ..minecraft.progress import ProgressEvent
from ..utils.safepath import safe_join
from .detect import JavaInstall, probe

log = logging.getLogger(__name__)


def platform_key() -> str:
    m = platform.machine().lower()
    arm = m in ("arm64", "aarch64")
    x86 = m in ("i386", "i686", "x86")
    if sys.platform == "win32":
        return "windows-arm64" if arm else ("windows-x86" if x86 else "windows-x64")
    if sys.platform == "darwin":
        return "mac-os-arm64" if arm else "mac-os"
    return "linux-i386" if x86 else "linux"


def java_exe_in(runtime_home: Path) -> Path:
    return runtime_home / "bin" / ("java.exe" if os.name == "nt" else "java")


def plan(manifest: dict, home: Path) -> tuple[list[DownloadItem], list[tuple[Path, str]], list[Path]]:
    """-> (files to download, symlinks (path, target), directories). Paths are validated against `home`."""
    items, links, dirs = [], [], []
    for rel, f in manifest.get("files", {}).items():
        dest = safe_join(home, rel)
        t = f.get("type")
        if t == "directory":
            dirs.append(dest)
        elif t == "file":
            raw = (f.get("downloads") or {}).get("raw")
            if raw:
                items.append(DownloadItem(raw["url"], dest, sha1=raw.get("sha1"), size=raw.get("size"),
                                          executable=bool(f.get("executable")), name=rel))
        elif t == "link":
            links.append((dest, f.get("target", "")))
    return items, links, dirs


def ensure_runtime(component: str, paths: GamePaths, dl: Downloader, endpoints: Endpoints = DEFAULT,
                   emit: Optional[Callable[[ProgressEvent], None]] = None,
                   cancel: Optional[threading.Event] = None) -> JavaInstall:
    emit = emit or (lambda e: None)
    key = platform_key()
    home = paths.runtime / component / key / component
    marker = home / ".suffer_ok"
    exe = java_exe_in(home)
    if marker.is_file() and exe.is_file():
        inst = probe(exe, "launcher")
        if inst:
            return inst
    emit(ProgressEvent("java", f"Looking up Java runtime '{component}'…", -1))
    index = dl.get_json(endpoints.java_runtime_index, cancel)
    try:
        entry = index[key][component][0]["manifest"]
    except (KeyError, IndexError):
        raise DownloadError(f"Mojang provides no Java runtime '{component}' for {key}") from None
    manifest = dl.get_json(entry["url"], cancel)
    items, links, dirs = plan(manifest, home)
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    def on_dl(p):
        emit(ProgressEvent("java", f"Downloading Java runtime ({p.files_done}/{p.files_total})", p.percent,
                           p.speed_bps, p.eta_s, p.bytes_done, p.bytes_total))

    dl.download_all(items, on_dl, cancel)
    for path, target in links:
        if os.name != "nt" and not path.exists() and not path.is_symlink():
            path.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(target, path)
    marker.write_text("ok")
    inst = probe(exe, "launcher")
    if not inst:
        raise DownloadError("Downloaded Java runtime does not start")
    return inst
