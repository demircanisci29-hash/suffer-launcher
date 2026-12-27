"""Vector artwork: line icons (SVG on a 24 px grid), Minecraft-style blocks and the launcher logo. No image files.

    draw_icon(painter, "folder", rect, colour)
    icon("trash")                        -> QIcon for menus
    block_pixmap("Fabric", 64, dpr)      -> isometric block that stands for a mod loader
    draw_logo(painter, rect)"""
from __future__ import annotations
import math
import random
from collections import OrderedDict

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QConicalGradient, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient
from PySide6.QtSvg import QSvgRenderer

from .theme import mix, theme, white


def _gear() -> str:
    pts = []
    for i in range(8):
        a = math.pi / 4 * i
        for da, r in ((-.27, 6.4), (-.17, 8.7), (.17, 8.7), (.27, 6.4)):
            pts.append(f"{12 + r * math.sin(a + da):.2f} {12 - r * math.cos(a + da):.2f}")
    return "<path d='M" + "L".join(pts) + "z'/><circle cx='12' cy='12' r='2.7'/>"


_C = "<circle cx='12' cy='12' r='8.5'/>"
_F = "fill='currentColor' stroke='none'"
_SVG: dict[str, str] = {
    # navigation
    "home": "<path d='M4 11.1 12 4.4l8 6.7V19a1.5 1.5 0 0 1-1.5 1.5H15v-5.1a1.3 1.3 0 0 0-1.3-1.3h-3.4A1.3 1.3 0 0 0 9 15.4v5.1H5.5A1.5 1.5 0 0 1 4 19z'/>",
    "instances": "<path d='M12 3.2 19.8 7.6v8.8L12 20.8 4.2 16.4V7.6z'/><path d='M4.5 7.8 12 12l7.5-4.2M12 12v8.6'/>",
    "mods": "<path d='M5.7 8.2h2.4a2.2 2.2 0 1 1 3.7 0h2.4a1.7 1.7 0 0 1 1.7 1.7v2.3a2.2 2.2 0 1 1 0 3.7v2.3a1.7 1.7 0 0 1-1.7 1.7H5.7A1.7 1.7 0 0 1 4 18.2V9.9a1.7 1.7 0 0 1 1.7-1.7z'/>",
    "store": "<path d='M6.2 8h11.6l1 10.7a1.7 1.7 0 0 1-1.7 1.8H6.9a1.7 1.7 0 0 1-1.7-1.8z'/><path d='M8.7 10.8V7.2a3.3 3.3 0 0 1 6.6 0v3.6'/>",
    "worlds": _C + "<path d='M3.6 12h16.8M12 3.5c2.5 2.5 3.8 5.3 3.8 8.5s-1.3 6-3.8 8.5c-2.5-2.5-3.8-5.3-3.8-8.5s1.3-6 3.8-8.5z'/>",
    "screenshots": "<rect x='3.6' y='5' width='16.8' height='14' rx='2.6'/><circle cx='8.7' cy='9.9' r='1.6'/><path d='M4.2 16.9l4.5-4 3.1 2.7 3.9-4 4.4 4.3'/>",
    "download": "<path d='M12 4v10.6M7.8 10.6 12 14.8l4.2-4.2M5 19.6h14'/>",
    "cloud": "<path d='M7.2 18.6a4.2 4.2 0 0 1-.5-8.4 5.6 5.6 0 0 1 10.8 1.2 3.65 3.65 0 0 1-.4 7.2z'/><path d='M12 16.3v-4.5M10 13.6l2-2 2 2'/>",
    "packs": "<path d='M12 3.8 20.4 8.2 12 12.6 3.6 8.2z'/><path d='M4 12.2l8 4.2 8-4.2M4 16.1l8 4.2 8-4.2'/>",
    "user": "<circle cx='12' cy='8.2' r='3.9'/><path d='M4.8 20c.7-3.9 3.6-5.9 7.2-5.9s6.5 2 7.2 5.9'/>",
    "settings": _gear(),
    # actions
    "play": f"<path {_F} d='M8 5.3v13.4a1 1 0 0 0 1.5.86l10.6-6.7a1 1 0 0 0 0-1.72L9.5 4.44A1 1 0 0 0 8 5.3z'/>",
    "stop": f"<rect {_F} x='6.5' y='6.5' width='11' height='11' rx='2.2'/>",
    "pause": f"<rect {_F} x='7' y='5.8' width='3.6' height='12.4' rx='1.3'/><rect {_F} x='13.4' y='5.8' width='3.6' height='12.4' rx='1.3'/>",
    "folder": "<path d='M3.8 7.2a1.7 1.7 0 0 1 1.7-1.7h3.9l2 2.4h7.1a1.7 1.7 0 0 1 1.7 1.7v7.7a1.7 1.7 0 0 1-1.7 1.7h-13a1.7 1.7 0 0 1-1.7-1.7z'/>",
    "search": "<circle cx='10.8' cy='10.8' r='6.2'/><path d='M15.5 15.5 20 20'/>",
    "trash": "<path d='M4.6 7h14.8M9.4 7V5.2A1.2 1.2 0 0 1 10.6 4h2.8a1.2 1.2 0 0 1 1.2 1.2V7M6.3 7l.8 11.6a1.6 1.6 0 0 0 1.6 1.5h6.6a1.6 1.6 0 0 0 1.6-1.5L17.7 7M10 11v5.2M14 11v5.2'/>",
    "check": "<path d='M5 12.6 10 17.3 19.2 7.2'/>",
    "plus": "<path d='M12 5v14M5 12h14'/>",
    "minus": "<path d='M5.5 12h13'/>",
    "close": "<path d='M6.4 6.4l11.2 11.2M17.6 6.4 6.4 17.6'/>",
    "maximize": "<rect x='6' y='6' width='12' height='12' rx='2'/>",
    "restore": "<rect x='5' y='8.6' width='10.4' height='10.4' rx='1.9'/><path d='M8.8 8.4V6.9A1.9 1.9 0 0 1 10.7 5h6.4A1.9 1.9 0 0 1 19 6.9v6.4a1.9 1.9 0 0 1-1.9 1.9h-1.5'/>",
    "refresh": "<path d='M19.2 8.6a7.8 7.8 0 1 0 .7 4.2M19.5 4.2v4.6h-4.6'/>",
    "more": f"<circle {_F} cx='5.6' cy='12' r='1.55'/><circle {_F} cx='12' cy='12' r='1.55'/><circle {_F} cx='18.4' cy='12' r='1.55'/>",
    "chevron-down": "<path d='M6.5 9.5 12 15l5.5-5.5'/>",
    "chevron-left": "<path d='M14.5 6.5 9 12l5.5 5.5'/>",
    "chevron-right": "<path d='M9.5 6.5 15 12l-5.5 5.5'/>",
    "external": "<path d='M13.6 4.5h5.9v5.9M19.2 4.8 11.2 12.8M17.6 13.8v4a1.7 1.7 0 0 1-1.7 1.7H6.2a1.7 1.7 0 0 1-1.7-1.7V8.1a1.7 1.7 0 0 1 1.7-1.7h4'/>",
    "copy": "<rect x='8.6' y='8.6' width='11' height='11' rx='2'/><path d='M15.4 8.4V6.2a1.7 1.7 0 0 0-1.7-1.7H6.2a1.7 1.7 0 0 0-1.7 1.7v7.5a1.7 1.7 0 0 0 1.7 1.7h2.2'/>",
    "upload": "<path d='M12 15V4.4M7.8 8.6 12 4.4l4.2 4.2M5 19.6h14'/>",
    "backup": "<rect x='3.8' y='4.8' width='16.4' height='4.4' rx='1.3'/><path d='M5.2 9.4v8.2a1.7 1.7 0 0 0 1.7 1.7h10.2a1.7 1.7 0 0 0 1.7-1.7V9.4M10 13h4'/>",
    "edit": "<path d='M4.8 19.2l.9-3.9L15.9 5.1a1.9 1.9 0 0 1 2.7 0l.3.3a1.9 1.9 0 0 1 0 2.7L8.7 18.3zM14.2 6.8l3 3'/>",
    "history": "<path d='M4.8 9.2a7.8 7.8 0 1 1-.5 4M4.3 4.6v4.7H9M12 8v4.3l2.9 1.7'/>",
    "swap": "<path d='M7 4.5 3.8 7.7 7 10.9M4 7.7h12.6M17 13.1l3.2 3.2-3.2 3.2M20 16.3H7.4'/>",
    "logs": "<rect x='3.6' y='5' width='16.8' height='14' rx='2.6'/><path d='M7.3 9.7l2.7 2.4-2.7 2.4M12.4 14.7h4.4'/>",
    "link": "<path d='M10 14a3.7 3.7 0 0 0 5.3.2l3-3a3.75 3.75 0 0 0-5.3-5.3l-1.2 1.2M14 10a3.7 3.7 0 0 0-5.3-.2l-3 3a3.75 3.75 0 0 0 5.3 5.3l1.2-1.2'/>",
    "login": "<path d='M13.6 4.5h4.2a1.7 1.7 0 0 1 1.7 1.7v11.6a1.7 1.7 0 0 1-1.7 1.7h-4.2M4.5 12h10M10.8 8.2l3.8 3.8-3.8 3.8'/>",
    "logout": "<path d='M10.4 4.5H6.2a1.7 1.7 0 0 0-1.7 1.7v11.6a1.7 1.7 0 0 0 1.7 1.7h4.2M9.6 12h9.8M15.7 8.2l3.8 3.8-3.8 3.8'/>",
    # status and topics
    "info": _C + f"<path d='M12 11v5.2'/><circle {_F} cx='12' cy='7.9' r='1.1'/>",
    "warning": f"<path d='M10.7 4.7 3.5 17.4a1.5 1.5 0 0 0 1.3 2.2h14.4a1.5 1.5 0 0 0 1.3-2.2L13.3 4.7a1.5 1.5 0 0 0-2.6 0zM12 9.4v4.4'/><circle {_F} cx='12' cy='16.7' r='1.05'/>",
    "error": _C + "<path d='M9.1 9.1l5.8 5.8M14.9 9.1l-5.8 5.8'/>",
    "success": _C + "<path d='M8.2 12.4l2.7 2.6 5-5.6'/>",
    "question": _C + f"<path d='M9.6 9.6a2.5 2.5 0 0 1 4.9.6c0 1.6-2.4 2-2.4 3.6'/><circle {_F} cx='12.1' cy='16.6' r='1.05'/>",
    "clock": _C + "<path d='M12 7.4V12l3.2 2'/>",
    "memory": "<rect x='6.5' y='6.5' width='11' height='11' rx='2'/><path d='M9.6 3.8v2.6M14.4 3.8v2.6M9.6 17.6v2.6M14.4 17.6v2.6M3.8 9.6h2.6M3.8 14.4h2.6M17.6 9.6h2.6M17.6 14.4h2.6'/>",
    "java": "<path d='M5 9.6h11.5v4.9A4.5 4.5 0 0 1 12 19H9.5A4.5 4.5 0 0 1 5 14.5zM16.5 11h1.3a2.3 2.3 0 0 1 0 4.6h-1.5M8.6 3.8c-.8 1 .8 1.8 0 3M12.8 3.8c-.8 1 .8 1.8 0 3'/>",
    "palette": f"<path d='M12 3.8a8.2 8.2 0 1 0 0 16.4c1.2 0 1.8-.8 1.6-1.8-.3-1.3.5-2.3 1.8-2.3h1.9a3 3 0 0 0 3-3C20.2 7.6 16.5 3.8 12 3.8z'/><circle {_F} cx='8' cy='11.6' r='1.15'/><circle {_F} cx='11' cy='7.9' r='1.15'/><circle {_F} cx='15.4' cy='8.9' r='1.15'/>",
    "network": "<path d='M4 8.4a12.4 12.4 0 0 1 16 0M6.8 12a8.2 8.2 0 0 1 10.4 0M9.5 15.4a4 4 0 0 1 5 0'/>" + f"<circle {_F} cx='12' cy='18.6' r='1.15'/>",
}
NAMES = tuple(_SVG)
_ALIASES = {"accounts": "user", "resource-packs": "packs", "downloads": "download"}

