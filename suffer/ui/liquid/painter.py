"""Paints the glass. Every surface in the launcher is one of the `MATERIALS` below, drawn from the same optical layers:

    layered shadow -> dark smoke -> frosted light -> accent refraction -> light band -> top reflection -> thick lens edge
    -> bright rim -> colour fringe

The result is rendered once into a pixmap and shared: 200 equally sized rows use one pixmap, not 200. Hover, press and selection
are separate light-only pixmaps that are blended on top, so an animation is two or three blits per frame instead of new drawing.
Nothing here blurs live content and no QGraphicsEffect is involved."""
from __future__ import annotations
import math
from collections import OrderedDict
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

from .theme import black, mix, theme, white
from .tokens import HALO, PANEL_PAD, Glass

NO_PEN = Qt.PenStyle.NoPen


@dataclass(frozen=True)
class Material:
    smoke: float                                      # dark tint inside the glass
    frost: float = 1.0                                # white light in the body
    rim: float = 1.0                                  # bright edge
    sheen: float = 0.065                              # reflection at the top
    tint: float = 0.10                                # purple / blue refraction in the corners
    edge: float = 0.13                                # thickness of the glass: light bent inside the border
    band: float = 0.032                               # diagonal light band
    shadow: tuple[tuple[float, float, float], ...] = ((0.34, 3, 1), (0.30, 9, 3))      # (opacity, spread, drop) per layer
    fill: tuple[str, str, float] | None = None        # coloured body: role left, role right, opacity
    glow: tuple[str, float, float] | None = None      # coloured light around the shape: role, opacity, spread
    depth: float = 0.0                                # coloured bodies: lighter above, darker below
    sunken: bool = False                              # inputs and tracks: light comes from inside the bottom edge


S = Glass.SMOKE
SMALL_SHADOW = ((0.30, 2, 1), (0.22, 4, 1))
MATERIALS: dict[str, Material] = {
    "panel": Material(S["panel"]),
    "bar": Material(S["bar"], frost=.9, tint=.09),
    "card": Material(S["card"], sheen=.07, shadow=((0.32, 3, 1), (0.26, 8, 3))),
    "row": Material(S["row"], frost=.9, sheen=.05, tint=.07, band=.024, shadow=((0.28, 2, 1), (0.22, 6, 2))),
    "nested": Material(S["nested"], frost=.35, rim=.62, sheen=.02, tint=.03, edge=.05, band=.0, shadow=()),
    "popup": Material(S["popup"], frost=.42, rim=.85, sheen=.05, tint=.20, band=.02, shadow=((0.45, 4, 1), (0.42, 12, 4))),
    "button": Material(S["button"], frost=1.6, sheen=.11, tint=.08, edge=.15, band=.0, shadow=SMALL_SHADOW),
    "ghost": Material(0.0, frost=0, rim=0, sheen=0, tint=0, edge=0, band=0, shadow=()),
    "primary": Material(.20, frost=.55, rim=1.15, sheen=.16, tint=.0, edge=.16, band=.05, shadow=SMALL_SHADOW, fill=("deep", "deep2", .86), glow=("accent", .26, 4), depth=.12),
    "danger": Material(.34, frost=.35, rim=.8, sheen=.12, tint=.0, edge=.10, band=.0, shadow=SMALL_SHADOW, fill=("error", "error", .24)),
    "launch": Material(.10, frost=.20, rim=1.7, sheen=.21, tint=.0, edge=.32, band=.05, depth=.24, shadow=((0.40, 4, 2), (0.30, 9, 4)), fill=("deep", "deep2", .88), glow=("accent", .42, 13)),
    "launch-danger": Material(.30, frost=.3, rim=1.3, sheen=.22, tint=.0, edge=.22, band=.07, depth=.16, shadow=((0.40, 4, 2), (0.30, 9, 4)), fill=("error", "error", .34), glow=("error", .26, 12)),
    "inset": Material(S["inset"], frost=.35, rim=.72, sheen=0, tint=.0, edge=0, band=0, shadow=(), sunken=True),
    "check": Material(S["inset"], frost=.5, rim=1.7, sheen=0, tint=0, edge=0, band=0, shadow=(), sunken=True),
    "track": Material(.52, frost=.4, rim=1.25, sheen=0, tint=0, edge=0, band=0, shadow=(), sunken=True),
    "track-on": Material(.10, frost=.3, rim=1.0, sheen=.18, tint=0, edge=.10, band=0, shadow=(), fill=("accent", "accent2", .82)),
    "knob": Material(.0, frost=0, rim=1.6, sheen=.35, tint=0, edge=.30, band=0, shadow=((0.42, 2, 1), (0.25, 4, 1)), fill=("knob", "knob2", .97)),
    "chip": Material(S["chip"], frost=.9, rim=.72, sheen=.07, tint=.0, edge=.05, band=0, shadow=()),
    "nav": Material(.10, frost=.75, rim=.95, sheen=.12, tint=.0, edge=.12, band=.03, shadow=SMALL_SHADOW, fill=("accent", "accent2", .20), glow=("accent", .14, 4)),
}


