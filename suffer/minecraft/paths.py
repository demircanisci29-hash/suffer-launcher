from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GamePaths:
    """Shared (versions/libraries/assets/runtime) data lives under `root`; every instance has its own game dir."""
    root: Path

    @property
    def versions(self) -> Path: return self.root / "versions"
    @property
    def libraries(self) -> Path: return self.root / "libraries"
    @property
    def assets(self) -> Path: return self.root / "assets"
    @property
    def runtime(self) -> Path: return self.root / "runtime"
    @property
    def cache(self) -> Path: return self.root / "cache"

    def version_dir(self, vid: str) -> Path: return self.versions / vid
    def version_json(self, vid: str) -> Path: return self.versions / vid / f"{vid}.json"
    def version_jar(self, vid: str) -> Path: return self.versions / vid / f"{vid}.jar"
    def natives_dir(self, vid: str) -> Path: return self.versions / vid / "natives"
    def instance_dir(self, iid: str) -> Path: return self.root / "instances" / iid
