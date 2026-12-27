"""Official Mojang version manifest (release + snapshot + legacy types)."""
from __future__ import annotations
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from ..downloads.engine import Downloader, DownloadError
from .endpoints import DEFAULT, Endpoints

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class VersionEntry:
    id: str
    type: str            # release | snapshot | old_beta | old_alpha
    url: str
    sha1: str = ""
    release_time: str = ""


class VersionManifest:
    def __init__(self, entries: list[VersionEntry], latest: dict):
        self.entries, self.latest = entries, latest
        self._by_id = {e.id: e for e in entries}

    def get(self, vid: str) -> Optional[VersionEntry]:
        return self._by_id.get(vid)

    def filter(self, types: Iterable[str] = ("release",)) -> list[VersionEntry]:
        t = set(types)
        return [e for e in self.entries if e.type in t]

    def ids(self, types: Iterable[str] = ("release",)) -> list[str]:
        return [e.id for e in self.filter(types)]


def parse_manifest(data: dict) -> VersionManifest:
    if not isinstance(data, dict) or "versions" not in data:
        raise ValueError("Invalid version manifest")
    entries = []
    for v in data["versions"]:
        try:
            entries.append(VersionEntry(v["id"], v["type"], v["url"], v.get("sha1", ""), v.get("releaseTime", "")))
        except KeyError:
            continue
    return VersionManifest(entries, data.get("latest", {}))


def load_manifest(dl: Downloader, cache_dir: Path, endpoints: Endpoints = DEFAULT, max_age: int = 3600,
                  force: bool = False) -> VersionManifest:
    """Fresh manifest if the cache is stale; falls back to the cache when offline."""
    cache = Path(cache_dir) / "version_manifest.json"
    fresh = cache.is_file() and (time.time() - cache.stat().st_mtime) < max_age
    if fresh and not force:
        try:
            return parse_manifest(json.loads(cache.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            pass
    try:
        data = dl.get_json(endpoints.version_manifest)
        manifest = parse_manifest(data)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data), encoding="utf-8")
        return manifest
    except (DownloadError, ValueError) as e:
        if cache.is_file():
            log.warning("version manifest fetch failed (%s); using cached copy", e)
            return parse_manifest(json.loads(cache.read_text(encoding="utf-8")))
        raise