_cache: OrderedDict[tuple, QPixmap] = OrderedDict()
_CACHE_ITEMS = 600


def _cached(key: tuple, make) -> QPixmap:
    pm = _cache.get(key)
    if pm is None:
        pm = _cache[key] = make()
        while len(_cache) > _CACHE_ITEMS:
            _cache.popitem(last=False)
    else:
        _cache.move_to_end(key)
    return pm


def _blank(w: float, h: float, dpr: float) -> QPixmap:
    pm = QPixmap(max(1, math.ceil(w * dpr)), max(1, math.ceil(h * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    return pm


def icon_pixmap(name: str, size: float, color: QColor, dpr: float = 1.0, stroke: float = 1.75) -> QPixmap:
    name = _ALIASES.get(name, name)
    body = _SVG[name]

    def make():
        c = color.name(QColor.NameFormat.HexRgb)
        svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><g fill='none' stroke='{c}' stroke-width='{stroke}' "
               f"stroke-linecap='round' stroke-linejoin='round' opacity='{color.alphaF():.3f}'>{body.replace('currentColor', c)}</g></svg>")
        pm = _blank(size, size, dpr)
        p = QPainter(pm)
        QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, size, size))
        p.end()
        return pm
    return _cached(("icon", name, round(size * 4), color.rgba(), round(dpr * 100), stroke), make)