@dataclass(frozen=True)
class GlassSpec:
    """What to draw. Hashable, because it is part of the cache key."""
    kind: str = "panel"
    radius: float = 20.0
    pad: tuple[float, float, float, float] = PANEL_PAD       # room around the visible shape
    state: str = "rest"                                      # rest | hover | press | selected | focus


# ---------------------------------------------------------------- cache
class _Cache:
    """Least-recently-used pixmaps with a byte budget. One instance for the whole application."""

    def __init__(self, budget: int):
        self.budget, self.bytes, self.hits, self.misses = budget, 0, 0, 0
        self._d: OrderedDict[tuple, QPixmap] = OrderedDict()

    @staticmethod
    def _size(pm: QPixmap) -> int:
        return pm.width() * pm.height() * 4

    def get(self, key: tuple, make) -> QPixmap:
        pm = self._d.get(key)
        if pm is not None:
            self.hits += 1
            self._d.move_to_end(key)
            return pm
        self.misses += 1
        pm = self._d[key] = make()
        self.bytes += self._size(pm)
        self.trim()
        return pm

    def trim(self) -> None:
        while self.bytes > self.budget and len(self._d) > 1:
            self.bytes -= self._size(self._d.popitem(last=False)[1])

    def clear(self) -> None:
        self._d.clear(); self.bytes = 0

    def __len__(self) -> int:
        return len(self._d)


cache = _Cache(48 * 1024 * 1024)


def set_cache_budget(megabytes: int) -> None:
    cache.budget = megabytes * 1024 * 1024
    cache.trim()


def glass(w: int, h: int, dpr: float, spec: GlassSpec) -> QPixmap:
    """The finished pixmap for a widget of w x h logical pixels."""
    return cache.get((w, h, round(dpr * 100), spec, theme.revision), lambda: _render(w, h, dpr, spec))


def body_rect(w: float, h: float, spec: GlassSpec) -> QRectF:
    l, t, r, b = spec.pad
    return QRectF(l, t, max(2.0, w - l - r), max(2.0, h - t - b))


def shape(rect: QRectF, radius: float) -> QPainterPath:
    r = min(radius, rect.width() / 2, rect.height() / 2)
    path = QPainterPath()
    path.addRoundedRect(rect, r, r)
    return path


# ---------------------------------------------------------------- layers
def _role(name: str) -> QColor:
    if name == "deep2":                               # right end of filled controls: bluer, still dark enough for light text
        return mix(theme.color("deep"), theme.color("accent2"), .16)
    if name == "knob":
        return mix(theme.color("text"), theme.color("accent"), .06)
    if name == "knob2":
        return mix(theme.color("text"), theme.color("accent2"), .30)
    return theme.color(name)


def _a(c: QColor, alpha: float) -> QColor:
    out = QColor(c)
    out.setAlphaF(max(0.0, min(1.0, alpha)))
    return out


def _lin(a: QPointF, b: QPointF, *stops) -> QBrush:
    g = QLinearGradient(a, b)
    for t, c in stops:
        g.setColorAt(t, c)
    return QBrush(g)


