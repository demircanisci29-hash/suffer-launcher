"""The resource pack "Suffer Black Hole": a black hole behind the inventory and every other window of the game (drawn by tools/make_texture_pack.py).

`assets/packs/black-hole.zip` holds the large pictures once, as steps of brightness, and the small ones for every launcher theme. Installing it puts a
finished pack in the colours of the theme into the profile: for the large pictures only the table of colours inside the PNG files is replaced."""
from __future__ import annotations
import io
import json
import logging
import os
import struct
import zipfile
import zlib
from pathlib import Path

from ..paths import ASSETS
from ..utils.files import patiently
from .packs import PackFile, get_active_packs, set_pack_enabled

log = logging.getLogger(__name__)
SOURCE = ASSETS / "packs" / "black-hole.zip"
NAME = "Suffer Black Hole.zip"
VERSIONS = ("26.3", "1.21.11")                          # the titles of windows are only readable where the pack has a text shader for the version
DRAWN = 1                                                # raised when the pictures change: profiles with an older pack are offered the new one
# The colours of the gas from dark to hot and the names of the themes (the same as in ingame_menu/.../Theme.java)
AT = (0, .12, .32, .56, .78, 1)
GAS = {"liquid_blackhole": (0x020206, 0x140C34, 0x4A34B2, 0x7A74F4, 0xB0D0FF, 0xFFFFFF),
       "blueshift": (0x010308, 0x061636, 0x144EB0, 0x3A9EF6, 0x96E2FF, 0xFFFFFF),
       "redshift": (0x050204, 0x2C0A12, 0x9E301E, 0xF47E3A, 0xFFCE8A, 0xFFFCF2)}
TITLES = {"liquid_blackhole": "Liquid Black Hole", "blueshift": "Blueshift", "redshift": "Redshift"}
ACCENT = {"liquid_blackhole": 0xA78BFA, "blueshift": 0x7DB4FF, "redshift": 0xFF9F7C}
EDGE = 16                                                # the first colours are for the soft outline: see `palette`


def gas(theme: str, v: float) -> tuple[int, int, int]:
    """The colour of the gas at this brightness (0 to 1)."""
    ramp = GAS[theme]
    k = next((i for i in range(1, len(AT) - 1) if v <= AT[i]), len(AT) - 1)
    t = min(1.0, max(0.0, (v - AT[k - 1]) / (AT[k] - AT[k - 1])))
    return tuple(round((ramp[k - 1] >> s & 255) * (1 - t) + (ramp[k] >> s & 255) * t) for s in (16, 8, 0))


def palette(theme: str) -> bytes:
    """0 is nothing, 1 to 15 are the outline with more and more opacity, from 16 on brightness."""
    return bytes(c for i in range(256) for c in gas(theme, .40 if i < EDGE else (i - EDGE) / (255 - EDGE)))


def recolour(png: bytes, colours: bytes) -> bytes:
    """The same PNG file with another table of colours."""
    out, at = [png[:8]], 8
    while at < len(png):
        n, kind = struct.unpack(">I", png[at:at + 4])[0], png[at + 4:at + 8]
        data = colours if kind == b"PLTE" else png[at + 8:at + 8 + n]
        out.append(struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data)))
        at += 12 + n
    return b"".join(out)


def fits(mc_version: str) -> bool:
    return SOURCE.is_file() and mc_version in VERSIONS


def build(theme: str) -> bytes:
    """The finished pack in the colours of this theme."""
    theme = theme if theme in GAS else next(iter(GAS))
    colours, b = palette(theme), io.BytesIO()
    with zipfile.ZipFile(SOURCE) as src, zipfile.ZipFile(b, "w") as dst:
        for i in sorted(src.infolist(), key=lambda i: i.filename):
            where, _, name = i.filename.partition("/")
            if where == "window":
                data = recolour(src.read(i), colours)
            elif where == "all" or where == theme:
                data = src.read(i)
            else:
                continue
            dst.writestr(zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0)), data, zipfile.ZIP_STORED if name.endswith(".png") else zipfile.ZIP_DEFLATED)
        meta = json.loads(src.read("pack.mcmeta"))
        meta["suffer"] = {"theme": theme, "drawn": DRAWN}                       # for `state`; Minecraft does not look at it
        meta["pack"]["description"] = [{"text": "Suffer Black Hole", "color": f"#{ACCENT[theme]:06X}"}, {"text": f"  {TITLES[theme]}\nA black hole behind your inventory", "color": "gray"}]
        dst.writestr(zipfile.ZipInfo("pack.mcmeta", (2027, 1, 1, 0, 0, 0)), json.dumps(meta, indent=1))
    return b.getvalue()


def state(instance_dir: Path, theme: str) -> str:
    """What can be done for this profile: "add", "update" (an older drawing), "recolour" (the theme has changed since) or "" (everything is there)."""
    path = Path(instance_dir) / "resourcepacks" / NAME
    if not path.is_file():
        return "add"
    try:
        with zipfile.ZipFile(path) as z:
            about = json.loads(z.read("pack.mcmeta")).get("suffer", {})
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        return "update"
    if about.get("drawn") != DRAWN:
        return "update"
    return "" if about.get("theme") == theme else "recolour"


def install(instance_dir: Path, theme: str) -> Path:
    """Put the pack into the profile and switch it on, above all others. One that is there already is replaced."""
    path = Path(instance_dir) / "resourcepacks" / NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    try:
        tmp.write_bytes(build(theme))
        patiently(lambda: os.replace(tmp, path))
    finally:
        tmp.unlink(missing_ok=True)
    set_pack_enabled(instance_dir, PackFile(path.stem, path, True, "zip", path.stat().st_size), True)
    log.info("resource pack installed: %s", path.name)
    return path