def draw_icon(p: QPainter, name: str, rect: QRectF, color: QColor, stroke: float = 1.75) -> None:
    s = min(rect.width(), rect.height())
    pm = icon_pixmap(name, s, color, p.device().devicePixelRatioF(), stroke)
    p.drawPixmap(QPointF(rect.center().x() - s / 2, rect.center().y() - s / 2), pm)


def icon(name: str, role: str = "text2", size: int = 18) -> QIcon:
    out = QIcon()
    for dpr in (1.0, 1.25, 1.5, 2.0):
        out.addPixmap(icon_pixmap(name, size, theme.color(role), dpr))
    return out


# ---------------------------------------------------------------- blocks (instance / loader icons)
_N = 8                                                    # texels per block edge


def _speckle(rnd, colours):
    return [[QColor(rnd.choice(colours)) for _ in range(_N)] for _ in range(_N)]


def _grass(rnd):
    dirt = _speckle(rnd, ("#8a5f3c", "#79512f", "#966a45", "#6b4628"))
    for x in range(_N):
        for y in range(rnd.choice((1, 2, 2, 3))):
            dirt[y][x] = QColor(rnd.choice(("#5fae3f", "#4f9a35", "#6fc04a")))
    return _speckle(rnd, ("#6cc04a", "#5cae3e", "#7dcf58", "#55a338")), dirt