def _rad(c: QPointF, r: float, *stops) -> QBrush:
    g = QRadialGradient(c, max(1.0, r))
    for t, col in stops:
        g.setColorAt(t, col)
    return QBrush(g)


def soft_halo(p: QPainter, rect: QRectF, radius: float, color: QColor, alpha: float, spread: float, dy: float = 0.0) -> None:
    """A blurred-looking shape built from stacked outlines (quadratic fall-off). Drawn once, then cached with the surface."""
    n = max(3, min(16, round(spread * 1.6)))
    p.setPen(NO_PEN)
    for i in range(n):
        d = spread * (1 - math.sqrt((i + .5) / n))
        p.setBrush(_a(color, alpha / n * 1.9))
        r = rect.adjusted(-d, -d, d, d).translated(0, dy)
        p.drawRoundedRect(r, radius + d, radius + d)


def _outside(w: int, h: int, path: QPainterPath) -> QPainterPath:
    full = QPainterPath()
    full.addRect(QRectF(0, 0, w, h))
    return full.subtracted(path)


def _stroke(p: QPainter, rect: QRectF, radius: float, inset: float, width: float, brush: QBrush) -> None:
    r = rect.adjusted(inset, inset, -inset, -inset)
    if r.width() > 2 and r.height() > 2:
        p.strokePath(shape(r, max(1.0, radius - inset)), QPen(brush, width))


