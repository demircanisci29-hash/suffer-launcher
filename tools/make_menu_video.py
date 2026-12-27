"""Renders the black hole video for Minecraft's menu (assets/ingame/blackhole.sfv).

Same ray tracer as the launcher backgrounds (make_blackhole_videos.py), but a scene of its own: the hole sits on the right, large, and the
left side is calm because the menu is there. Minecraft cannot play MP4 files, so the frames are stored as grey JPEG images in one file.
The colours come from the launcher theme and are applied by the graphics card while the game is running.

    python tools/make_menu_video.py                   # the video and the still image inside the mod
    python tools/make_menu_video.py --preview a.png   # one frame

File format "SFV1": 4 bytes magic, uint32 (little endian) length of the JSON header, the header, then the JPEG images one after the other.
Header: width, height, fps, sizes (bytes of every image), hole (for every image: centre x and y and radius of the shadow, as fractions of the
image width, the image height and the image height). The game pulls the light of the mouse pointer to exactly this place."""
from __future__ import annotations
import argparse
import io
import json
import math
import struct
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image
from PySide6.QtGui import QGuiApplication, QImage

import make_blackhole_videos as bh

ROOT = Path(__file__).resolve().parent.parent
OUT, STILL = ROOT / "assets" / "ingame" / "blackhole.sfv", ROOT / "ingame_menu" / "src" / "common" / "resources" / "assets" / "suffer_menu" / "still.sfv"
_g = lambda v: (v, v, v)  # noqa: E731
SCENE = bh.Scene("menu", 14.2, 7.0, 32, 46, -11, (0.50, 0.02), 30, _g(1.0), _g(.60), _g(.30), _g(.10), 1.0, 1.0, 0.0)
bh.GRADE = bh.GRADE.replace("c + n * 1.1 / 255.", "c")          # no film grain: it triples the file size, and the game adds its own


def hole(s: bh.Scene, phase: float, aspect: float) -> tuple[float, float, float]:
    """Where the shadow of the hole is in the image. Follows the camera movement in `Renderer.frame`."""
    a = 2 * math.pi * phase
    x, y, d = s.shift[0] + .012 * math.cos(a), s.shift[1] + .010 * math.sin(a), s.distance * (1 + .022 * math.sin(a))
    angle = math.asin(1.5 * math.sqrt(3) / d * math.sqrt(1 - 1 / d))                                   # size of the shadow; 1.055 measured in the images
    return round(.5 + x / (2 * aspect), 5), round(.5 - y / 2, 5), round(1.055 * math.tan(angle) / math.tan(math.radians(s.fov) / 2) / 2, 5)


def jpeg(img: QImage, quality: int) -> bytes:
    img = img.convertToFormat(QImage.Format.Format_Grayscale8)
    a = np.frombuffer(bytes(img.constBits()), np.uint8).reshape(img.height(), img.bytesPerLine())[:, :img.width()]
    b = io.BytesIO(); Image.fromarray(a).save(b, "JPEG", quality=quality, optimize=True)
    return b.getvalue()


def write(path: Path, frames: list[bytes], w: int, h: int, fps: float, holes: list) -> None:
    head = json.dumps({"width": w, "height": h, "fps": fps, "sizes": [len(f) for f in frames], "hole": holes}, separators=(",", ":")).encode()
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(".tmp")
    tmp.write_bytes(b"SFV1" + struct.pack("<I", len(head)) + head + b"".join(frames)); tmp.replace(path)
    print(f"{path.name}: {len(frames)} frame(s), {path.stat().st_size / 1e6:.1f} MB")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--size", default="1600x900"); ap.add_argument("--fps", type=float, default=20); ap.add_argument("--seconds", type=float, default=12)
    ap.add_argument("--quality", type=int, default=76); ap.add_argument("--preview", type=Path)
    a = ap.parse_args(); w, h = (int(x) for x in a.size.split("x")); n = round(a.fps * a.seconds); t = time.time()
    app = QGuiApplication(sys.argv[:1]); r = bh.Renderer(w, h)  # noqa: F841 - the application object must stay alive
    if a.preview:
        r.frame(SCENE, .3).save(str(a.preview)); return 0
    frames = [jpeg(r.frame(SCENE, i / n, i), a.quality) for i in range(n)]; holes = [hole(SCENE, i / n, w / h) for i in range(n)]
    write(OUT, frames, w, h, a.fps, holes); k = round(n * .3)
    write(STILL, [frames[k]], w, h, 1, [holes[k]]); print(f"{time.time() - t:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
