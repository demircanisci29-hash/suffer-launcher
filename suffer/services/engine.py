"""Qt-free orchestration: resolve everything needed for an instance and start the game.
UI code only calls prepare_launch() / run_game() from a worker thread."""
from __future__ import annotations
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import requests

from ..accounts.session import AuthSession
from ..core.instances import Instance
from ..core.modsets import ModSetManager, ModSetError
from ..downloads.engine import Downloader, DownloadError
from ..java.detect import JavaInstall, detect_all, probe, select_java
from ..java.runtime import ensure_runtime
from ..minecraft.endpoints import DEFAULT, Endpoints
from ..minecraft.installer import Installer, InstallError
from ..minecraft.launch import (CrashReport, GameProcess, LaunchError, LaunchSpec, analyze_exit, build_command,
                                split_args)
from ..minecraft.loaders import LoaderError, install_loader
from ..minecraft.metadata import VersionMeta
from ..minecraft.paths import GamePaths
from ..minecraft.progress import ProgressEvent
from ..minecraft.versions import load_manifest

log = logging.getLogger(__name__)
Emit = Callable[[ProgressEvent], None]


class JavaError(Exception):
    pass


@dataclass
class LaunchConfig:
    root: Path
    java_path: str = ""
    ram_max_mb: int = 4096
    ram_min_mb: int = 0
    jvm_args: str = ""
    limit_kbps: int = 0
    workers: int = 8
    width: int = 0
    height: int = 0
    launcher_version: str = "0.4.0"
    tracker: object = None                 # download-center job (cancel/pause/progress); None = untracked
    limiter: object = None                 # shared RateLimiter
    tracker_factory: object = None         # callable(title, kind) -> context manager yielding a tracker


@dataclass
class Prepared:
    command: list
    cwd: Path
    meta: VersionMeta
    java: JavaInstall
    version_id: str
    loader_version: str = ""
    warnings: list = field(default_factory=list)


def resolve_java(manual: str, required: int, paths: GamePaths, dl: Downloader, component: str, ep: Endpoints,
                 emit: Emit, cancel, warnings: list) -> JavaInstall:
    if manual:
        inst = probe(manual, "manual")
        if not inst:
            raise JavaError(f"The selected Java executable does not work: {manual}")
        if inst.major < required:
            raise JavaError(f"This game needs Java {required} or newer, but the selected Java is {inst.major}. "
                            "Choose another Java or switch to automatic selection.")
        if inst.major > required:
            warnings.append(f"Using Java {inst.major} although Java {required} is recommended for this version.")
        return inst
    installs = detect_all(extra_roots=[paths.runtime])
    best, exact = select_java(installs, required)
    if best:
        if not exact:
            warnings.append(f"Java {required} was not found; using Java {best.major}.")
        return best
    emit(ProgressEvent("java", f"Java {required} not found - downloading the official runtime…", -1))
    try:
        return ensure_runtime(component, paths, dl, ep, emit, cancel)
    except DownloadError as e:
        raise JavaError(f"No Java {required}+ is installed and the runtime download failed: {e}") from e


def prepare_launch(inst: Instance, cfg: LaunchConfig, auth: AuthSession, game_dir: Path, emit: Optional[Emit] = None,
                   cancel: Optional[threading.Event] = None, ep: Endpoints = DEFAULT,
                   session: Optional[requests.Session] = None) -> Prepared:
    emit = emit or (lambda e: None)
    paths = GamePaths(Path(cfg.root))
    dl = Downloader(workers=cfg.workers, limit_bps=cfg.limit_kbps * 1024, session=session, limiter=cfg.limiter, tracker=cfg.tracker)
    warnings: list[str] = []
    try:
        try:                                         # each (version, loader) has its own mods + dependencies
            res = ModSetManager(game_dir).activate(inst.modset_key)
        except ModSetError as e:
            raise LaunchError(str(e)) from e
        if res.changed:
            emit(ProgressEvent("metadata", f"Mod set {inst.modset_key}: {res.restored} file(s) restored", -1))
        warnings += [f"Mod file name clash kept both files: {c}" for c in res.conflicts]
        emit(ProgressEvent("metadata", "Checking Minecraft versions…", -1))
        try:
            manifest = load_manifest(dl, paths.cache, ep)
        except (DownloadError, ValueError) as e:
            log.warning("version manifest unavailable: %s", e)
            manifest = None
        inst_dl = Installer(paths, dl, ep)
        base = inst_dl.meta(inst.mc_version, manifest, cancel)
        java = resolve_java(inst.java_path or cfg.java_path, base.java_major, paths, dl, base.java_component, ep,
                            emit, cancel, warnings)
        inst_dl.install(inst.mc_version, emit, cancel, manifest)                    # vanilla first (loaders need it)
        version_id, loader_version = inst.mc_version, ""
        if inst.loader != "Vanilla":
            li = install_loader(inst.loader, inst.mc_version, inst.loader_version or None, paths, dl, java.path, ep, emit, cancel)
            version_id, loader_version = li.version_id, li.loader_version
        meta = inst_dl.install(version_id, emit, cancel, manifest)
        if meta.java_major > java.major:                                           # loader may need a newer Java
            java = resolve_java("" if not (inst.java_path or cfg.java_path) else (inst.java_path or cfg.java_path),
                                meta.java_major, paths, dl, meta.java_component, ep, emit, cancel, warnings)
        emit(ProgressEvent("launch", "Preparing launch…", 98))
        spec = LaunchSpec(meta, paths, game_dir, java.path, auth, ram_max_mb=cfg.ram_max_mb, ram_min_mb=cfg.ram_min_mb,
                          jvm_args=split_args(cfg.jvm_args), width=cfg.width, height=cfg.height,
                          launcher_version=cfg.launcher_version, logging_args=inst_dl.logging_arg(meta),
                          assets_dir=inst_dl.asset_dirs(meta, game_dir))
        game_dir.mkdir(parents=True, exist_ok=True)
        cmd = build_command(spec)
        return Prepared(cmd, game_dir, meta, java, version_id, loader_version, warnings)
    except (InstallError, LoaderError, DownloadError) as e:
        raise LaunchError(str(e)) from e


def run_game(prep: Prepared, on_line: Callable[[str], None], on_started: Optional[Callable[[GameProcess], None]] = None
             ) -> tuple[int, Optional[CrashReport]]:
    gp = GameProcess(prep.command, prep.cwd, on_line)
    gp.start()
    if on_started:
        on_started(gp)
    code = gp.wait()
    return code, analyze_exit(prep.cwd, code, list(gp.tail), gp.started_at)