def _render(w: int, h: int, dpr: float, spec: GlassSpec) -> QPixmap:
    pm = QPixmap(max(1, math.ceil(w * dpr)), max(1, math.ceil(h * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    m, r = MATERIALS[spec.kind], body_rect(w, h, spec)
    rad = min(spec.radius, r.width() / 2, r.height() / 2)
    path = shape(r, rad)
    if spec.state == "rest":
        _body(p, w, h, r, rad, path, m)
    elif spec.state == "hover":
        _hover(p, r, rad, path, m)
    elif spec.state == "press":
        p.fillPath(path, _lin(r.topLeft(), r.bottomLeft(), (0, black(.30)), (.5, black(.14)), (1, black(.06))))
    elif spec.state == "selected":
        _selected(p, w, h, r, rad, path)
    elif spec.state == "focus":
        soft_halo(p, r, rad, theme.color("accent2"), .34, min(HALO, 4))
        _stroke(p, r, rad, -1.4, 1.6, QBrush(theme.color("accent2", .95)))
        clip = p.compositionMode()                    # keep the inside clear: the ring sits around the control
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear); p.fillPath(shape(r.adjusted(.4, .4, -.4, -.4), rad - .4), QBrush(Qt.GlobalColor.black)); p.setCompositionMode(clip)
    p.end()
    return pm


def _body(p: QPainter, w: int, h: int, r: QRectF, rad: float, path: QPainterPath, m: Material) -> None:
    k = theme.intensity
    g0, g1, g2 = theme.palette.glass
    e0, e1, e2 = theme.palette.edge
    tl, tr, bl, br = r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()
    small = min(r.width(), r.height())
    # shadow and glow stay outside the shape, otherwise they would darken the see-through body
    if m.shadow or m.glow:
        p.save(); p.setClipPath(_outside(w, h, path))
        if m.glow:
            role, alpha, spread = m.glow
            soft_halo(p, r, rad, _role(role), alpha * min(1.2, k), spread, spread * .14)
        for alpha, spread, dy in m.shadow:
            soft_halo(p, r, rad, QColor(0, 0, 4), alpha, spread, dy)
        p.restore()
    if m.smoke > 0:
        p.fillPath(path, _lin(tl, bl, (0, theme.color("bg2", m.smoke - .03)), (1, theme.color("bg0", min(1.0, m.smoke + .05)))))
    if m.fill:
        a, b, alpha = _role(m.fill[0]), _role(m.fill[1]), m.fill[2]
        p.fillPath(path, _lin(tl, tr, (0, _a(a, alpha)), (1, _a(b, alpha))))
        if m.depth:
            p.fillPath(path, _lin(tl, bl, (0, theme.color("accent", m.depth * 1.3)), (.30, theme.color("accent", 0)), (.45, black(0)), (1, black(m.depth))))
    if m.sunken:                                      # light enters from below, shade falls in from above
        p.fillPath(path, _lin(tl, QPointF(tl.x(), tl.y() + min(12.0, r.height() * .5)), (0, black(.34)), (1, black(0))))
        p.fillPath(path, _lin(bl, tl, (0, white(g1 * m.frost * k)), (.5, white(g0 * m.frost * k)), (1, white(0))))
        _stroke(p, r, rad, .5, 1.0, _lin(tl, bl, (0, white(e0 * .62 * m.rim)), (.55, white(e0 * m.rim)), (1, white(e1 * m.rim * k))))
        return
    if m.frost:
        f, ice = m.frost * k, mix(white(1), theme.color("accent"), .24)      # slightly tinted light: crystal, not grey
        p.fillPath(path, _lin(tl, br, (0, _a(ice, g1 * .85 * f)), (.16, _a(ice, g0 * .70 * f)), (.60, _a(ice, g0 * .48 * f)), (1, _a(ice, g0 * .95 * f))))
    p.save(); p.setClipPath(path)
    if m.tint:                                        # white light splits into the two accents at opposite corners
        reach = max(small * 1.2, min(r.width(), 520) * .62)
        p.fillRect(r, _rad(QPointF(tl.x() + r.width() * .06, tl.y() - small * .12), reach, (0, theme.color("accent", m.tint * k)), (.5, theme.color("accent", m.tint * .34 * k)), (1, theme.color("accent", 0))))
        p.fillRect(r, _rad(QPointF(br.x() - r.width() * .05, br.y() + small * .14), reach, (0, theme.color("accent2", m.tint * .92 * k)), (.5, theme.color("accent2", m.tint * .28 * k)), (1, theme.color("accent2", 0))))
    if m.band and r.width() > 60:                     # a soft diagonal band, like a window reflected in the surface
        d = min(r.width(), r.height() * 2.6)
        x = r.left() + r.width() * .30
        p.fillRect(r, _lin(QPointF(x, tl.y()), QPointF(x + d * .62, tl.y() + d * .36), (0, white(0)), (.34, white(m.band * k)), (.44, white(m.band * 1.5 * k)), (.47, white(m.band * .5 * k)), (1, white(0))))
    if m.sheen:                                       # specular reflection of the light above
        sh = min(r.height() * .52, 40.0)
        p.fillRect(QRectF(r.left(), r.top(), r.width(), sh), _lin(tl, QPointF(tl.x(), tl.y() + sh), (0, white(m.sheen * k)), (.35, white(m.sheen * .42 * k)), (1, white(0))))
        hot = min(r.width() * .42, 150.0)             # hottest point near the top left
        p.fillRect(r, _rad(QPointF(r.left() + min(r.width() * .20, 90), r.top() - hot * .30), hot, (0, white(m.sheen * k)), (1, white(0))))
    if m.edge:                                        # the border is thick: light bends inside it
        steps = 5 if small > 30 else 4
        for i in range(steps):
            a = m.edge * (g2 / .15) * (1 - i / steps) ** 2 * k        # the "strong" glass light lives in the border
            _stroke(p, r, rad, 1.0 + i * 1.05, 1.1, _lin(tl, br, (0, white(a)), (.35, white(a * .30)), (.62, white(a * .12)), (1, white(a * .85))))
        glow = min(r.height() * .42, 30.0)            # light leaving through the lower edge
        p.fillRect(QRectF(r.left(), r.bottom() - glow, r.width(), glow), _lin(bl, QPointF(bl.x(), bl.y() - glow), (0, theme.color("accent2", m.edge * .62 * k)), (1, theme.color("accent2", 0))))
    p.restore()
    if m.rim:
        q = m.rim * (.62 + .38 * k)
        fr = min(.34, .20 * q)                        # colour fringe just inside the rim
        _stroke(p, r, rad, 1.3, .9, _lin(tl, br, (0, theme.color("accent2", fr)), (.30, theme.color("accent2", 0)), (.70, theme.color("accent", 0)), (1, theme.color("accent", fr * 1.15))))
        _stroke(p, r, rad, .5, 1.0, _lin(tl, br, (0, white(min(.95, e2 * 1.15 * q))), (.20, white(e1 * q)), (.50, white(e0 * .66 * q)), (.78, white(e0 * q)), (1, white(min(.95, e1 * 1.2 * q)))))


def _hover(p: QPainter, r: QRectF, rad: float, path: QPainterPath, m: Material) -> None:
    """Only the extra light of the hovered state; blended over the resting glass."""
    k = theme.intensity
    if not m.rim:                                     # ghost controls get their glass on hover
        p.fillPath(path, _lin(r.topLeft(), r.bottomLeft(), (0, white(.13 * k)), (1, white(.07 * k))))
        _stroke(p, r, rad, .5, 1.0, _lin(r.topLeft(), r.bottomRight(), (0, white(.34)), (.5, white(.12)), (1, white(.24))))
        return
    p.fillPath(path, _lin(r.topLeft(), r.bottomLeft(), (0, white(.085 * k)), (1, white(.045 * k))))
    p.save(); p.setClipPath(path)
    p.fillRect(r, _rad(QPointF(r.center().x(), r.bottom() + r.height() * .2), max(r.width() * .55, r.height()), (0, theme.color("accent", .16 * k)), (1, theme.color("accent", 0))))
    p.restore()
    _stroke(p, r, rad, .5, 1.1, _lin(r.topLeft(), r.bottomRight(), (0, white(.50)), (.5, theme.color("accent", .40)), (1, theme.color("accent2", .55))))


def _selected(p: QPainter, w: int, h: int, r: QRectF, rad: float, path: QPainterPath) -> None:
    p.save(); p.setClipPath(_outside(w, h, path)); soft_halo(p, r, rad, theme.color("accent"), .30, 7); p.restore()
    p.fillPath(path, _lin(r.topLeft(), r.bottomRight(), (0, theme.color("accent", .17)), (1, theme.color("accent2", .11))))
    _stroke(p, r, rad, .6, 1.5, _lin(r.topLeft(), r.bottomRight(), (0, theme.color("accent", .95)), (.5, theme.color("accent", .45)), (1, theme.color("accent2", .9))))


# ---------------------------------------------------------------- light that follows the pointer
_sprites: dict[tuple, QPixmap] = {}


def light_sprite(radius: int, dpr: float) -> QPixmap:
    """Soft round light in the theme colours, shared by every surface."""
    key = (radius, round(dpr * 100), theme.revision)
    pm = _sprites.get(key)
    if pm is None:
        if len(_sprites) > 8:
            _sprites.clear()
        pm = QPixmap(math.ceil(radius * 2 * dpr), math.ceil(radius * 2 * dpr))
        pm.setDevicePixelRatio(dpr); pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        c, a, b = QPointF(radius, radius), mix(theme.color("accent2"), white(1), .35), theme.color("accent")
        p.fillRect(QRectF(0, 0, radius * 2, radius * 2), _rad(c, radius, (0, _a(a, .30)), (.22, _a(mix(a, b, .5), .17)), (.5, _a(b, .065)), (.78, _a(b, .014)), (1, _a(b, 0))))
        p.end()
        _sprites[key] = pm
    return pm


def draw_light(p: QPainter, r: QRectF, rad: float, pos: QPointF, strength: float, radius: int) -> None:
    """The pointer's light on one glass surface: a soft pool of light plus a brighter piece of rim next to the pointer."""
    if strength <= .01:
        return
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setClipPath(shape(r.adjusted(.5, .5, -.5, -.5), rad))
    p.setOpacity(p.opacity() * strength)
    p.drawPixmap(QPointF(pos.x() - radius, pos.y() - radius), light_sprite(radius, p.device().devicePixelRatioF()))
    p.setClipping(False)
    rim = _rad(pos, radius * .92, (0, white(.80)), (.35, theme.color("accent2", .55)), (.7, theme.color("accent", .22)), (1, theme.color("accent", 0)))
    p.strokePath(shape(r.adjusted(.5, .5, -.5, -.5), rad), QPen(rim, 1.3))
    p.restore()
