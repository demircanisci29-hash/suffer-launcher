"""Builds the letters, icons and the word mark of the in-game menu (ingame_menu/.../ui.png and ui.json).

Every shape is stored as a signed distance field: a small grey image that stays sharp at every GUI scale and lets the graphics card draw
outlines and glow around it. The letters come from Roboto (Apache License 2.0, ingame_menu/art), the icons from the launcher's own set, the
word mark is drawn below.

    python tools/make_menu_atlas.py [--sheet preview.png]"""
from __future__ import annotations
import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QImage, QPainter, QPainterPath, QPainterPathStroker

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from suffer.ui.liquid import icons  # noqa: E402

icons._SVG["people"] = "<circle cx='9' cy='8.2' r='3.3'/><path d='M2.8 19.2c.5-3.6 3-5.6 6.2-5.6s5.7 2 6.2 5.6M15.4 5.2a3.3 3.3 0 0 1 0 6.1M17.6 14c2 .8 3.2 2.6 3.6 5.2'/>"
icons._SVG["access"] = "<circle cx='12' cy='12' r='9'/><circle cx='12' cy='7.5' r='.9'/><path d='M7.6 10.6l4.4 1 4.4-1M12 11.6v2.8l-2.1 3.8M12 14.4l2.1 3.8'/>"
draw_icon = icons.draw_icon

ART, OUT = ROOT / "ingame_menu" / "art", ROOT / "ingame_menu" / "src" / "common" / "resources" / "assets" / "suffer_menu"
WIDTH, SS = 1024, 8                                              # atlas width; shapes are measured at 8 times their size
EM, SPREAD = 44, 7                                               # letters: size and reach of the distance field in atlas pixels
ICON, ICON_SPREAD = 56, 7
MARK, MARK_SPREAD = 96, 26                                       # word mark: a wide field, because it glows
CHARS = [chr(c) for r in ((0x21, 0x7F), (0xA1, 0x180)) for c in range(*r) if c != 0xAD] + list("–—‘’“”„…•·™€")
ICONS = {"single": "play", "multi": "people", "lang": "worlds", "access": "access", "realms": "cloud", "mods": "mods", "options": "settings", "quit": "logout", "user": "user", "replay": "history",
         "more": "more", "next": "chevron-right", "packs": "packs", "link": "external", "swap": "swap", "pause": "pause", "shots": "screenshots"}


