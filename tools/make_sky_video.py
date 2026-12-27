"""Generates a seamless looping animated sky (assets/backgrounds/sky_loop.mp4 + sky_still.png).
Clouds come from horizontally-periodic noise, scrolled by an exact period -> perfect loop.
Replace sky_loop.mp4 with any H.264 video you like; the launcher only needs that filename."""
import subprocess, sys
from pathlib import Path
import numpy as np, cv2

W, H, FPS, SECONDS = 640, 360, 24, 36
OUT = Path(__file__).resolve().parent.parent / "assets" / "backgrounds"
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(7)


def periodic_noise(period_cells: int, k: int = 1, octaves=5):
    """H x W field made of k identical tiles, each exactly periodic -> period W/k, so scrolling W/k loops."""
    Wk = W // k
    field = np.zeros((H, Wk), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        cx = period_cells * 2 ** o
        cy = max(2, int(cx * H / Wk))
        g = rng.random((cy + 1, cx)).astype(np.float32)
        g = np.concatenate([g, g[:, :1]], axis=1)          # wrap in x
        up = cv2.resize(g, (Wk + 1, H), interpolation=cv2.INTER_CUBIC)[:, :Wk]
        field += amp * up
        tot += amp
        amp *= 0.5
    return np.tile(field / tot, (1, k))


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def roll_frac(f, shift):
    s = int(np.floor(shift)); a = shift - s
    return (1 - a) * np.roll(f, s, axis=1) + a * np.roll(f, s + 1, axis=1)


# (noise, total scroll px over the loop, coverage threshold, opacity, vertical band, brightness)
layers = []
for period, k, scroll, thr, op, band in [(3, 2, W / 2, 0.60, 0.55, (0.00, 0.55)),
                                         (3, 1, W, 0.56, 0.85, (0.20, 0.95)),
                                         (4, 1, W, 0.54, 1.00, (0.45, 1.20))]:
    n = periodic_noise(period, k)
    n = (n - n.min()) / (n.max() - n.min())
    yy = np.linspace(0, 1, H)[:, None]
    mask = smooth(yy, band[0], band[0] + 0.25) * (1 - smooth(yy, band[1] - 0.25, band[1] + 0.05)) if band[1] < 1.1 else smooth(yy, band[0], band[0] + 0.3)
    layers.append((n, scroll, thr, op, mask.astype(np.float32)))

yy = np.linspace(0, 1, H)[:, None, None].astype(np.float32)
top = np.array([235, 130, 45], np.float32) / 1.0      # BGR deep sky blue
mid = np.array([252, 190, 105], np.float32)
low = np.array([255, 232, 190], np.float32)
sky = np.where(yy < 0.6, top + (mid - top) * (yy / 0.6), mid + (low - mid) * ((yy - 0.6) / 0.4))
sky = np.repeat(sky, W, axis=1)

N = FPS * SECONDS


def render(i):
    t = i / N
    img = sky.copy()
    for k, (n, scroll, thr, op, mask) in enumerate(layers):
        f = roll_frac(n, -scroll * t)
        # slight vertical shading: lit from above
        up = np.roll(f, 6, axis=0)
        alpha = smooth(f, thr, thr + 0.16) * mask * op
        shade = np.clip((f - up) * 6.0, -0.35, 0.35)
        col = np.stack([np.full_like(f, 255.0), np.full_like(f, 252.0), np.full_like(f, 250.0)], -1)
        col = col * (1 + shade[..., None] * 0.15) - (0.5 - np.clip(f, 0, 1))[..., None] * np.array([40, 22, 10], np.float32) * (alpha[..., None] > 0.05)
        img = img * (1 - alpha[..., None]) + np.clip(col, 0, 255) * alpha[..., None]
    return np.clip(img, 0, 255).astype(np.uint8)


cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS),
       "-i", "-", "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-pix_fmt", "yuv420p",
       "-movflags", "+faststart", str(OUT / "sky_loop.mp4")]
p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
for i in range(N):
    fr = render(i)
    if i == 0:
        cv2.imwrite(str(OUT / "sky_still.png"), fr)
    p.stdin.write(fr.tobytes())
p.stdin.close(); p.wait()
print("done", (OUT / "sky_loop.mp4").stat().st_size // 1024, "KB")
