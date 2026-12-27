from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


class ProviderError(Exception):
    """Readable message, never contains API keys or tokens."""


@dataclass
class Dependency:
    project_id: str
    version_id: str = ""
    kind: str = "required"            # required | optional | incompatible | embedded


@dataclass
class ModProject:
    source: str                       # "modrinth" | "curseforge"
    id: str
    slug: str = ""
    title: str = ""
    description: str = ""
    author: str = ""
    icon_url: str = ""
    downloads: int = 0
    categories: list = field(default_factory=list)
    url: str = ""                     # project page on the provider's website
    body: str = ""                    # long description (only from get_project)


@dataclass
class ModFile:
    source: str
    project_id: str
    version_id: str
    version_number: str
    filename: str
    url: Optional[str]                # None = the author forbids third-party downloads (never worked around)
    sha1: str = ""
    sha512: str = ""
    size: int = 0
    game_versions: list = field(default_factory=list)
    loaders: list = field(default_factory=list)
    dependencies: list = field(default_factory=list)
    channel: str = "release"          # release | beta | alpha
    published: str = ""
    website_url: str = ""
    name: str = ""                    # human title when known

    @property
    def downloadable(self) -> bool:
        return bool(self.url)


@dataclass
class SearchResult:
    projects: list
    total: int = 0
    offset: int = 0


def loader_filter(loader: str) -> list[str]:
    """Loader names a provider should accept for an instance loader (Quilt can run Fabric mods)."""
    l = loader.lower()
    return {"quilt": ["quilt", "fabric"], "vanilla": []}.get(l, [l])


_RANK = {"release": 0, "beta": 1, "alpha": 2}


def pick_best(files: list[ModFile], allow_prerelease: bool = False) -> Optional[ModFile]:
    """Newest release; if the project has no release for this version, the newest beta, then alpha (flagged by `channel`)."""
    if not files:
        return None
    pool = [f for f in files if f.channel == "release"] or ([] if not allow_prerelease else files)
    if not pool:
        pool = files
    return sorted(pool, key=lambda f: (_RANK.get(f.channel, 3), _neg(f.published)))[0]


def _neg(s: str):
    return tuple(-ord(c) for c in s)             # newest (lexicographically largest ISO timestamp) first
