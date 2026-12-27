"""0.3.0 user data must keep loading unchanged in 0.4.x."""
import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from suffer.core.config import Settings
from suffer.core.instances import InstanceStore, Instance

V030_SETTINGS = {"game_dir": "/tmp/x", "java_path": "", "ram_mb": 6144, "background": "procedural", "animations": False, "last_instance": "abc12345"}
V030_INSTANCES = [{"name": "Old world", "mc_version": "1.20.1", "loader": "Forge", "ram_mb": 0, "id": "abc12345",
                   "created": "2026-09-01T10:00:00", "last_played": "2026-10-01T12:00:00"}]


class MigrationTests(unittest.TestCase):
    def test_030_settings_load_with_new_defaults(self):
        t = Path(tempfile.mkdtemp()); (t / "s.json").write_text(json.dumps(V030_SETTINGS))
        s = Settings.load(t / "s.json")
        self.assertEqual((s.ram_mb, s.background, s.animations, s.last_instance), (6144, "procedural", False, "abc12345"))
        self.assertEqual((s.ram_min_mb, s.jvm_args, s.download_limit_kbps, s.log_level), (0, "", 0, "INFO"))

    def test_030_instances_load_and_roundtrip(self):
        t = Path(tempfile.mkdtemp()); (t / "suffer_instances.json").write_text(json.dumps(V030_INSTANCES))
        st = InstanceStore(t); i = st.get("abc12345")
        self.assertEqual((i.name, i.mc_version, i.loader, i.last_played), ("Old world", "1.20.1", "Forge", "2026-10-01T12:00:00"))
        self.assertEqual((i.java_path, i.jvm_args, i.loader_version, i.schema_version), ("", "", "", 2))
        st.save(); self.assertEqual(InstanceStore(t).get("abc12345").name, "Old world")

    def test_unknown_future_keys_and_corrupt_files_are_tolerated(self):
        t = Path(tempfile.mkdtemp()); (t / "s.json").write_text(json.dumps({**V030_SETTINGS, "from_the_future": 1, "background": "nonsense"}))
        self.assertEqual(Settings.load(t / "s.json").background, "video")
        (t / "bad.json").write_text("{not json"); self.assertEqual(Settings.load(t / "bad.json").ram_mb, 4096)
        (t / "suffer_instances.json").write_text("garbage"); self.assertEqual(InstanceStore(t).items, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