def _woven(rnd):
    def face(a, b, c):
        return [[QColor(a if (x // 2 + y // 2) % 2 == 0 else b) if (x + y) % 3 else QColor(c) for x in range(_N)] for y in range(_N)]
    return face("#efe3c4", "#d9c7a0", "#c9b48a"), face("#dccba6", "#c4b088", "#b09a72")


def _forge(rnd):
    side = _speckle(rnd, ("#3a3f4d", "#434959", "#333744", "#4b5163"))
    for x in range(_N):
        side[3 + (x % 3 == 0)][x] = QColor(rnd.choice(("#ff9a3d", "#ffb861", "#f27a2a")))
    top = _speckle(rnd, ("#4d5365", "#596074", "#454b5b"))
    for i in range(2, 6):
        for j in range(2, 6):
            top[i][j] = QColor(rnd.choice(("#ffb861", "#ff9a3d"))) if 3 <= i <= 4 and 3 <= j <= 4 else QColor("#2b2f3a")
    return top, side


def _furnace(rnd):
    side = _speckle(rnd, ("#d9783a", "#c5672d", "#e58a4c", "#b85b25"))
    for y in range(3, 7):
        for x in range(2, 6):
            side[y][x] = QColor("#24160f") if y < 5 else QColor(rnd.choice(("#ffd66b", "#ffb03a", "#fff0a8")))
    return _speckle(rnd, ("#eb9a5e", "#dd8748", "#f2a970")), side


def _quilt(rnd):
    cols = ("#9d5fe0", "#4aa3ff", "#e85fa8", "#38c8a8", "#7a6cf0", "#f0b35a")

    def face(off, dark):
        out = [[None] * _N for _ in range(_N)]
        for y in range(_N):
            for x in range(_N):
                c = QColor(cols[(x // 2 + (y // 2) * 3 + off) % len(cols)])
                out[y][x] = c.darker(dark) if (x % 2 == 0 and y % 2 == 0) else c.darker(dark - 8)
        return out
    return face(0, 104), face(2, 112)


def _stone(rnd):
    s = ("#8b8f9c", "#7c808d", "#999dab", "#6f7380")
    return _speckle(rnd, s), _speckle(rnd, s)


_BLOCKS = {"Vanilla": _grass, "Fabric": _woven, "Forge": _forge, "NeoForge": _furnace, "Quilt": _quilt, "World": _grass, "Stone": _stone}


def _block_image(kind: str, px: int) -> QImage:
    rnd = random.Random(sum(map(ord, kind)) * 7)
    top, side = _BLOCKS.get(kind, _stone)(rnd)
    big = px * 3                                          # crisp texels, then smooth down-scaling: no seams between polygons
    img = QImage(big, big, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setPen(Qt.PenStyle.NoPen)
    s = big / 2 * .94
    cx, cy = big / 2, big / 2 - s * .02
    ex, ey, ez = QPointF(s * .866, s * .5), QPointF(-s * .866, s * .5), QPointF(0, s)      # right, left, down
    o = QPointF(cx, cy - s)                               # back corner of the top face

    def face(origin, u, v, tex, shade):
        for y in range(_N):
            for x in range(_N):
                a, b = x / _N, y / _N
                q = [origin + u * i + v * j for i, j in ((a, b), (a + 1.06 / _N, b), (a + 1.06 / _N, b + 1.06 / _N), (a, b + 1.06 / _N))]
                c = tex[y][x]
                p.setBrush(QColor.fromHsvF(max(0.0, c.hsvHueF()), c.hsvSaturationF(), min(1.0, c.valueF() * shade)))
                p.drawPolygon(QPolygonF(q))
    face(o, ex, ey, top, 1.10)
    face(o + ey, ex, ez, side, .86)
    face(o + ey + ex, QPointF(s * .866, -s * .5), ez, [list(reversed(r)) for r in side], .62)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)     # light catches the front edges
    p.setPen(QPen(QColor(255, 255, 255, 70), big / 90, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPolyline(QPolygonF([o + ey, o + ey + ex, o + ex]))
    p.drawLine(o + ey + ex, o + ey + ex + ez)
    p.end()
    return img.scaled(px, px, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def block_pixmap(kind: str, size: float, dpr: float = 1.0) -> QPixmap:
    def make():
        pm = QPixmap.fromImage(_block_image(kind, max(8, round(size * dpr))))
        pm.setDevicePixelRatio(dpr)
        return pm
    return _cached(("block", kind, round(size * 4), round(dpr * 100)), make)


# ---------------------------------------------------------------- logo
def draw_logo(p: QPainter, r: QRectF) -> None:
    """A black hole: photon ring around a dark disk, crossed by a tilted accretion disk."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    a, b = theme.color("accent"), theme.color("accent2")
    s = min(r.width(), r.height())
    p.translate(r.center())
    halo = QRadialGradient(QPointF(0, 0), s * .5)
    halo.setColorAt(0, theme.color("accent", .0)); halo.setColorAt(.52, theme.color("accent", .55)); halo.setColorAt(1, theme.color("accent", 0))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(halo)); p.drawEllipse(QPointF(0, 0), s * .5, s * .5)
    p.rotate(-24)

    def ring(w):
        g = QConicalGradient(QPointF(0, 0), 20)
        for t, c in ((0, mix(b, white(1), .75)), (.25, b), (.5, theme.color("deep")), (.75, a), (1, mix(b, white(1), .75))):
            g.setColorAt(t, c)
        return QPen(QBrush(g), w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    disk = QRectF(-s * .47, -s * .125, s * .94, s * .25)
    p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(ring(s * .07)); p.drawEllipse(disk)                       # far half (the hole covers part of it)
    p.setPen(ring(s * .075)); p.setBrush(QColor(theme.palette.bg0)); p.drawEllipse(QPointF(0, 0), s * .235, s * .235)
    near = QPainterPath(); near.arcMoveTo(disk, 180); near.arcTo(disk, 180, 180)
    p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(ring(s * .07)); p.drawPath(near)
    p.restore()


def logo_pixmap(size: int, dpr: float = 1.0) -> QPixmap:
    def make():
        pm = _blank(size, size, dpr)
        p = QPainter(pm); draw_logo(p, QRectF(0, 0, size, size)); p.end()
        return pm
    return _cached(("logo", size, round(dpr * 100), theme.revision), make)


def app_icon() -> QIcon:
    """Window and task-bar icon: the logo on a dark rounded tile."""
    out = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        pm = _blank(s, s, 1.0)
        p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QRadialGradient(QPointF(s * .5, s * .4), s * .75)
        g.setColorAt(0, QColor("#1b1533")); g.setColorAt(1, QColor(theme.palette.bg0))
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(g)); p.drawRoundedRect(QRectF(0, 0, s, s), s * .22, s * .22)
        draw_logo(p, QRectF(s * .06, s * .06, s * .88, s * .88)); p.end()
        out.addPixmap(pm)
    return out


def clear_cache() -> None:
    _cache.clear()


__all__ = ["NAMES", "app_icon", "block_pixmap", "clear_cache", "draw_icon", "draw_logo", "icon", "icon_pixmap", "logo_pixmap"]
