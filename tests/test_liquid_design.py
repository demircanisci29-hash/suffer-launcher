"""Design tokens, readability, glass painting and its cache, icons, and the rule that no old Cloud graphics are used."""
import ast, re, unittest
from gui_helpers import *
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor
from suffer.core.config import THEME_IDS
from suffer.ui.liquid import contrast as C, icons, painter as P
from suffer.ui.liquid.tokens import DEFAULT_THEME, PANEL_PAD, THEMES
from suffer.ui.liquid.painter import GlassSpec, glass


class TokenTests(unittest.TestCase):
    def test_default_palette_is_the_specified_one(self):
        p = THEMES[DEFAULT_THEME]; self.assertEqual((p.id, p.name), ("liquid_blackhole", "Liquid Black Hole"))
        self.assertEqual((p.bg0, p.bg1, p.bg2), ("#050509", "#0B0B12", "#10101A")); self.assertEqual(p.glass, (.07, .10, .15)); self.assertEqual(p.edge, (.22, .35, .55))
        self.assertEqual((p.accent, p.accent2, p.deep), ("#A78BFA", "#65BFFF", "#6D45C5")); self.assertEqual((p.text, p.text2, p.muted), ("#F5F3FF", "#AAA8BD", "#77758B"))
        self.assertEqual((p.success, p.warning, p.error), ("#55D6A0", "#FFCC70", "#FF647C"))

    def test_settings_and_theme_list_agree(self): self.assertEqual(tuple(THEMES), THEME_IDS)

    def test_contrast_formula(self):
        self.assertAlmostEqual(C.contrast((0, 0, 0), (1, 1, 1)), 21, 2); self.assertAlmostEqual(C.contrast(C.rgb("#777777"), (1, 1, 1)), 4.48, 2)
        self.assertEqual(C.over((1, 1, 1), .5, (0, 0, 0)), (.5, .5, .5))

    def test_any_video_is_dimmed_enough_for_secondary_text(self):
        for pal in THEMES.values():
            for k in (.5, .75, 1.0, 1.25, 1.5):
                limit = C.required_limit(k, pal)
                for v in (0, .1, .3, .5, .8, 1.0):
                    out = C.curve(v, limit); self.assertLessEqual(out, v + 1e-9)
                    self.assertGreaterEqual(C.contrast(C.rgb(pal.text2), C.glass_backdrop(out, 0, k, pal)), 4.49, (pal.id, k, v))
                    self.assertGreaterEqual(C.contrast(C.rgb(pal.text2), C.glass_backdrop(v, C.required_veil(v, k, pal), k, pal)), 4.49, (pal.id, k, v))

    def test_dark_video_is_not_dimmed_needlessly(self):
        self.assertEqual(C.required_veil(.1), C.VEIL_MIN); self.assertGreater(C.required_veil(.9), C.required_veil(.6)); self.assertGreater(C.curve(.1, C.required_limit()), .085)


def luma(c: QColor) -> float: return C.luminance((c.redF(), c.greenF(), c.blueF()))


