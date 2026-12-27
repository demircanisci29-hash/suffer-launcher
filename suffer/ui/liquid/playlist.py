"""Finding and ordering the background videos. No Qt import."""
from __future__ import annotations
import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)
VIDEO_SUFFIXES = (".mp4", ".m4v", ".mov", ".webm", ".mkv")


def natural_key(p: Path) -> list:
    """"clip 10" after "clip 2"."""
    return [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.split(r"(\d+)", p.name.lower()) if t]


def discover(folder: Path | str) -> list[Path]:
    """Every supported video directly inside `folder`, in natural order. Hidden, empty and half-written files are ignored.
    A folder that is missing or cannot be read is simply empty: the caller shows the fallback."""
    out = []
    try:
        for p in Path(folder).iterdir():
            n = p.name.lower()
            if n.startswith((".", "~")) or ".part" in n or not n.endswith(VIDEO_SUFFIXES):
                continue
            try:
                if p.is_file() and p.stat().st_size > 0:
                    out.append(p)
            except OSError:
                continue
    except OSError as e:
        log.info("background folder %s cannot be read: %s", folder, e)
    return sorted(out, key=natural_key)


class Playlist:
    """The order of the videos plus what is known about broken ones. A broken file is skipped until the next `load`."""

    def __init__(self):
        self.items: list[Path] = []
        self.bad: dict[Path, str] = {}
        self.current: Path | None = None

    def load(self, items: list[Path]) -> None:
        self.items, self.bad = list(items), {}
        if self.current not in self.items:
            self.current = None

    def playable(self) -> list[Path]:
        return [p for p in self.items if p not in self.bad]

    def mark_bad(self, p: Path, reason: str) -> None:
        log.warning("background video %s cannot be played: %s", p.name, reason)
        self.bad[p] = reason

    def next(self) -> Path | None:
        """The next playable video after the current one; None if there is no *other* one."""
        n = len(self.items)
        start = self.items.index(self.current) if self.current in self.items else -1
        for k in range(1, n + 1):
            p = self.items[(start + k) % n]
            if p not in self.bad and p != self.current:
                return p
        return None
