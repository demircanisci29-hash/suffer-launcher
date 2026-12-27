"""Design tokens of the Liquid Black Hole design system.

Every colour, radius, size and duration used by the interface comes from here. No Qt import: this is plain data, so tests and
tools can use it without a GUI. To restyle the launcher, change a value here or register another `Palette` in `THEMES`."""
from __future__ import annotations
from dataclasses import dataclass

from ...core.config import THEME_IDS


@dataclass(frozen=True)
class Palette:
    id: str
    name: str
    description: str = ""
    # deep space, darkest first
    bg0: str = "#050509"
    bg1: str = "#0B0B12"
    bg2: str = "#10101A"
    # white light on glass: fill and edge opacities (thin, regular, strong)
    glass: tuple[float, float, float] = (0.07, 0.10, 0.15)
    edge: tuple[float, float, float] = (0.22, 0.35, 0.55)
    # accents
    accent: str = "#A78BFA"            # cosmic purple
    accent2: str = "#65BFFF"           # electric blue
    deep: str = "#6D45C5"              # deep purple: filled controls (light text on top)
    # text. `muted` cannot reach 4.5:1 even on plain bg1, so it is only for placeholders, disabled text and decoration
    text: str = "#F5F3FF"
    text2: str = "#AAA8BD"
    muted: str = "#77758B"
    # status
    success: str = "#55D6A0"
    warning: str = "#FFCC70"
    error: str = "#FF647C"


THEMES: dict[str, Palette] = {p.id: p for p in (
    Palette("liquid_blackhole", "Liquid Black Hole", "Cosmic purple and electric blue"),
    Palette("blueshift", "Blueshift", "Cold, blue light falling inwards", accent="#7DB4FF", accent2="#5FE0FF", deep="#2C5CC0"),
    Palette("redshift", "Redshift", "Warm light escaping the disk", accent="#FF9F7C", accent2="#FFC96B", deep="#A8432F"),
)}
DEFAULT_THEME = "liquid_blackhole"
assert set(THEMES) == set(THEME_IDS), "core.config.THEME_IDS and ui.liquid.tokens.THEMES must list the same themes"


class Radius:
    WINDOW, PANEL, CARD, ROW, CONTROL, SMALL = 14, 20, 18, 16, 12, 9


class Type:
    """Font sizes in pixels."""
    DISPLAY, TITLE, HEADING, SUBHEAD, BODY, LABEL, CAPTION, MICRO = 30, 26, 18, 16, 14, 13, 12, 11


class Timing:
    """Animation lengths in milliseconds."""
    HOVER, PRESS, LIGHT, SELECT, PAGE, DIALOG, TOAST, FADE, WINDOW = 160, 90, 180, 240, 240, 210, 220, 900, 320


class Glass:
    """How strong the dark tint inside the glass is. It keeps text readable over any video (see contrast.py)."""
    SMOKE = {"panel": 0.62, "card": 0.62, "row": 0.62, "bar": 0.64, "button": 0.40, "inset": 0.46, "chip": 0.34, "nested": 0.30, "popup": 0.965}


HALO = 4                               # px around every control, reserved for focus ring and glow
PANEL_PAD = (7, 5, 7, 11)              # px around panels and cards, reserved for the shadow (left, top, right, bottom)
CONTROL_HEIGHT = {"sm": 30, "md": 36, "lg": 44, "xl": 62}      # visible height; the widget is 2 x HALO taller
