"""Ready-made queued jobs."""
from __future__ import annotations
from pathlib import Path
from ..minecraft.endpoints import DEFAULT, Endpoints
from ..minecraft.installer import Installer
from ..minecraft.paths import GamePaths
from ..minecraft.versions import load_manifest
from .center import DownloadCenter, Job
from .engine import DownloadError


def install_version_job(center: DownloadCenter, root: Path, version: str, workers: int = 8, endpoints: Endpoints = DEFAULT) -> Job:
    """Download and verify a Minecraft version in the background so the first launch is instant."""
    def runner(job: Job):
        paths = GamePaths(Path(root))
        dl = center.make_downloader(job, workers)
        job.message = "Reading version information…"
        try:
            manifest = load_manifest(dl, paths.cache, endpoints)
        except (DownloadError, ValueError):
            manifest = None
        Installer(paths, dl, endpoints).install(version, lambda e: setattr(job, "message", e.message), job.cancel, manifest)
        job.message = "Ready"
    return center.submit(f"Minecraft {version}", runner, "game")
