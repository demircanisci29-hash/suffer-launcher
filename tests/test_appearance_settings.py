"""Appearance settings in the existing settings model (no Qt)."""
import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from suffer.cloud.mapping import SETTINGS_KEYS, apply_settings_doc, settings_doc
from suffer.core.config import BACKGROUND_FALLBACKS, BACKGROUND_MODES, PERFORMANCE_MODES, THEME_IDS, Settings


class AppearanceSettingsTests(unittest.TestCase):
    def setUp(self): self._d = tempfile.TemporaryDirectory(); self.f = Path(self._d.name) / "settings.json"; self.addCleanup(self._d.cleanup)
    def load(self, **data) -> Settings: self.f.write_text(json.dumps(data), encoding="utf-8"); return Settings.load(self.f)

    def test_defaults(self):
        s = Settings.load(self.f); self.assertEqual((s.theme, s.background, s.background_fallback, s.background_dir), ("liquid_blackhole", "video", "static", ""))
        self.assertEqual((s.background_interval_s, s.background_crossfade, s.mouse_glow, s.glass_intensity, s.performance_mode, s.animations), (10, True, True, 100, "quality", True))

    def test_round_trip_and_saving_to_the_file_it_came_from(self):
        s = self.load(theme="redshift", ram_mb=6144); s.background_interval_s = 25; s.background_dir = "D:/Videos/Kara Delik"; s.mouse_glow = False; s.save()
        t = Settings.load(self.f); self.assertEqual((t.theme, t.ram_mb, t.background_interval_s, t.background_dir, t.mouse_glow), ("redshift", 6144, 25, "D:/Videos/Kara Delik", False)); self.assertNotIn("_path", json.loads(self.f.read_text(encoding="utf-8")))
        other = self.f.with_name("copy.json"); t.save(other); self.assertEqual(Settings.load(other).theme, "redshift")

    def test_damaged_values_never_stop_the_launcher(self):
        s = self.load(theme="cloud", background="nonsense", background_fallback=7, background_dir=None, background_interval_s="soon", background_crossfade="yes", mouse_glow=None, glass_intensity=[], performance_mode="ultra")
        d = Settings(); self.assertEqual([getattr(s, k) for k in ("theme", "background", "background_fallback", "background_dir", "background_interval_s", "background_crossfade", "mouse_glow", "glass_intensity", "performance_mode")],
                                         [getattr(d, k) for k in ("theme", "background", "background_fallback", "background_dir", "background_interval_s", "background_crossfade", "mouse_glow", "glass_intensity", "performance_mode")])
        for raw in ("[]", "null", "{broken", '{"background_interval_s": Infinity}', '{"glass_intensity": NaN}'): self.f.write_text(raw, encoding="utf-8"); self.assertEqual(Settings.load(self.f).glass_intensity, 100)

    def test_numbers_are_limited(self):
        s = self.load(background_interval_s=0, glass_intensity=900); self.assertEqual((s.background_interval_s, s.glass_intensity), (3, 150)); s = self.load(background_interval_s=99999, glass_intensity=1); self.assertEqual((s.background_interval_s, s.glass_intensity), (600, 50))

    def test_phase_8_file_keeps_its_choices(self):
        s = self.load(background="static", animations=False, ram_mb=1024, download_max_jobs=4, log_level="DEBUG"); self.assertEqual((s.background, s.animations, s.ram_mb, s.download_max_jobs, s.log_level, s.theme), ("static", False, 1024, 4, "DEBUG", "liquid_blackhole"))

    def test_allowed_values(self): self.assertEqual(BACKGROUND_MODES, ("video", "procedural", "static")); self.assertTrue(set(BACKGROUND_FALLBACKS) < set(BACKGROUND_MODES)); self.assertIn("liquid_blackhole", THEME_IDS); self.assertEqual(PERFORMANCE_MODES, ("quality", "balanced", "low"))

    def test_device_specific_appearance_is_not_synced(self):
        s = Settings(); self.assertEqual(set(settings_doc(s)), set(SETTINGS_KEYS)); self.assertFalse({"theme", "background_dir", "performance_mode", "glass_intensity", "mouse_glow"} & set(SETTINGS_KEYS)); s.background_dir = "X"; apply_settings_doc(s, {"background": "static", "background_dir": "evil", "theme": "redshift"}); self.assertEqual((s.background, s.background_dir, s.theme), ("static", "X", "liquid_blackhole"))


if __name__ == "__main__":
    unittest.main()
