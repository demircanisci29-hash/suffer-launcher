"""Fabric / Quilt (official meta APIs) and Forge / NeoForge (official installers, run headless)."""
from __future__ import annotations
import json
import logging
import re
import subprocess
import threading
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from ..downloads.engine import Downloader, DownloadItem, DownloadError, DownloadCancelled
from ..utils.logging_setup import redact
from ..utils.safepath import safe_join
from .endpoints import DEFAULT, Endpoints
from .paths import GamePaths
from .progress import ProgressEvent

log = logging.getLogger(__name__)
LOADERS = ("Vanilla", "Fabric", "Forge", "NeoForge", "Quilt")


class LoaderError(Exception):
    pass


@dataclass
class LoaderInstall:
    version_id: str
    loader_version: str


def _vkey(v: str):
    return [int(x) if x.isdigit() else 0 for x in re.split(r"[.\-+_]", v)]


def neoforge_prefix(mc: str) -> str:
    """MC 1.21.1 -> '21.1.'; 1.21 -> '21.0.'; 1.20.4 -> '20.4.'; since 2026 the whole version: 26.3 -> '26.3.0.'; 26.4.1 -> '26.4.1.'"""
    m = re.fullmatch(r"(2[6-9]|[3-9]\d)\.(\d+)(?:\.(\d+))?", mc)
    if m:
        return f"{m.group(1)}.{m.group(2)}.{m.group(3) or 0}."
    m = re.match(r"1\.(\d+)(?:\.(\d+))?", mc)
    if not m:
        raise LoaderError(f"Unsupported Minecraft version for NeoForge: {mc}")
    return f"{m.group(1)}.{m.group(2) or 0}."


def list_versions(loader: str, mc: str, dl: Downloader, ep: Endpoints = DEFAULT, cancel=None) -> list[str]:
    """Loader versions available for a Minecraft version, best first."""
    if loader in ("Fabric", "Quilt"):
        base = ep.fabric_meta if loader == "Fabric" else ep.quilt_meta
        data = dl.get_json(f"{base}/versions/loader/{mc}", cancel)
        stable = [d["loader"]["version"] for d in data if d.get("loader", {}).get("stable", True)]
        allv = [d["loader"]["version"] for d in data]
        return stable + [v for v in allv if v not in stable]
    if loader == "Forge":
        promos = dl.get_json(ep.forge_promotions, cancel).get("promos", {})
        out = [promos[k] for k in (f"{mc}-recommended", f"{mc}-latest") if k in promos]
        return list(dict.fromkeys(out))
    if loader == "NeoForge":
        r = dl.session.get(f"{ep.neoforge_maven}/net/neoforged/neoforge/maven-metadata.xml", timeout=dl.timeout)
        if r.status_code >= 400:
            raise LoaderError(f"NeoForge metadata unavailable (HTTP {r.status_code})")
        versions = [v.text for v in ET.fromstring(r.content).iter("version") if v.text]
        pre = neoforge_prefix(mc)
        sel = [v for v in versions if v.startswith(pre)]
        sel.sort(key=_vkey, reverse=True)
        stable = [v for v in sel if "beta" not in v and "alpha" not in v]
        return stable + [v for v in sel if v not in stable]
    raise LoaderError(f"Unknown loader: {loader}")


def find_installed(loader: str, mc: str, lv: str, paths: GamePaths) -> Optional[str]:
    if not paths.versions.is_dir():
        return None
    names = [d.name for d in paths.versions.iterdir() if (d / f"{d.name}.json").is_file()]
    wanted = {"Fabric": f"fabric-loader-{lv}-{mc}", "Quilt": f"quilt-loader-{lv}-{mc}", "NeoForge": f"neoforge-{lv}"}
    if loader in wanted:
        return wanted[loader] if wanted[loader] in names else None
    if loader == "Forge":
        for n in names:
            if "forge" in n.lower() and n.startswith(mc) and lv in n:
                return n
    return None


def _profile_install(base: str, prefix: str, mc: str, lv: str, paths: GamePaths, dl: Downloader, cancel) -> str:
    data = dl.get_json(f"{base}/versions/loader/{mc}/{lv}/profile/json", cancel)
    vid = data.get("id") or f"{prefix}-{lv}-{mc}"
    if not data.get("inheritsFrom"):
        data["inheritsFrom"] = mc
    dest = paths.version_json(vid)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data), encoding="utf-8")
    return vid


