"""Asset + user-data path helpers. PNG artwork is looked up by file stem (e.g. "creeper-icon"), so the folder layout can change
without touching code. The interface itself is painted (suffer/ui/liquid) and needs no PNG."""
import sys
from pathlib import Path


def _root() -> Path:
    if getattr(sys, "frozen", False):  # PyInstaller
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


ROOT = _root()
ASSETS = ROOT / "assets"
USER_DIR = Path.home() / ".suffer_launcher"
LOG_DIR = USER_DIR / "logs"
BLACKHOLE_DIR = ASSETS / "backgrounds" / "blackhole"
BLACKHOLE_VIDEO_DIR = BLACKHOLE_DIR / "video"          # every supported video in here is played (see its README)
BLACKHOLE_STILL = BLACKHOLE_DIR / "still" / "blackhole.jpg"
INGAME_DIR = ASSETS / "ingame"                         # the menu for Minecraft itself, see core/ingame.py

_INDEX: dict[str, Path] = {}


def _index() -> dict[str, Path]:
    if not _INDEX:
        for p in ASSETS.rglob("*.png"):
            _INDEX.setdefault(p.stem, p)
    return _INDEX


def asset(name: str) -> Path:
    p = _index().get(name)
    if p is None:
        raise FileNotFoundError(f"asset not found: {name!r}")
    return p


def has_asset(name: str) -> bool:
    return name in _index()
