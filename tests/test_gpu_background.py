"""The GPU background needs a real screen and a graphics driver, so this test only runs on request:

    set SUFFER_GPU_TESTS=1     (PowerShell: $env:SUFFER_GPU_TESTS=1)
    python -m unittest tests.test_gpu_background

It opens a window outside the visible area for a few seconds and reads back what the graphics card has drawn."""
import json, os, subprocess, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CODE = r'''
import json, sys, time
from pathlib import Path
from PySide6.QtCore import Qt; from PySide6.QtGui import QColor, QImage; from PySide6.QtWidgets import QApplication, QWidget
from suffer.ui.liquid import background as B, contrast as C; from suffer.ui.liquid.theme import install, theme
app = QApplication([]); install(app); out = {}
def run(ms, until=lambda: False):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end and not until(): app.processEvents(); time.sleep(.004)
w = QWidget(); w.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint); w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); w.setGeometry(-3000, 50, 640, 360)
bg = B.BlackHoleBackground(B.BackgroundConfig(folder=Path(sys.argv[1]), interval_s=1.0), w, fade_ms=400); bg.setGeometry(w.rect()); w.show(); out["surface"] = bg.surface.kind
seen, peak = [], []
bg.statusChanged.connect(lambda: bg.status().file and bg.status().file not in seen and seen.append(bg.status().file))
run(9000, lambda: (peak.append(bg.decoders()), len(seen) >= 3)[1]); out["seen"], out["peak"] = list(seen), max(peak)
if bg.surface.kind == "gpu":
    run(900, lambda: bg.decoders() == 1 and not bg._fade.running); a = bg.surface.grabFramebuffer(); bg._sleep.setInterval(100); bg.pause(); run(4000, bg.isAsleep); run(200); b = bg.surface.grabFramebuffer(); out["asleep"] = bg.isAsleep(); d = a.width() / 640
    out["frozen_difference"] = max(abs(a.pixelColor(int(x * d), int(y * d)).lightness() - b.pixelColor(int(x * d), int(y * d)).lightness()) for x, y in ((60, 330), (400, 300), (600, 250))); f = bg.status().file; seen.clear(); bg.resume(); run(6000, lambda: len(seen) > 0); out["woke_up_with_the_same_video"] = seen[:1] == [f]
    out["curve"] = bool(bg.surface.root.property("curve"))
    bg.apply(B.BackgroundConfig("static")); white = QImage(640, 360, QImage.Format.Format_RGB32); white.fill(QColor("white")); bg.surface.set_backdrop(white); run(500)
    im = bg.surface.grabFramebuffer(); out["white"] = im.pixelColor(im.width() // 2, im.height() - 20).lightnessF(); out["allowed"] = C.brightest_backdrop()
    bg.set_glow(320, 250, 1.0); run(300); im = bg.surface.grabFramebuffer(); d = im.width() / 640; out["glow"] = im.pixelColor(int(320 * d), int(250 * d)).lightnessF() - im.pixelColor(int(20 * d), int(340 * d)).lightnessF()
    bg.surface.broken.emit("simulated driver problem"); run(600); out["after_driver_problem"] = (bg.surface.kind, bg.status().state)
bg.release(); w.close(); print("RESULT" + json.dumps(out))
'''


@unittest.skipUnless(os.environ.get("SUFFER_GPU_TESTS") == "1", "needs a screen and a graphics driver: set SUFFER_GPU_TESTS=1")
class GpuBackgroundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"}; env["PYTHONPATH"] = str(ROOT)
        r = subprocess.run([sys.executable, "-c", CODE, str(ROOT / "tests" / "fixtures" / "videos")], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT")), None)
        if line is None:
            raise AssertionError(f"exit code {r.returncode}\n{r.stderr[-1500:]}")
        cls.r, cls.code = json.loads(line[6:]), r.returncode

    def test_plays_on_the_gpu_with_crossfades(self): self.assertEqual((self.r["surface"], self.code), ("gpu", 0)); self.assertEqual(self.r["seen"][:3], ["clip-1.mp4", "clip-2.mp4", "clip-10.mp4"]); self.assertEqual(self.r["peak"], 2)
    def test_shader_keeps_a_white_picture_dark_enough_for_text(self): self.assertTrue(self.r["curve"]); self.assertLessEqual(self.r["white"], self.r["allowed"] + .01); self.assertGreater(self.r["white"], self.r["allowed"] * .6)
    def test_sleeping_keeps_the_picture(self): self.assertTrue(self.r["asleep"]); self.assertLess(self.r["frozen_difference"], 12); self.assertTrue(self.r["woke_up_with_the_same_video"])
    def test_pointer_light_is_visible(self): self.assertGreater(self.r["glow"], .02)
    def test_continues_in_software_after_a_driver_problem(self): self.assertEqual(self.r["after_driver_problem"][0], "software"); self.assertEqual(self.r["after_driver_problem"][1], "image")


if __name__ == "__main__":
    unittest.main()
