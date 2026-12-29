"""The black hole menu inside Minecraft.

It is a small Fabric mod (sources: ingame_menu/, built files: assets/ingame/). Nothing is copied into the player's mods folder: Fabric is
told with a start argument to load one more mod, so the menu is always the one that belongs to this launcher and disappears as soon as the
setting is switched off."""
from __future__ import annotations
import os
from pathlib import Path

from ..minecraft.launch import split_args
from ..paths import INGAME_DIR

_PREFIX, _ADD = "suffer-menu-", "-Dfabric.addMods="


def versions() -> list[str]:
    """The Minecraft versions the menu was built for, newest first."""
    found = [p.stem.removeprefix(_PREFIX) for p in INGAME_DIR.glob(f"{_PREFIX}*.jar")]
    return sorted(found, key=lambda v: [int(x) if x.isdigit() else 0 for x in v.split(".")], reverse=True)


def needs() -> str:
    """What an instance must have, for people."""
    return f"Fabric with Minecraft {' or '.join(versions())}"


def menu_for(mc_version: str, loader: str) -> Path | None:
    """The mod for this instance, None if there is none. 26.3 also fits its bug-fix versions (26.3.1)."""
    if loader != "Fabric":
        return None
    for v in versions():
        if mc_version == v or v.count(".") == 1 and mc_version.startswith(v + "."):
            return INGAME_DIR / f"{_PREFIX}{v}.jar"
    return None


def start_arguments(jar: Path, theme: str, mods_dir: Path, own: str, opening: bool = True) -> str:
    """The player's own start arguments (`own`) and those of the menu. `opening`: also its scene in place of Minecraft's loading screen.
    `split_args` takes the result apart again."""
    args = split_args(own)
    if not any(p.name.startswith(_PREFIX[:-1]) for p in mods_dir.glob("*.jar")):          # otherwise the player has added the mod by hand
        others = [a.removeprefix(_ADD) for a in args if a.startswith(_ADD)]
        args = [a for a in args if not a.startswith(_ADD)] + [_ADD + os.pathsep.join([*others, str(jar)])]
    video = INGAME_DIR / "blackhole.sfv"
    if video.is_file():
        args.append(f"-Dsuffer.menu.video={video}")
    args.append(f"-Dsuffer.menu.theme={theme}")
    if not opening:
        args.append("-Dsuffer.menu.opening=off")
    return " ".join(f'"{a}"' if " " in a else a for a in args)
