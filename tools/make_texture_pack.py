"""Draws the resource pack "Suffer Black Hole": a black hole behind the inventory and every other window of the game, glass slots, hotbar and buttons.

    python tools/make_texture_pack.py                    makes assets/packs/black-hole.zip
    python tools/make_texture_pack.py --try folder       also puts the finished packs of all themes there, as the launcher installs them

Every pixel is drawn here. The black hole is an image of this project's own video (assets/ingame/blackhole.sfv); of Minecraft only the layout is used,
that is where the slots, arrows and fields of a window are. Needs Pillow and NumPy. Pictures have four pixels for every pixel of the game's
windows, which is sharp up to GUI scale 4.

Large pictures are saved as steps of brightness; suffer/core/gamepack.py gives them the colours of the theme."""
from __future__ import annotations
import io
import json
import struct
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from suffer.core.gamepack import AT, EDGE, GAS, SOURCE, build as finished, palette  # noqa: E402

FILM = ROOT / "assets" / "ingame" / "blackhole.sfv"
S = 4                                                                                       # pixels per GUI pixel
THEMES = {"liquid_blackhole": (0xA78BFA, 0x65BFFF, 0x6D45C5), "blueshift": (0x7DB4FF, 0x5FE0FF, 0x2C5CC0), "redshift": (0xFF9F7C, 0xFFC96B, 0xA8432F)}       # accent, second accent, deep
FORMATS = (75, 97)                                                                          # 1.21.11 and 26.3
TEXT = (.90, .88, .98)


def rgb(c: int) -> np.ndarray:
    return np.array([c >> 16 & 255, c >> 8 & 255, c & 255], float) / 255


