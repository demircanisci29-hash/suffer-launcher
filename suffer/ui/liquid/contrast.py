"""Readability maths (WCAG 2 contrast) for text on translucent glass. No Qt import.

The background can be any video, also a very bright one. Two tools keep the text on the glass readable:
  * `required_limit`  strength of the tone curve in BlackHoleCurve.frag. The curve compresses highlights and leaves dark areas
                      alone, so the result holds for every pixel of every video and nothing has to be measured.
  * `required_veil`   opacity of a plain dark layer for a picture of known brightness (used without a graphics card)."""
from __future__ import annotations

from .tokens import Glass, Palette, THEMES, DEFAULT_THEME

RGB = tuple[float, float, float]                 # 0..1, sRGB encoded
MIN_CONTRAST = 4.5                               # WCAG AA for normal text
VEIL_MIN, VEIL_MAX = 0.10, 0.86
LIGHT = 0.052                                    # average white light the painter adds inside a panel at 100 % (test_liquid_design checks it)


def rgb(hex_colour: str) -> RGB:
    h = hex_colour.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))       # type: ignore[return-value]


def luminance(c: RGB) -> float:
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: RGB, b: RGB) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def over(top: RGB, alpha: float, bottom: RGB) -> RGB:
    return tuple(t * alpha + b * (1 - alpha) for t, b in zip(top, bottom))      # type: ignore[return-value]


def glass_backdrop(video: float, veil: float, intensity: float = 1.0, p: Palette | None = None, kind: str = "panel") -> RGB:
    """The colour behind text on a glass surface when the video behind it has the grey level `video` (0..1)."""
    p = p or THEMES[DEFAULT_THEME]
    c = over(rgb(p.bg0), veil, (video, video, video))
    c = over(rgb(p.bg2), Glass.SMOKE[kind], c)
    return over((1.0, 1.0, 1.0), min(1.0, LIGHT * intensity), c)


def required_veil(video: float, intensity: float = 1.0, p: Palette | None = None, target: float = MIN_CONTRAST) -> float:
    """Smallest veil that keeps secondary text readable on glass over a video of brightness `video` (0..1)."""
    p = p or THEMES[DEFAULT_THEME]
    text = rgb(p.text2)
    lo, hi = VEIL_MIN, VEIL_MAX
    if contrast(text, glass_backdrop(video, lo, intensity, p)) >= target:
        return lo
    for _ in range(18):                          # contrast grows steadily with the veil: bisection
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if contrast(text, glass_backdrop(video, mid, intensity, p)) >= target else (mid, hi)
    return hi


def brightest_backdrop(intensity: float = 1.0, p: Palette | None = None, target: float = MIN_CONTRAST) -> float:
    """The brightest grey (0..1) that may be behind the glass so that secondary text still reaches `target`."""
    p = p or THEMES[DEFAULT_THEME]
    text, lo, hi = rgb(p.text2), 0.0, 1.0
    for _ in range(18):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if contrast(text, glass_backdrop(mid, 0.0, intensity, p)) >= target else (lo, mid)
    return lo


def curve(v: float, limit: float) -> float:
    """The tone curve of BlackHoleCurve.frag for a grey value."""
    return v / (1 + limit * v)


def required_limit(intensity: float = 1.0, p: Palette | None = None, target: float = MIN_CONTRAST) -> float:
    """`limit` for the tone curve: a pure white pixel comes out exactly at `brightest_backdrop`."""
    return max(0.0, 1 / max(0.05, brightest_backdrop(intensity, p, target)) - 1)