class PaintingTests(GuiTest):
    def test_painted_glass_is_as_dark_as_the_readability_model_says(self):
        grey = round(C.brightest_backdrop() * 255); want = C.rgb(theme.palette.text2)
        for kind in ("panel", "bar", "card", "row"):
            w, h = 700, 120; im = QImage(w, h, QImage.Format.Format_RGB32); im.fill(QColor(grey, grey, grey)); p = QPainter(im); p.drawPixmap(0, 0, glass(w, h, 1.0, GlassSpec(kind, 18, PANEL_PAD))); p.end()
            vals = sorted(C.contrast(want, (c.redF(), c.greenF(), c.blueF())) for x in range(24, w - 24, 9) for y in range(16, h - 20, 5) for c in [im.pixelColor(x, y)])
            self.assertGreaterEqual(sum(vals) / len(vals), 4.4, kind); self.assertGreaterEqual(vals[len(vals) // 20], 3.0, kind)          # average, and 95 % of the surface

    def test_text_on_filled_buttons(self):
        for tid in THEMES:
            theme.configure(tid)
            for kind in ("primary", "launch"):
                im = QImage(200, 46, QImage.Format.Format_RGB32); im.fill(QColor(theme.palette.bg1)); p = QPainter(im); p.drawPixmap(0, 0, glass(200, 46, 1.0, GlassSpec(kind, 12, (4, 4, 4, 4)))); p.end()
                worst = min(C.contrast(C.rgb(theme.palette.text), (c.redF(), c.greenF(), c.blueF())) for x in range(50, 150, 5) for y in range(17, 31, 2) for c in [im.pixelColor(x, y)])
                self.assertGreaterEqual(worst, 4.0, (tid, kind))

    def test_every_material_and_state_paints_and_is_see_through(self):
        for kind in P.MATERIALS:
            for state in ("rest", "hover", "press", "selected", "focus"):
                im = glass(120, 60, 1.0, GlassSpec(kind, 14, (6, 6, 6, 6), state)).toImage(); alphas = {im.pixelColor(x, y).alpha() for x in range(0, 120, 6) for y in range(0, 60, 5)}
                if not (kind == "ghost" and state == "rest"): self.assertGreater(max(alphas), 0, (kind, state))
        for kind in ("panel", "card", "bar", "row", "button"): self.assertLess(glass(200, 100, 1.0, GlassSpec(kind)).toImage().pixelColor(110, 55).alpha(), 215, f"{kind} must stay translucent")

    def test_cache_is_shared_bounded_and_follows_the_theme(self):
        c = P._Cache(40_000); a = c.get((1,), lambda: P._render(50, 50, 1.0, GlassSpec())); self.assertIs(c.get((1,), None), a); self.assertEqual((c.hits, c.misses), (1, 1))
        for i in range(2, 9): c.get((i,), lambda: P._render(50, 50, 1.0, GlassSpec()))
        self.assertLessEqual(c.bytes, 40_000); self.assertEqual(len(c), 4)
        spec = GlassSpec("card"); one = glass(90, 60, 1.0, spec); self.assertIs(glass(90, 60, 1.0, spec), one)
        theme.configure("redshift"); two = glass(90, 60, 1.0, spec); self.assertIsNot(two, one); self.assertNotEqual(two.toImage(), one.toImage())
        theme.configure("redshift", 150); self.assertNotEqual(glass(90, 60, 1.0, spec).toImage(), two.toImage())

    def test_pixmaps_match_the_device_pixel_ratio(self):
        for d in (1.0, 1.25, 1.5, 2.0): pm = glass(101, 51, d, GlassSpec("card")); self.assertEqual(pm.devicePixelRatio(), d); self.assertEqual((pm.width(), pm.height()), (-(-101 * d // 1), -(-51 * d // 1)))

    def test_theme_switch_retints_labels(self):
        from suffer.ui.liquid import label
        from PySide6.QtGui import QPalette
        l = self.keep(label("x", role="accent")); theme.configure("redshift"); self.assertEqual(l.palette().color(QPalette.ColorRole.WindowText).name().upper(), THEMES["redshift"].accent)
        self.assertFalse(theme.configure("redshift"), "nothing changed"); self.assertTrue(theme.configure("nonsense")); self.assertEqual(theme.palette.id, DEFAULT_THEME)


class IconTests(GuiTest):
    def test_every_icon_draws_something(self):
        for n in icons.NAMES:
            im = icons.icon_pixmap(n, 24, QColor("white"), 1.0).toImage(); self.assertTrue(any(im.pixelColor(x, y).alpha() > 60 for x in range(24) for y in range(24)), n)

    def test_blocks_and_logo(self):
        from suffer.core.instances import LOADERS
        pics = [icons.block_pixmap(k, 32).toImage() for k in LOADERS]; self.assertEqual(len({bytes(i.constBits()) for i in pics}), len(LOADERS), "every loader has its own block")
        im = QImage(64, 64, QImage.Format.Format_ARGB32_Premultiplied); im.fill(Qt.GlobalColor.transparent); p = QPainter(im); icons.draw_logo(p, QRectF(0, 0, 64, 64)); p.end()
        self.assertGreater(im.pixelColor(32, 32).alpha(), 200); self.assertFalse(icons.app_icon().isNull())

    def test_icon_names_used_in_the_code_exist(self):
        known, calls, bad = set(icons.NAMES) | set(icons._ALIASES), 0, []
        for f in list((ROOT / "suffer").rglob("*.py")):
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if not isinstance(n, ast.Call): continue
                name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""); pos = {"LiquidGlassButton": 1, "LiquidGlassIconButton": 0, "IconTile": 0, "EmptyState": 0, "WindowButton": 0, "Stat": 0, "draw_icon": 1}.get(name)
                args = [n.args[pos]] if pos is not None and len(n.args) > pos else []; args += [k.value for k in n.keywords if k.arg in ("icon_name",)]
                for a in args:
                    for c in ast.walk(a):
                        if isinstance(c, ast.Constant) and isinstance(c.value, str) and not isinstance(a, ast.Call): calls += 1; bad += [] if c.value in known else [(f.name, n.lineno, c.value)]
        self.assertGreater(calls, 60); self.assertEqual(bad, [])


class NoOldGraphicsTests(unittest.TestCase):
    """The Cloud interface is gone, and pictures never decide how a control looks."""
    SRC = [f for d in ("ui", "pages") for f in sorted((ROOT / "suffer" / d).rglob("*.py"))] + [ROOT / "suffer" / "window.py", ROOT / "main.py"]

    def test_old_modules_and_names_are_gone(self):
        for m in ("cloud", "sky", "style"): self.assertFalse((ROOT / "suffer" / "ui" / f"{m}.py").exists(), m)
        for f in self.SRC: self.assertIsNone(re.search(r"\b(CloudButton|CloudToggle|CloudCheck|CloudSlider|CloudProgress|TileButton|SkyBackground|cloud_path|cloud-decoration|sky_loop|sky_still)\b", f.read_text(encoding="utf-8")), f.name)

    def test_no_png_artwork_and_no_graphics_effects(self):
        for f in self.SRC:
            t = f.read_text(encoding="utf-8"); self.assertNotIn("asset(", t, f.name); self.assertNotRegex(t, r"\bQGraphics\w*Effect\s*\(", f.name)
            for s in re.findall(r"""["']([^"']*\.png[^"']*)["']""", t): self.assertIn("*.png", s, f"{f.name}: {s}")           # only file-dialog filters

    def test_native_widgets_are_not_used_raw(self):
        for f in self.SRC:
            if "liquid" in f.parts: continue
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(n, ast.Call): self.assertNotIn(getattr(n.func, "id", ""), {"QPushButton", "QLineEdit", "QComboBox", "QCheckBox", "QRadioButton", "QSlider", "QProgressBar", "QScrollArea", "QMenu", "QMessageBox", "QDialog", "QPlainTextEdit", "QTextBrowser"}, f"{f.name}:{n.lineno}")


if __name__ == "__main__":
    unittest.main()