class Hole:
    """The black hole of the video, to be put behind something at any place and size."""

    def __init__(self, film: Path = FILM, number: int = 96):
        b = film.read_bytes()
        n = struct.unpack("<I", b[4:8])[0]
        head = json.loads(b[8:8 + n])
        at = 8 + n + sum(head["sizes"][:number])
        self.grey = Image.open(io.BytesIO(b[at:at + head["sizes"][number]])).convert("L")
        self.w, self.h = self.grey.size
        self.x, self.y, self.r = head["hole"][number]
        self.x, self.y, self.r, self.room = self.x * self.w, self.y * self.h, self.r * self.h, 1600
        edge = np.ones((self.h, self.w))                                                    # the picture ends softly where the video ends
        for axis, size in ((0, self.h), (1, self.w)):
            d = np.clip(np.minimum(np.arange(size) + .5, size - np.arange(size) - .5) / (size * .16), 0, 1)
            edge *= d.reshape(-1, 1) if axis == 0 else d
        self.wide = Image.new("L", (self.w + 2 * self.room, self.h + 2 * self.room), 0)
        self.wide.paste(Image.fromarray((np.asarray(self.grey) * (edge * edge * (3 - 2 * edge))).astype("uint8")), (self.room, self.room))

    def behind(self, w: int, h: int, cx: float, cy: float, r: float, seed: int) -> np.ndarray:
        """Brightness of a picture of w x h GUI pixels with the hole at (cx, cy) and a shadow of radius r. Without a radius there are only stars."""
        v = np.zeros((h * S, w * S))
        if r:
            k = self.r / (r * S)                                                            # pixels of the video for one of the picture
            box = (self.x - cx * S * k, self.y - cy * S * k, self.x + (w - cx) * S * k, self.y + (h - cy) * S * k)
            v = np.asarray(self.wide.resize((w * S, h * S), Image.BICUBIC, box=tuple(x + self.room for x in box)), float) / 255
        rnd = np.random.default_rng(seed)
        for _ in range(w * h // 330):                                                       # a few stars in the dark
            x, y, p = rnd.integers(2, w * S - 2), rnd.integers(2, h * S - 2), rnd.random() ** 2
            if v[y, x] < .10:
                v[y, x] = max(v[y, x], .22 + .6 * p)
                if p > .5:
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        v[y + dy, x + dx] = max(v[y + dy, x + dx], .25 * p)
        return v


HOLE = Hole()


class Art:
    """A picture with w x h GUI pixels. Colours are 0 to 1, positions are GUI pixels."""

    def __init__(self, w: float, h: float, theme: str):
        self.w, self.h = w, h
        self.px = np.zeros((round(h * S), round(w * S), 4))
        self.accent, self.accent2, self.deep, self.gas = rgb(THEMES[theme][0]), rgb(THEMES[theme][1]), rgb(THEMES[theme][2]), [rgb(c) for c in GAS[theme]]
        yy, xx = np.mgrid[0:self.px.shape[0], 0:self.px.shape[1]]
        self.X, self.Y, self.at = (xx + .5) / S, (yy + .5) / S, (0, 0)

    def part(self, x, y, w, h) -> "Art":
        """A piece of this picture with a little room around it. What is drawn there is drawn here; it only takes less time."""
        x0, y0, x1, y1 = max(0, int(x - 2) * S), max(0, int(y - 2) * S), int(np.ceil(x + w + 2)) * S, int(np.ceil(y + h + 2)) * S
        p = type(self).__new__(type(self))
        p.__dict__.update(self.__dict__)
        cut = np.s_[y0:y1, x0:x1]
        p.px, p.X, p.Y, p.at = self.px[cut], self.X[cut], self.Y[cut], (x0 / S, y0 / S)
        return p

    # ---- mixing
    def over(self, color, a) -> "Art":
        """Put a colour with opacity `a` (a number or an array) on top."""
        a = np.broadcast_to(np.asarray(a, float), self.X.shape)[..., None]
        color = np.broadcast_to(np.asarray(color, float), (*self.X.shape, 3))
        below = self.px[..., 3:4]
        out = a + below * (1 - a)
        self.px[..., :3] = np.where(out > 0, (color * a + self.px[..., :3] * below * (1 - a)) / np.maximum(out, 1e-6), self.px[..., :3])
        self.px[..., 3:4] = out
        return self

    def light(self, color, a, mask=1.0) -> "Art":
        """Add light where there is something."""
        a = np.broadcast_to(np.asarray(a, float) * mask, self.X.shape)[..., None]
        self.px[..., :3] = 1 - (1 - self.px[..., :3]) * (1 - np.asarray(color, float) * a)
        return self

    # ---- shapes: signed distances, negative inside
    def box(self, x, y, w, h, r=2.0) -> np.ndarray:
        r = min(r, w / 2, h / 2)
        qx, qy = np.abs(self.X - x - w / 2) - w / 2 + r, np.abs(self.Y - y - h / 2) - h / 2 + r
        return np.minimum(np.maximum(qx, qy), 0) + np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) - r

    def shape(self, points) -> np.ndarray:
        """Coverage of a polygon."""
        k, (ox, oy) = 4, self.at
        im = Image.new("L", (self.px.shape[1] * k, self.px.shape[0] * k))
        ImageDraw.Draw(im).polygon([((x - ox) * S * k, (y - oy) * S * k) for x, y in points], fill=255)
        return np.asarray(im.resize((self.px.shape[1], self.px.shape[0]), Image.BOX), float) / 255

    def lines(self, points, width) -> np.ndarray:
        """Coverage of a line with round corners."""
        d = np.full(self.X.shape, 1e9)
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            dx, dy = bx - ax, by - ay
            t = np.clip(((self.X - ax) * dx + (self.Y - ay) * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
            d = np.minimum(d, np.hypot(self.X - ax - dx * t, self.Y - ay - dy * t))
        return fill(d - width / 2)

    # ---- pieces of the windows
    def space(self, d: np.ndarray, cx: float, cy: float, r: float, bright=.80, seed=1) -> "Art":
        """The black hole inside the shape d."""
        v = HOLE.behind(round(self.w), round(self.h), cx, cy, r, seed) * bright
        color = np.stack([np.interp(v, AT, [c[k] for c in self.gas]) for k in range(3)], -1)
        self.over(color * .98 + self.deep * .035 + .004, fill(d))
        return self

    def glass(self, d: np.ndarray, y=0.0, h: float | None = None, edge=1.0) -> "Art":
        """Light on the edge of a pane, brighter above."""
        h = self.h if h is None else h
        t = np.clip((self.Y - y) / h, 0, 1)
        rim = ring(d, 1.0)
        self.light(np.array([1, 1, 1]) * .55 + self.accent * .45, (.62 - .40 * t) * edge, rim)
        self.light(self.accent, .20 * edge * np.exp(-np.maximum(-d - 1, 0) / 2.2), fill(d))
        self.light(1, .050 * edge * np.exp(-np.maximum(self.Y - y, 0) / 9), fill(d))
        return self

    def slot(self, x, y, w=18, h=18, glow=0.0, r=2.6) -> "Art":
        p = self.part(x, y, w, h)
        d = p.box(x + .5, y + .5, w - 1, h - 1, r)
        t = np.clip((p.Y - y) / h, 0, 1)
        p.over(0, fill(d) * (.50 - .10 * t))
        p.over(0, .30 * fill(d) * np.exp(-np.maximum(p.Y - y - .5, 0) / 1.6))                     # shadow of the upper edge
        p.light(np.array([1, 1, 1]) * .6 + p.accent * .4, .11 + .17 * t + .45 * glow, ring(d, .8))
        if glow:
            p.light(p.accent, glow * .32 * np.exp(-np.maximum(-d, 0) / 2.5), fill(d))
        return self

    def slots(self, x, y, cols, rows) -> "Art":
        for j in range(rows):
            for i in range(cols):
                self.slot(x + 18 * i, y + 18 * j)
        return self

    def field(self, x, y, w, h, dark=.55, r=2.6) -> "Art":
        """A dark pane for something the game draws there (the player, a list, a book)."""
        p = self.part(x, y, w, h)
        d = p.box(x + .5, y + .5, w - 1, h - 1, r)
        p.over(0, fill(d) * dark)
        p.light(np.array([1, 1, 1]) * .5 + p.accent * .5, .17, ring(d, .8))
        return self

    def arrow(self, x, y, w=22, h=15, a=.26, color=None) -> "Art":
        p = self.part(x, y, w, h)
        p.over(np.ones(3) if color is None else color, a * p.shape(arrow(x, y, w, h)))
        return self

    def image(self) -> Image.Image:
        return Image.fromarray((np.clip(self.px, 0, 1) * 255 + .5).astype("uint8"), "RGBA")


class Gas(Art):
    """A large picture in steps of brightness; its colours come later. Colours that are put on it count as light or dark."""

    def __init__(self, w: float, h: float):
        super().__init__(w, h, "liquid_blackhole")
        self.px = np.zeros((*self.X.shape, 2))                                              # brightness, opacity

    @staticmethod
    def tone(color) -> float:
        return float(np.mean(color)) * .66

    def over(self, color, a) -> "Gas":
        a = np.broadcast_to(np.asarray(a, float), self.X.shape)
        below = self.px[..., 1]
        out = a + below * (1 - a)
        self.px[..., 0] = np.where(out > 0, (self.tone(color) * a + self.px[..., 0] * below * (1 - a)) / np.maximum(out, 1e-6), self.px[..., 0])
        self.px[..., 1] = out
        return self

    def light(self, color, a, mask=1.0) -> "Gas":
        self.px[..., 0] = 1 - (1 - self.px[..., 0]) * (1 - self.tone(color) * np.broadcast_to(np.asarray(a, float) * mask, self.X.shape))
        return self

    def space(self, d, cx, cy, r, bright=.84, seed=1) -> "Gas":
        v = HOLE.behind(round(self.w), round(self.h), cx, cy, r, seed) * bright
        self.px[..., 0], self.px[..., 1] = np.maximum(v, .035), fill(d)
        return self

    def dim(self, mask) -> "Gas":
        self.px[..., 0] *= 1 - mask
        return self

    def image(self) -> Image.Image:
        v, a = np.clip(self.px[..., 0], 0, 1), self.px[..., 1]
        i = np.where(a > .97, EDGE + np.round(v * (255 - EDGE)), np.where(a < .03, 0, np.clip(np.round(a * 15), 1, 15))).astype("uint8")
        return indexed(i)


def indexed(i: np.ndarray) -> Image.Image:
    im = Image.fromarray(i, "P")
    im.putpalette(palette("liquid_blackhole"))
    im.info["transparency"] = bytes(round(k * 255 / 15) if k < EDGE else 255 for k in range(256))
    return im


def sheet(a: Gas, size=(256, 256)) -> Image.Image:
    """The game cuts its windows out of a larger picture."""
    i = np.zeros((size[1] * S, size[0] * S), "uint8")
    b = np.asarray(a.image())
    i[:b.shape[0], :b.shape[1]] = b
    return indexed(i)


def fill(d: np.ndarray) -> np.ndarray:
    return np.clip(.5 - d * S, 0, 1)


def ring(d: np.ndarray, width: float) -> np.ndarray:
    """The inner edge of a shape."""
    return fill(d) * (1 - fill(d + width))


def arrow(x, y, w, h):
    m, s, n = y + h / 2, h * .17, w * .56
    return [(x, m - s), (x + n, m - s), (x + n, y), (x + w, m), (x + n, y + h), (x + n, m + s), (x, m + s)]


def flame(x, y, w, h):
    p = ((.50, 0), (.60, .18), (.78, .34), (.90, .56), (.86, .80), (.70, 1), (.30, 1), (.14, .80), (.12, .58), (.26, .42), (.34, .26), (.42, .40), (.48, .22))
    return [(x + a * w, y + b * h) for a, b in p]


def drop(x, y, w, h):
    return [(x + w * (.5 + .5 * np.sin(t) * np.sin(t / 2) ** 1.3), y + h * (.5 - .5 * np.cos(t))) for t in np.linspace(0, 2 * np.pi, 40)]


# ---------------------------------------------------------------- the windows of the game
MINE = ((7, 83, 9, 3), (7, 141, 9, 1))                                                      # the player's own slots
WINDOWS = {
    "inventory": dict(label=(0, 300), slots=((7, 7, 1, 4), (97, 17, 2, 2), (76, 61, 1, 1), *MINE), result=((153, 27, 18),), fields=((25, 7, 51, 72),), arrows=((135, 29, 16, 13),), hole=(97, 70, 37)),
    "crafting_table": dict(slots=((29, 16, 3, 3), *MINE), result=((119, 30, 26),), arrows=((90, 35),), hole=(101, 62, 37)),
    "furnace": dict(slots=((55, 16, 1, 1), (55, 52, 1, 1), *MINE), result=((111, 30, 26),), arrows=((80, 35),), fire=True, hole=(88, 60, 37)),
    "blast_furnace": dict(slots=((55, 16, 1, 1), (55, 52, 1, 1), *MINE), result=((111, 30, 26),), arrows=((80, 35),), fire=True, hole=(88, 60, 37)),
    "smoker": dict(slots=((55, 16, 1, 1), (55, 52, 1, 1), *MINE), result=((111, 30, 26),), arrows=((80, 35),), fire=True, hole=(88, 60, 37)),
    "dispenser": dict(slots=((61, 16, 3, 3), *MINE), hole=(88, 56, 38)),
    "hopper": dict(slots=((43, 19, 5, 1), (7, 50, 9, 3), (7, 108, 9, 1)), size=(176, 133), hole=(88, 44, 33), label=(34, 43)),
    "shulker_box": dict(slots=((7, 17, 9, 3), *MINE), hole=(88, 62, 38)),
    "generic_54": dict(slots=((7, 17, 9, 6), (7, 139, 9, 3), (7, 197, 9, 1)), size=(176, 222), hole=(88, 42, 25), label=(34, 132)),       # small chests use only the upper rows, so the hole is up there
    "anvil": dict(slots=((26, 46, 1, 1), (75, 46, 1, 1), *MINE), result=((133, 46, 18),), arrows=((102, 48),), plus=((53, 49, 13),), fields=((59, 20, 110, 16),), hole=(96, 62, 37), extra="anvil"),
    "smithing": dict(slots=((7, 47, 3, 1), *MINE), result=((97, 47, 18),), arrows=((68, 49),), hole=(92, 60, 37), extra="hammer"),
    "grindstone": dict(slots=((48, 18, 1, 1), (48, 39, 1, 1), *MINE), result=((128, 33, 18),), arrows=((95, 34),), hole=(90, 60, 37), extra="grindstone"),
    "stonecutter": dict(slots=((19, 32, 1, 1), *MINE), result=((138, 28, 26),), fields=((51, 14, 66, 56), (118, 14, 14, 56)), hole=(88, 62, 37)),
    "loom": dict(slots=((12, 25, 1, 1), (32, 25, 1, 1), (22, 44, 1, 1), *MINE), result=((138, 52, 26),), fields=((59, 12, 58, 58), (118, 12, 14, 58), (140, 7, 22, 41)), hole=(88, 62, 37)),
    "cartography_table": dict(slots=((14, 14, 1, 1), (14, 51, 1, 1), *MINE), result=((140, 34, 26),), arrows=((38, 34),), plus=((16, 35, 13),), hole=(92, 60, 37)),
    "brewing_stand": dict(slots=((78, 16, 1, 1), (55, 50, 1, 1), (78, 57, 1, 1), (101, 50, 1, 1), (16, 16, 1, 1), *MINE), hole=(88, 62, 37), extra="brewing"),
    "enchanting_table": dict(slots=((14, 46, 1, 1), (34, 46, 1, 1), *MINE), fields=((59, 13, 110, 59),), hole=(70, 62, 37)),
    "crafter": dict(slots=((25, 16, 3, 3), *MINE), result=((129, 30, 26),), hole=(96, 62, 37)),
    "horse": dict(slots=MINE, fields=((25, 17, 54, 54),), hole=(112, 50, 30)),
    "nautilus": dict(slots=MINE, fields=((25, 17, 54, 54),), hole=(112, 50, 30)),
    "villager": dict(slots=((135, 36, 1, 1), (161, 36, 1, 1), (107, 83, 9, 3), (107, 141, 9, 1)), result=((215, 32, 26),), arrows=((186, 38),), fields=((4, 17, 90, 142), (93, 17, 8, 142)), size=(276, 166), sheet=(512, 256), hole=(190, 62, 37), label=(134, 76)),
    "beacon": dict(label=(0, 400), slots=((135, 109, 1, 1), (35, 136, 9, 3), (35, 194, 9, 1)), fields=((8, 8, 106, 91), (114, 8, 108, 91)), size=(230, 219), hole=(114, 92, 46), extra="beacon"),
    "creative_inventory/tab_items": dict(label=(0, 300), slots=((8, 17, 9, 5), (8, 111, 9, 1)), fields=((174, 17, 14, 112),), size=(195, 136), hole=(92, 62, 34)),
    "creative_inventory/tab_item_search": dict(label=(0, 300), slots=((8, 17, 9, 5), (8, 111, 9, 1)), fields=((174, 17, 14, 112), (80, 4, 90, 12)), size=(195, 136), hole=(92, 62, 34)),
    "creative_inventory/tab_inventory": dict(label=(0, 300), slots=((53, 5, 1, 1), (107, 5, 1, 1), (34, 19, 1, 1), (53, 32, 1, 1), (107, 32, 1, 1), (8, 53, 9, 3), (8, 111, 9, 1)), fields=((72, 5, 34, 45), (172, 111, 18, 18)), size=(195, 136), hole=(92, 58, 34), extra="bin"),
}


def window(name: str, about: dict) -> Image.Image:
    w, h = about.get("size", (176, 166))
    a = Gas(w, h)
    d = a.box(.25, .25, w - .5, h - .5, 7)
    a.space(d, *about["hole"], seed=sum(map(ord, name)))
    lx, ly = about.get("label", (34, 76))                                                   # the titles must be readable: at the top, and above the player's own slots
    a.dim(.62 * np.clip((18 - a.Y) / 8, 0, 1))
    a.dim(.60 * np.exp(-((a.X - lx) / 36) ** 4 - ((a.Y - ly) / 7) ** 4))
    for x, y, fw, fh in about.get("fields", ()):
        a.field(x, y, fw, fh)
    for g in about["slots"]:
        a.slots(*g)
    for x, y, s in about.get("result", ()):
        a.slot(x, y, s, s, glow=.75)
    for g in about.get("arrows", ()):
        a.arrow(*g, a=.62)
    for x, y, s in about.get("plus", ()):
        p = a.part(x, y, s, s)
        p.over(1, .6 * np.maximum(p.lines(((x + s / 2, y + 2), (x + s / 2, y + s - 2)), 2), p.lines(((x + 2, y + s / 2), (x + s - 2, y + s / 2)), 2)))
    if about.get("fire"):
        a.over(1, .5 * a.shape(flame(57, 37, 13, 13)))
    extras(a, about.get("extra", ""))
    a.glass(d)
    return sheet(a, about.get("sheet", (256, 256)))


def extras(a: Art, what: str) -> None:
    line, dim = np.ones(3), .55
    if what in ("anvil", "hammer"):
        x, y = (10, 7) if what == "anvil" else (8, 7)
        a.over(line, .55 * a.lines(((x + 4, y + 25), (x + 17, y + 12)), 3.2)); a.over(a.accent, .85 * a.shape(((x + 9, y + 6), (x + 15, y), (x + 29, y + 14), (x + 23, y + 20))))
    if what == "grindstone":
        for p in (((33, 69), (33, 28), (40, 28)), ((81, 69), (81, 28), (74, 28))):
            a.over(line, dim * a.lines(p, 2.4))
        a.over(line, dim * ring(a.box(40, 14, 34, 48, 9), 1.6))
    if what == "brewing":
        for p in (((87, 36), (87, 56)), ((80, 38), (64, 38), (64, 49)), ((94, 38), (110, 38), (110, 49)), ((35, 25), (52, 25), (52, 44), (78, 44))):
            a.over(line, dim * a.lines(p, 2.2))
        a.over(0, .45 * fill(a.box(97.5, 17, 7, 27, 2))); a.over(0, .45 * fill(a.box(63, 14, 12, 29, 4))); a.over(0, .6 * fill(a.box(59, 43.5, 20, 5, 2.5)))
    if what == "beacon":
        for (x, y), n in zip(((29, 32), (29, 58), (29, 84), (168, 32)), (1, 2, 3, 4)):
            for i in range(n):
                k = 4 + 4 * i
                a.over(a.accent if i == 0 else line, (.9 if i == 0 else .5) * a.shape(((x - k / 2 + 1, y - 7 + i * 4), (x + k / 2 - 1, y - 7 + i * 4), (x + k / 2 + 1, y - 3.6 + i * 4), (x - k / 2 - 1, y - 3.6 + i * 4))))
        for x in (38, 60, 82, 104):
            a.over(line, .25 * fill(a.box(x - 1, 108, 2, 18, 1)))
    if what == "bin":
        c = np.ones(3)
        a.light(c, .35 * fill(a.box(173, 112, 16, 16, 2))); a.over(c, .9 * np.maximum(a.lines(((177, 116), (185, 124)), 1.6), a.lines(((185, 116), (177, 124)), 1.6)))


# ---------------------------------------------------------------- small pictures
def sprites(theme: str) -> dict[str, tuple[Image.Image, dict | None]]:
    """Everything below textures/gui/sprites/: the picture and how it may be stretched."""
    out: dict[str, tuple[Image.Image, dict | None]] = {}

    def put(names: str, a: Art, nine: int | dict | None = None, inner=False) -> None:
        meta = None
        if nine is not None:
            meta = {"gui": {"scaling": {"type": "nine_slice", "width": round(a.w), "height": round(a.h), "border": nine, **({"stretch_inner": True} if inner else {})}}}
        im = a.image()
        for n in names.split():
            out[n] = (im, meta)

    def new(w, h) -> Art:
        return Art(w, h, theme)

    def pane(w, h, dark=.60, edge=1.0, glow=0.0, r=3.0, body=None) -> Art:
        """A piece of dark glass."""
        a = new(w, h)
        d = a.box(.25, .25, w - .5, h - .5, r)
        a.over(a.deep * .16 if body is None else body, fill(d) * dark)
        a.glass(d, 0, h, edge)
        if glow:
            a.light(a.accent, glow * (.35 + .65 * np.exp(-np.maximum(-d, 0) / 2.2)), fill(d))
        return a

    def cross(w, h, size=8, red=True) -> Art:
        a = new(w, h)
        c, cx, cy = np.array([1, .38, .36]) if red else a.accent, w / 2, h / 2
        for k, p in ((3.6, .30), (1.9, 1)):
            a.over(c if p == 1 else 0, p * np.maximum(a.lines(((cx - size, cy - size), (cx + size, cy + size)), k), a.lines(((cx + size, cy - size), (cx - size, cy + size)), k)))
        return a

    # slots
    put("container/slot", new(18, 18).slot(0, 0))
    for n, back in (("container/slot_highlight_back container/bundle/slot_highlight_back", True), ("container/slot_highlight_front container/bundle/slot_highlight_front", False)):
        a = new(24, 24); d = a.box(3.5, 3.5, 17, 17, 2.6)
        a.over(a.accent, fill(d) * .30 if back else .10 * fill(d) + .85 * ring(d, .9)); put(n, a, 4)
    put("container/bundle/slot_background", new(24, 24).slot(3, 3), 4)
    a = new(18, 18).slot(0, 0); a.over(0, .45 * fill(a.box(1, 1, 16, 16, 2))); a.over(1, .35 * np.maximum(a.lines(((5, 5), (13, 13)), 1.4), a.lines(((13, 5), (5, 13)), 1.4))); put("container/crafter/disabled_slot", a)
    for n, on in (("powered", 1), ("unpowered", 0)):
        a = new(16, 16); a.over(1, .25 * ring(a.box(2, 2, 12, 12, 6), 1)); a.over(np.array([1, .30, .26]) if on else 1, (.95 if on else .22) * fill(a.box(5, 5, 6, 6, 3))); put(f"container/crafter/{n}_redstone", a)
    a = new(90, 54); a.slots(0, 0, 5, 3); put("container/horse/chest_slots", a)
    for n in ("effect_background", "effect_background_ambient"):
        put(f"container/inventory/{n}", pane(32, 32, .72, 1.0, .12 if "ambient" in n else 0, 4), 4)
    put("toast/advancement toast/now_playing", pane(160, 32, .86, 1.0, .05, 5), 5)                                                     # the messages in the corner; those with black text stay as they are

    # progress
    for n in ("furnace", "blast_furnace", "smoker"):
        a = new(24, 16); m = a.shape(arrow(1, 0, 22, 15)); t = np.clip(a.X / 22, 0, 1)[..., None]
        a.over(a.accent * (1 - t) + a.accent2 * t, m); put(f"container/{n}/burn_progress", a)
        a = new(14, 14); t = np.clip(a.Y / 13, 0, 1)[..., None]; a.over(a.accent2 * (1 - t) + a.accent * t, a.shape(flame(1, 1, 13, 13))); a.over(1, .85 * a.shape(flame(4.5, 7, 6, 6.5))); put(f"container/{n}/lit_progress", a)
    a = new(9, 28); a.over(a.accent2, fill(a.box(1.5, 1, 6, 26, 2))); put("container/brewing_stand/brew_progress", a)
    a = new(12, 29)
    for x, y, r in ((4, 25, 2), (8, 21, 1.5), (3.5, 17, 1.7), (7.5, 12, 2), (4.5, 7, 1.4), (8, 3, 1.3)):
        a.over(a.accent2, .9 * ring(a.box(x - r, y - r, 2 * r, 2 * r, r), .8))
    put("container/brewing_stand/bubbles", a)
    a = new(18, 4); a.over(a.accent, fill(a.box(0, .5, 18, 3, 1.5))); put("container/brewing_stand/fuel_length", a)
    for n in ("anvil", "cartography_table", "grindstone", "smithing"):
        put(f"container/{n}/error", cross(28, 21, 6))
    put("container/loom/error", cross(26, 26, 8)); put("container/villager/out_of_stock", cross(28, 21, 6))

    # fields, lists, buttons in windows
    put("container/anvil/text_field", pane(110, 16, .62, .7)); put("container/anvil/text_field_disabled", pane(110, 16, .40, .35))
    for n, g, e in (("button", 0, .8), ("button_disabled", 0, .3), ("button_highlighted", .30, 1.2), ("button_selected", .55, 1.3)):
        put(f"container/beacon/{n}", pane(22, 22, .66, e, g))
    a = new(18, 18); a.over(np.array([.42, .95, .62]), a.lines(((4, 9.5), (7.8, 13), (14, 5)), 2.4)); put("container/beacon/confirm", a); put("container/beacon/cancel", cross(18, 18, 4.6))
    for n, g, e in (("enchantment_slot", 0, .8), ("enchantment_slot_disabled", 0, .25), ("enchantment_slot_highlighted", .35, 1.2)):
        put(f"container/enchanting_table/{n}", pane(108, 19, .58, e, g))
    for i in (1, 2, 3):
        for off in ("", "_disabled"):
            a = new(16, 16)
            for k in range(i):
                x, y = ((8, 8),) [k] if i == 1 else ((5, 8), (11, 8))[k] if i == 2 else ((8, 4.5), (4.5, 10.5), (11.5, 10.5))[k]
                c = a.accent2 if not off else np.ones(3) * .6
                a.over(0, .8 * fill(a.box(x - 2.2, y - 2.2, 4.4, 4.4, 2.2))); a.over(c, (.95 if not off else .35) * ring(a.box(x - 3.1, y - 3.1, 6.2, 6.2, 3.1), 1.1))
            put(f"container/enchanting_table/level_{i}{off}", a)
    for n in ("creative_inventory", "loom", "stonecutter"):
        put(f"container/{n}/scroller", pane(12, 15, .85, 1.3, .30, 2.5, new(1, 1).deep * .55)); put(f"container/{n}/scroller_disabled", pane(12, 15, .45, .4, 0, 2.5))
    put("container/villager/scroller", pane(6, 27, .85, 1.3, .30, 2.5, new(1, 1).deep * .55)); put("container/villager/scroller_disabled", pane(6, 27, .45, .4, 0, 2.5))
    for n, w, h in (("loom/pattern", 14, 14), ("stonecutter/recipe", 16, 18)):
        put(f"container/{n}", pane(w, h, .55, .6, 0, 1.6)); put(f"container/{n}_highlighted", pane(w, h, .55, 1.1, .30, 1.6)); put(f"container/{n}_selected", pane(w, h, .75, .8, .12, 1.6, np.zeros(3)))
    a = new(10, 9); a.over(a.accent, a.shape(arrow(0, 0, 10, 9))); put("container/villager/trade_arrow", a)
    a = new(10, 9); a.over(1, .25 * a.shape(arrow(0, 0, 10, 9))); a.over(np.array([1, .38, .36]), a.lines(((1.5, 1), (8.5, 8)), 1.5)); put("container/villager/trade_arrow_out_of_stock", a)
    a = new(9, 2); a.over(np.array([1, .38, .36]), 1); put("container/villager/discount_strikethrough", a)
    for n, c, p in (("background", None, .5), ("current", "accent", 1), ("result", "accent2", .8)):
        a = new(102, 5); a.over(0 if c is None else getattr(a, c), p * fill(a.box(0, .5, 102, 4, 2))); put(f"container/villager/experience_bar_{n}", a)
    for n, w, h in (("map", 66, 66), ("scaled_map", 66, 66), ("duplicated_map", 50, 66)):
        put(f"container/cartography_table/{n}", pane(w, h, .55, .9))

    # tabs of the creative inventory: they join the window below or above them
    for side in ("top", "bottom"):
        for on in ("selected", "unselected"):
            a = new(26, 32); up = side == "top"; lift = 0 if on == "selected" else 2
            d = a.box(.25, .25 + lift, 25.5, 40, 5) if up else a.box(.25, -8.25 - lift, 25.5, 40, 5)
            a.over(a.deep * (.30 if on == "selected" else .12) + .01, fill(d) * (.96 if on == "selected" else .72)); a.glass(d, 0, 32, 1.0 if on == "selected" else .45)
            for i in range(1, 8):
                put(f"container/creative_inventory/tab_{side}_{on}_{i}", a)

    # buttons and other controls
    put("widget/button widget/realms_button", pane(200, 20, .62, 1.0, 0, 4), 5); put("widget/button_highlighted widget/realms_button_highlighted", pane(200, 20, .66, 1.35, .30, 4), 5); put("widget/button_disabled widget/realms_button_disabled", pane(200, 20, .42, .3, 0, 4), 5)
    put("widget/slider", pane(200, 20, .50, .6, 0, 4), 5); put("widget/slider_highlighted", pane(200, 20, .55, 1.0, .12, 4), 5)
    put("widget/slider_handle", pane(8, 20, .90, 1.3, .25, 3, new(1, 1).deep * .6), 3); put("widget/slider_handle_highlighted", pane(8, 20, .95, 1.5, .55, 3, new(1, 1).deep * .8), 3)
    put("widget/text_field widget/preedit", pane(200, 20, .68, .6, 0, 3), 4); put("widget/text_field_highlighted", pane(200, 20, .72, 1.3, .10, 3), 4)
    for hi in ("", "_highlighted"):
        for on in ("", "_selected"):
            a = pane(20, 20, .62, 1.3 if hi else .9, (.25 if hi else 0) + (.18 if on else 0), 4)
            if on:
                a.over(a.accent2, a.lines(((5, 10.3), (8.8, 14), (15, 6)), 2.4))
            put(f"widget/checkbox{on}{hi}", a)
        put(f"widget/cross_button{hi}", Art.over(cross(14, 14, 3.6, not hi), 0, 0))
        for on in ("", "_selected"):
            put(f"widget/tab{on}{hi}", pane(130, 24, .70 if on else .45, 1.2 if on or hi else .5, (.20 if on else 0) + (.15 if hi else 0), 4), {"left": 5, "top": 5, "right": 5, "bottom": 1})
    for lock in ("locked", "unlocked"):
        for k, g, e in (("", 0, .9), ("_highlighted", .30, 1.3), ("_disabled", 0, .3)):
            a = pane(20, 20, .62, e, g, 4); p = .35 if k == "_disabled" else .95
            a.over(a.accent2 if lock == "locked" else 1, p * fill(a.box(5.5, 9.5, 9, 6.5, 1.4))); x = 0 if lock == "locked" else 3.4
            a.over(a.accent2 if lock == "locked" else 1, p * a.lines(((7.4 + x, 9.5), (7.4 + x, 6.6), (8.6 + x, 5.2), (11.4 + x, 5.2), (12.6 + x, 6.6), *(((12.6, 9.5),) if lock == "locked" else ())), 1.5)); put(f"widget/{lock}_button{k}", a)
    put("widget/scroller", pane(6, 32, .90, 1.2, .25, 3, new(1, 1).deep * .6), 2); a = new(6, 32); a.over(0, .45 * fill(a.box(1, 0, 4, 32, 2))); put("widget/scroller_background", a, 2)

    # what is always on the screen
    a = new(182, 22); d = a.box(.25, .25, 181.5, 21.5, 5); a.space(d, 91, 11, 15, .55, 3); a.over(0, .20 * fill(d))
    for i in range(9):
        a.slot(2 + 20 * i - .5, 2, 19, 18)
    a.glass(d); put("hud/hotbar", a)
    a = new(24, 23); d = a.box(.6, .4, 22.8, 22.2, 4.5); a.over(a.accent, .95 * ring(d, 1.5)); a.over(1, .55 * ring(a.box(1.1, .9, 21.8, 21.2, 4), .5)); a.over(a.accent, .22 * fill(d) * np.exp(-np.maximum(-d, 0) / 2.4)); put("hud/hotbar_selection", a)
    for n, x in (("left", 0), ("right", 7)):
        a = new(29, 24); d = a.box(x + .25, 1.25, 21.5, 21.5, 5); a.over(a.deep * .16, .62 * fill(d)); a.slot(x + 1.5, 2.5, 19, 19); a.glass(d); put(f"hud/hotbar_offhand_{n}", a)
    for n in ("experience", "jump"):
        a = new(182, 5); a.over(0, .55 * fill(a.box(0, .25, 182, 4.5, 2.2))); a.light(1, .22, ring(a.box(0, .25, 182, 4.5, 2.2), .6)); put(f"hud/{n}_bar_background", a)
        a = new(182, 5); t = np.clip(a.X / 182, 0, 1)[..., None]; a.over(a.accent * (1 - t) + a.accent2 * t, fill(a.box(0, .25, 182, 4.5, 2.2))); a.light(1, .45, fill(a.box(1, .9, 180, 1, .5))); put(f"hud/{n}_bar_progress", a)
    for n in ("effect_background", "effect_background_ambient"):
        put(f"hud/{n}", pane(24, 24, .62, 1.0, .14 if "ambient" in n else 0, 5))

    # recipe book
    for hi in ("", "_highlighted"):
        a = pane(20, 18, .66, 1.3 if hi else .9, .30 if hi else 0, 3); a.over(a.accent, .95 * fill(a.box(5, 4, 10, 10, 1.4))); a.over(0, .5 * fill(a.box(7, 4, .9, 10, 0))); a.over(1, .8 * fill(a.box(9.4, 6.4, 4, 1.1, .5))); put(f"recipe_book/button{hi}", a)
        for g in ("", "furnace_"):
            for on in ("enabled", "disabled"):
                a = pane(26, 16, .66, 1.3 if hi else .9, .22 if hi else 0, 4); x = 15 if on == "enabled" else 3
                a.over(a.accent2 if on == "enabled" else 1, (.95 if on == "enabled" else .35) * (fill(a.box(x, 4, 8, 8, 4)) if not g else a.shape(flame(x, 3, 8, 10)))); put(f"recipe_book/{g}filter_{on}{hi}", a)
        for g in ("crafting", "furnace"):
            for off in ("", "_disabled"):
                put(f"recipe_book/{g}_overlay{off}{hi}", pane(24, 24, .70, 1.2 if hi else .7, (.25 if hi else 0), 3, np.array([.20, .03, .03]) if off else None))
        for n, flip in (("page_forward", False), ("page_backward", True)):
            a = new(12, 17); p = [(3, 3), (9, 8.5), (3, 14)]; a.over(a.accent if hi else 1, (1 if hi else .7) * a.lines([(12 - x, y) if flip else (x, y) for x, y in p], 2.2)); put(f"recipe_book/{n}{hi}", a)
    put("recipe_book/overlay_recipe", pane(32, 32, .90, 1.0, 0, 4), 5)
    for n in ("slot_craftable", "slot_many_craftable", "slot_uncraftable", "slot_many_uncraftable"):
        bad = "un" in n; a = pane(25, 25, .62, .8, 0, 3, np.array([.24, .03, .03]) if bad else None)
        if "many" in n:
            a.over(a.accent if not bad else np.array([1, .45, .42]), .8 * fill(a.box(19, 19, 3.4, 3.4, 1.7)))
        put(f"recipe_book/{n}", a)
    for n, k in (("tab", 0), ("tab_selected", 1)):
        a = new(35, 27); d = a.box(.25 + 2 * (1 - k), .25, 44, 26.5, 5); a.over(a.deep * (.30 if k else .12), fill(d) * (.95 if k else .68)); a.glass(d, 0, 27, 1.0 if k else .45); put(f"recipe_book/{n}", a)

    # tooltips
    a = new(100, 100); d = a.box(3, 3, 94, 94, 4); a.over(a.deep * .09, .90 * fill(d)); put("tooltip/background", a, 9)
    a = new(100, 100); t = np.clip((a.Y - 3) / 94, 0, 1)[..., None]; a.over(a.accent * (1 - t) + a.deep * t, .85 * ring(a.box(3, 3, 94, 94, 4), 1)); put("tooltip/frame", a, 10, True)

    # the tabs of the advancements
    for side, (w, h) in {"above": (28, 32), "below": (28, 32), "left": (32, 28), "right": (32, 28)}.items():
        for where in (("left", "middle", "right") if side in ("above", "below") else ("top", "middle", "bottom")):
            for on in ("", "_selected"):
                a = new(w, h); x, y, bw, bh = {"above": (.25, .25, w - .5, h + 9), "below": (.25, -9, w - .5, h + 8.75), "left": (.25, .25, w + 9, h - .5), "right": (-9, .25, w + 8.75, h - .5)}[side]
                d = a.box(x, y, bw, bh, 5); a.over(a.deep * (.30 if on else .12), fill(d) * (.95 if on else .72)); a.glass(d, 0, h, 1.0 if on else .45); put(f"advancements/tab_{side}_{where}{on}", a)
    return out


def more_windows() -> dict[str, Image.Image]:
    """Large pictures that are not in the list above."""
    out = {}
    a = Gas(147, 166); d = a.box(.25, .25, 146.5, 165.5, 7); a.space(d, 74, 92, 30, .62, 8); a.field(24, 12, 81, 14); a.glass(d); out["gui/recipe_book"] = sheet(a)         # the book next to the inventory
    a = Gas(252, 140); d = a.box(.25, .25, 251.5, 139.5, 7); hole = a.box(9, 18, 234, 113, 3)                                                                  # the advancements: in the middle is their tree
    a.space(d, 126, 70, 60, .7, 9); a.dim(.5 * np.clip((20 - a.Y) / 8, 0, 1)); a.glass(d); a.light(1, .6, ring(-hole, 1)); a.px[..., 1] *= 1 - fill(hole); out["gui/advancements/window"] = sheet(a)
    for face in range(6):                                                                   # around the title screen, for profiles without the in-game menu
        a = Gas(256, 256); a.space(np.full(a.X.shape, -9.0), 128, 124, 34 if face in (0, 2) else 0, .92, 40 + face); out[f"gui/title/background/panorama_{face}"] = a.image()
    return out


def others(theme: str) -> dict[str, Image.Image]:
    """Small pictures below textures/ that are no sprites."""
    out = {}
    n = 32; a = Art(n, n, theme); v = HOLE.behind(n, n, 16, 16, 5.0, 2); v *= np.clip(1.15 - np.hypot(a.X - 16, a.Y - 16) / 15, 0, 1) ** .7                                   # the sun is a black hole
    a.px[..., :3] = np.stack([np.interp(v * 1.25, AT, [c[k] for c in a.gas]) for k in range(3)], -1); a.px[..., 3] = 1; out["environment/celestial/sun"] = a.image()
    for name, p in (("gui/menu_background", .50), ("gui/inworld_menu_background", .50), ("gui/menu_list_background", .45), ("gui/inworld_menu_list_background", .40)):
        out[name] = Image.new("RGBA", (16, 16), (*(int(x * 255 * .10) for x in rgb(THEMES[theme][2])), int(p * 255)))
    icon = Art(32, 32, theme); icon.space(icon.box(0, 0, 32, 32, 7), 16, 16, 8, .9, 4); icon.glass(icon.box(.25, .25, 31.5, 31.5, 7)); out["pack"] = icon.image()
    return out


SHADER_OLD = """#version 330

#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>

in vec3 Position;
in vec4 Color;
in vec2 UV0;
in ivec2 UV2;

uniform sampler2D Sampler2;

out float sphericalVertexDistance;
out float cylindricalVertexDistance;
out vec4 vertexColor;
out vec2 texCoord0;

// The titles of windows are dark grey (#404040) in the game's code. On dark glass they have to be light.
void main() {
    vec4 color = Color;
    if (all(lessThan(abs(color.rgb - 64.0 / 255.0), vec3(0.0021)))) color.rgb = vec3(%s);
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);
    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    vertexColor = color * texelFetch(Sampler2, UV2 / 16, 0);
    texCoord0 = UV0;
}
"""
SHADER_NEW = """#version 330
#extension GL_ARB_separate_shader_objects : require

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
#include <minecraft:fog.glsl>
#include <minecraft:sample_lightmap.glsl>
#endif
#include <minecraft:dynamictransforms.glsl>
#include <minecraft:projection.glsl>

layout(location = 0) in vec3 Position;
layout(location = 1) in vec4 Color;
layout(location = 2) in vec2 UV0;
#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
layout(location = 3) in ivec2 UV2;
uniform sampler2D Sampler2;
layout(location = 0) out float sphericalVertexDistance;
layout(location = 1) out float cylindricalVertexDistance;
#endif
layout(location = 2) out vec4 vertexColor;
layout(location = 3) out vec2 texCoord0;

// The titles of windows are dark grey (#404040) in the game's code. On dark glass they have to be light.
void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);
#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    vertexColor = Color * sample_lightmap(Sampler2, UV2);
#else
    vertexColor = Color;
    if (all(lessThan(abs(Color.rgb - 64.0 / 255.0), vec3(0.0021)))) vertexColor.rgb = vec3(%s);
#endif
    texCoord0 = UV0;
}
"""


def png(im: Image.Image) -> bytes:
    b = io.BytesIO()
    im.save(b, "PNG", optimize=True, **({"transparency": im.info["transparency"]} if im.mode == "P" else {}))
    return b.getvalue()


def make(path: Path = SOURCE) -> Path:
    light, base = ", ".join(f"{x:.2f}" for x in TEXT), "assets/minecraft/textures/"
    files = {"pack.mcmeta": json.dumps({"pack": {"description": "", "min_format": FORMATS[0], "max_format": [FORMATS[1], 99]},
                                        "overlays": {"entries": [{"min_format": [f, 0], "max_format": [f, 99], "directory": d} for f, d in zip(FORMATS, ("mc_1_21_11", "mc_26_3"))]}}).encode(),
             "all/mc_1_21_11/assets/minecraft/shaders/core/rendertype_text.vsh": (SHADER_OLD % light).encode(), "all/mc_26_3/assets/minecraft/shaders/core/text.vsh": (SHADER_NEW % light).encode()}
    for n, about in WINDOWS.items():
        files[f"window/{base}gui/container/{n}.png"] = png(window(n, about))
    for n, im in more_windows().items():
        files[f"window/{base}{n}.png"] = png(im)
    for theme in THEMES:
        done: dict[int, bytes] = {}                                                         # the same picture under several names
        for n, (im, meta) in sprites(theme).items():
            if id(im) not in done:
                done[id(im)] = png(im)
            files[f"{theme}/{base}gui/sprites/{n}.png"] = done[id(im)]
            if meta:
                files[f"all/{base}gui/sprites/{n}.png.mcmeta"] = json.dumps(meta).encode()
        for n, im in others(theme).items():
            files[f"{theme}/pack.png" if n == "pack" else f"{theme}/{base}{n}.png"] = png(im)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n in sorted(files):
            z.writestr(zipfile.ZipInfo(n, (2027, 1, 1, 0, 0, 0)), files[n], zipfile.ZIP_STORED if n.endswith(".png") else zipfile.ZIP_DEFLATED)
    return path


if __name__ == "__main__":
    p = make()
    print(f"{p.name}: {p.stat().st_size / 1e6:.2f} MB, {len(zipfile.ZipFile(p).namelist())} files")
    if "--try" in sys.argv:
        for t in THEMES:
            (f := Path(sys.argv[sys.argv.index("--try") + 1]) / f"{t}.zip").write_bytes(finished(t))
            print(f"{f}: {f.stat().st_size / 1e6:.2f} MB")