def field(paint, w: int, h: int, spread: float) -> np.ndarray:
    """Distance field of what `paint(painter)` draws in a w x h cell. 0.5 is the outline, 1 is `spread` pixels inside."""
    img = QImage(w * SS, h * SS, QImage.Format.Format_ARGB32_Premultiplied); img.fill(0); p = QPainter(img); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.scale(SS, SS); paint(p); p.end()
    a = np.frombuffer(bytes(img.constBits()), np.uint8).reshape(h * SS, w * SS, 4)[:, :, 3]; on = (a > 127).astype(np.uint8)
    d = cv2.distanceTransform(on, cv2.DIST_L2, cv2.DIST_MASK_PRECISE) - cv2.distanceTransform(1 - on, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    d = d.reshape(h, SS, w, SS).mean(axis=(1, 3)) / SS
    return np.clip(np.round((.5 + d / (2 * spread)) * 255), 0, 255).astype(np.uint8)


def fill(path: QPainterPath, dx: float, dy: float):
    return lambda p: (p.translate(dx, dy), p.fillPath(path, QColor("white")))


def word_mark() -> dict[str, QPainterPath]:
    """S U F E R as one continuous line of light: round shoulders, open ends."""
    def stroke(*parts):
        pen = QPainterPathStroker(); pen.setWidth(12.5); pen.setCapStyle(Qt.PenCapStyle.FlatCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        full = QPainterPath()
        for part in parts:
            full.addPath(part)
        return pen.createStroke(full).simplified()

    def line(x, y, *steps):
        """("L", x, y) line; ("A", cx, cy, r, start, sweep) arc in degrees, counter-clockwise"""
        p = QPainterPath(); p.moveTo(x, y)
        for s in steps:
            p.lineTo(*s[1:]) if s[0] == "L" else p.arcTo(QRectF(s[1] - s[3], s[2] - s[3], 2 * s[3], 2 * s[3]), s[4], s[5])
        return p
    t, m, b, r, k = 7, 50, 93, 30, 21.5                          # top, middle, bottom, shoulder radius, bowl radius
    return {"S": stroke(line(72, t, ("L", 27.5, t), ("A", 27.5, t + k, k, 90, 180), ("L", 50.5, m), ("A", 50.5, m + k, k, 90, -180), ("L", 6, b))),
            "U": stroke(line(7, 0, ("L", 7, b - r), ("A", 7 + r, b - r, r, 180, 90), ("L", 71 - r, b), ("A", 71 - r, b - r, r, 270, 90), ("L", 71, 0))),
            "F": stroke(line(7, 100, ("L", 7, t + r), ("A", 7 + r, t + r, r, 180, -90), ("L", 70, t)), line(26, m + 2, ("L", 62, m + 2))),
            "E": stroke(line(70, t, ("L", 7 + r, t), ("A", 7 + r, t + r, r, 90, 90), ("L", 7, b - r), ("A", 7 + r, b - r, r, 180, 90), ("L", 70, b)), line(26, m, ("L", 62, m))),
            "R": stroke(line(7, 100, ("L", 7, t + r), ("A", 7 + r, t + r, r, 180, -90), ("L", 50, t), ("A", 50, t + 22.5, 22.5, 90, -180), ("L", 26, t + 45)), line(46, t + 45, ("L", 71, 100)))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0]); ap.add_argument("--sheet", type=Path); a = ap.parse_args()
    app = QGuiApplication(sys.argv[:1])  # noqa: F841
    fid = QFontDatabase.addApplicationFont(str(ART / "Roboto-Regular.ttf")); font = QFont(QFontDatabase.applicationFontFamilies(fid)[0]); font.setPixelSize(EM * SS); font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    fm = QFontMetricsF(font); cells, data = [], {"em": EM, "spread": SPREAD, "ascent": round(fm.ascent() / SS, 2), "capHeight": round(fm.capHeight() / SS, 2), "space": round(fm.horizontalAdvance(" ") / SS, 2), "glyphs": {}, "icons": {}, "mark": {}}
    small = QFont(font); small.setPixelSize(EM * SS)
    for ch in CHARS:
        if not fm.inFont(ch):
            continue
        path = QPainterPath(); path.addText(0, 0, small, ch); path = QPainterPath(path); box = path.boundingRect()
        x0, y0 = math.floor(box.left() / SS) - SPREAD, math.floor(box.top() / SS) - SPREAD; w, h = math.ceil(box.right() / SS) + SPREAD - x0, math.ceil(box.bottom() / SS) + SPREAD - y0
        paint = lambda p, path=path, x0=x0, y0=y0: (p.translate(-x0, -y0), p.scale(1 / SS, 1 / SS), p.fillPath(path, QColor("white")))  # noqa: E731
        cells.append(("glyphs", ch, field(paint, w, h, SPREAD), [x0, y0, round(fm.horizontalAdvance(ch) / SS, 2)]))
    size = ICON + 2 * ICON_SPREAD
    for name, src in ICONS.items():
        cells.append(("icons", name, field(lambda p, src=src: draw_icon(p, src, QRectF(ICON_SPREAD, ICON_SPREAD, ICON, ICON), QColor("white")), size, size, ICON_SPREAD), []))
    for ch, path in word_mark().items():
        box = path.boundingRect(); s = MARK / 100; w, h = math.ceil(box.width() * s) + 2 * MARK_SPREAD, MARK + 2 * MARK_SPREAD
        paint = lambda p, path=path, box=box, s=s: (p.translate(MARK_SPREAD, MARK_SPREAD), p.scale(s, s), p.translate(-box.left(), 0), p.fillPath(path, QColor("white")))  # noqa: E731
        cells.append(("mark", ch, field(paint, w, h, MARK_SPREAD), [round(box.width() * s, 2)]))
    cells.sort(key=lambda c: -c[2].shape[0]); x = y = row = 0; place = []
    for c in cells:
        h, w = c[2].shape
        if x + w > WIDTH:
            x, y, row = 0, y + row + 1, 0
        place.append((c, x, y)); x += w + 1; row = max(row, h)
    atlas = np.zeros(((y + row + 3) // 4 * 4, WIDTH), np.uint8)
    for (kind, name, f, extra), x, y in place:
        h, w = f.shape; atlas[y:y + h, x:x + w] = f; data[kind][name] = [x, y, w, h, *extra]
    data["size"] = [WIDTH, atlas.shape[0]]; data["iconSpread"], data["markSpread"], data["markHeight"] = ICON_SPREAD, MARK_SPREAD, MARK
    OUT.mkdir(parents=True, exist_ok=True); Image.fromarray(atlas).save(OUT / "ui.png", optimize=True); (OUT / "ui.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(data['glyphs'])} letters, {len(data['icons'])} icons, {len(data['mark'])} marks, {WIDTH}x{atlas.shape[0]}, {(OUT / 'ui.png').stat().st_size / 1024:.0f} KB")
    if a.sheet:
        up = cv2.resize(atlas, None, fx=2, fy=2, interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255; Image.fromarray((np.clip((up - .5) * 12 + .5, 0, 1) * 255).astype(np.uint8)).save(a.sheet)
        s = 2.2; line = Image.new("L", (1500, 330), 0); px = 20
        for ch in "SUFFER":
            x, y, w, h, adv = data["mark"][ch]; g = cv2.resize(atlas[y:y + h, x:x + w], None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC).astype(np.float32) / 255
            v = np.clip((g - .5) * 40 + .5, 0, 1) + .35 * np.clip(g * 2, 0, 1) ** 3; cell = Image.fromarray((np.clip(v, 0, 1) * 255).astype(np.uint8)); old = line.crop((px, 0, px + cell.width, cell.height)); line.paste(Image.fromarray(np.maximum(np.asarray(old), np.asarray(cell))), (px, 0)); px += int((adv + 22) * s)
        line.save(a.sheet.with_name("mark.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