def run_installer(java: Path, jar: Path, root: Path, cancel: Optional[threading.Event],
                  on_line: Callable[[str], None]) -> None:
    (root / "launcher_profiles.json").write_text(json.dumps({"profiles": {}, "version": 3}), encoding="utf-8") \
        if not (root / "launcher_profiles.json").exists() else None
    proc = subprocess.Popen([str(java), "-jar", str(jar), "--installClient", str(root)], cwd=root,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    tail: list[str] = []

    def pump():
        for line in proc.stdout:  # type: ignore[union-attr]
            line = redact(line.rstrip())
            tail.append(line); del tail[:-40]
            on_line(line)
    t = threading.Thread(target=pump, daemon=True); t.start()
    while proc.poll() is None:
        if cancel is not None and cancel.wait(0.2):
            proc.terminate()
            raise DownloadCancelled()
        elif cancel is None:
            try:
                proc.wait(0.2)
            except subprocess.TimeoutExpired:
                pass
    t.join(timeout=5)
    if proc.stdout:
        proc.stdout.close()
    if proc.returncode != 0:
        raise LoaderError("The loader installer failed:\n" + "\n".join(tail[-10:]))


def install_loader(loader: str, mc: str, lv: Optional[str], paths: GamePaths, dl: Downloader, java: Optional[Path],
                   ep: Endpoints = DEFAULT, emit: Optional[Callable[[ProgressEvent], None]] = None,
                   cancel: Optional[threading.Event] = None) -> LoaderInstall:
    emit = emit or (lambda e: None)
    if loader == "Vanilla":
        return LoaderInstall(mc, "")
    emit(ProgressEvent("loader", f"Resolving {loader} for Minecraft {mc}…", -1))
    if not lv:
        vs = list_versions(loader, mc, dl, ep, cancel)
        if not vs:
            raise LoaderError(f"No {loader} version is available for Minecraft {mc}")
        lv = vs[0]
    existing = find_installed(loader, mc, lv, paths)
    if existing:
        return LoaderInstall(existing, lv)
    if loader == "Fabric":
        return LoaderInstall(_profile_install(ep.fabric_meta, "fabric-loader", mc, lv, paths, dl, cancel), lv)
    if loader == "Quilt":
        return LoaderInstall(_profile_install(ep.quilt_meta, "quilt-loader", mc, lv, paths, dl, cancel), lv)
    if java is None:
        raise LoaderError(f"{loader} needs Java to run its installer")
    if loader == "Forge":
        full = f"{mc}-{lv}"
        url = f"{ep.forge_maven}/net/minecraftforge/forge/{full}/forge-{full}-installer.jar"
        jar = safe_join(paths.cache / "installers", f"forge-{full}-installer.jar")
    elif loader == "NeoForge":
        url = f"{ep.neoforge_maven}/net/neoforged/neoforge/{lv}/neoforge-{lv}-installer.jar"
        jar = safe_join(paths.cache / "installers", f"neoforge-{lv}-installer.jar")
    else:
        raise LoaderError(f"Unknown loader: {loader}")
    emit(ProgressEvent("loader", f"Downloading {loader} installer…", -1))
    try:
        dl.download(DownloadItem(url, jar), cancel)
    except DownloadError as e:
        raise LoaderError(f"Could not download the {loader} installer: {e}") from e
    before = {d.name for d in paths.versions.iterdir()} if paths.versions.is_dir() else set()
    emit(ProgressEvent("loader", f"Running the {loader} installer (this can take a few minutes)…", -1))
    run_installer(java, jar, paths.root, cancel, lambda l: log.info("[%s installer] %s", loader, l))
    after = {d.name for d in paths.versions.iterdir() if (d / f"{d.name}.json").is_file()}
    new = sorted(after - before)
    vid = find_installed(loader, mc, lv, paths) or (new[0] if new else None)
    if not vid:
        raise LoaderError(f"The {loader} installer finished but no version was created")
    return LoaderInstall(vid, lv)
