import hashlib, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from suffer.core.modsets import ModSetManager, modset_key, ModSetError, norm
from suffer.core.instances import Instance


def snapshot(base: Path) -> dict:
    """Every jar anywhere under the instance -> content hash, keyed by (relative path)."""
    return {str(p.relative_to(base)): hashlib.sha1(p.read_bytes()).hexdigest() for p in base.rglob("*") if p.is_file() and ".jar" in p.name}


def all_contents(base: Path) -> list:
    """Multiset of jar contents regardless of where they are - proves nothing was lost."""
    return sorted(hashlib.sha1(p.read_bytes()).hexdigest() for p in base.rglob("*") if p.is_file() and ".jar" in p.name)


class ModSetTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp()); self.live = self.base / "mods"; self.live.mkdir()
        self.m = ModSetManager(self.base)

    def put(self, name, data=None, where=None):
        d = where or self.live; d.mkdir(parents=True, exist_ok=True); (d / name).write_bytes(data or name.encode()); return d / name

    def names(self, d=None): return sorted(p.name for p in (d or self.live).iterdir() if p.is_file())

    def test_key_sanitising_and_instance_property(self):
        self.assertEqual(modset_key("1.20.1", "Fabric"), "1.20.1-fabric"); self.assertEqual(modset_key("1.21 Pre/1", "Neo Forge"), "1.21_pre_1-neo_forge")
        self.assertEqual(Instance("x", "1.21.4", "NeoForge").modset_key, "1.21.4-neoforge")

    def test_legacy_live_files_are_adopted_by_current_set_without_moving(self):
        self.put("a.jar"); self.put("b.jar")
        r = self.m.activate("1.20.1-fabric")
        self.assertEqual(self.names(), ["a.jar", "b.jar"]); self.assertEqual((r.stashed, r.restored), (0, 0)); self.assertEqual(self.m.active_key(), "1.20.1-fabric")

    def test_switch_back_and_forth_preserves_everything(self):
        self.put("a.jar"); self.put("b.jar"); self.m.activate("1.20.1-fabric")
        before = all_contents(self.base)
        r = self.m.activate("1.21.4-fabric")
        self.assertEqual(self.names(), []); self.assertEqual(r.stashed, 2)                       # new version starts clean
        self.assertEqual(self.names(self.base / "mod-sets/1.20.1-fabric/mods"), ["a.jar", "b.jar"])
        self.put("c.jar"); self.put("d.jar")                                                      # user installs mods for 1.21.4
        self.m.activate("1.20.1-fabric")
        self.assertEqual(self.names(), ["a.jar", "b.jar"]); self.assertEqual(self.names(self.base / "mod-sets/1.21.4-fabric/mods"), ["c.jar", "d.jar"])
        self.m.activate("1.21.4-fabric"); self.assertEqual(self.names(), ["c.jar", "d.jar"])
        self.assertEqual(len(all_contents(self.base)), 4); self.assertTrue(set(before) <= set(all_contents(self.base)))

    def test_activate_is_idempotent(self):
        self.put("a.jar"); self.m.activate("k"); snap = snapshot(self.base)
        r = self.m.activate("k"); self.assertFalse(r.changed); self.assertEqual(snapshot(self.base), snap)

    def test_dependencies_have_their_own_folder_and_come_back_into_live(self):
        self.put("mod.jar"); self.put("fabric-api.jar"); self.m.activate("k1"); self.m.set_dependency("fabric-api.jar", True)
        self.m.activate("k2")
        self.assertEqual(self.names(self.base / "mod-sets/k1/mods"), ["mod.jar"]); self.assertEqual(self.names(self.base / "mod-sets/k1/dependencies"), ["fabric-api.jar"])
        self.m.activate("k1"); self.assertEqual(self.names(), ["fabric-api.jar", "mod.jar"]); self.assertEqual(self.m.dependencies(), {"fabric-api.jar"})

    def test_disable_toggle_in_live_folder_survives_switching(self):
        self.put("a.jar"); self.m.activate("k1"); (self.live / "a.jar").rename(self.live / "a.jar.disabled"); self.m.activate("k2"); self.m.activate("k1")
        self.assertEqual(self.names(), ["a.jar.disabled"])

    def test_dependency_flag_survives_disable_toggle(self):
        self.put("lib.jar"); self.m.activate("k1"); self.m.set_dependency("lib.jar", True)
        (self.live / "lib.jar").rename(self.live / "lib.jar.disabled"); self.m.activate("k2")
        self.assertEqual(self.names(self.base / "mod-sets/k1/dependencies"), ["lib.jar.disabled"])

    def test_user_dropped_and_deleted_files_follow_the_active_set(self):
        self.put("a.jar"); self.put("old.jar"); self.m.activate("k1"); (self.live / "old.jar").unlink(); self.put("new.jar")
        self.m.activate("k2"); self.assertEqual(self.names(self.base / "mod-sets/k1/mods"), ["a.jar", "new.jar"])

    def test_same_name_different_content_never_overwrites(self):
        self.put("x.jar", b"one"); self.m.activate("k1"); self.m.activate("k2")
        self.put("x.jar", b"two")                                              # live x.jar belongs to k2
        self.m.activate("k1"); self.m.activate("k2")                           # k2 stored then restored again
        self.put("x.jar", b"stray", self.base / "mod-sets/k2/mods")            # a different x.jar appears in k2's store (e.g. restored backup)
        r = self.m.activate("k1")                                              # stashing live x.jar(two) must not overwrite it
        self.assertEqual(len(r.conflicts), 1)
        self.assertEqual(sorted(all_contents(self.base)), sorted(hashlib.sha1(d).hexdigest() for d in (b"one", b"two", b"stray")))
        self.assertTrue(any(".dup1.jar.disabled" in n for n in self.names(self.base / "mod-sets/k2/mods")))

    def test_identical_duplicate_is_dropped_not_duplicated(self):
        self.put("x.jar", b"same"); self.m.activate("k1"); self.m.activate("k2")
        self.put("x.jar", b"same", self.base / "mod-sets/k2/mods"); self.put("x.jar", b"same")   # k2: live copy + stored copy
        self.m.activate("k2")
        self.assertEqual(self.names(), ["x.jar"]); self.assertEqual(self.names(self.base / "mod-sets/k2/mods") if (self.base / "mod-sets/k2/mods").exists() else [], [])
        self.assertEqual(self.names(self.base / "mod-sets/k1/mods"), ["x.jar"])                 # k1's own copy is untouched

    def test_non_jar_files_and_subfolders_untouched(self):
        self.put("a.jar"); (self.live / "README.txt").write_text("hi"); (self.live / "1.20.1").mkdir(); (self.live / "1.20.1" / "inner.jar").write_bytes(b"i")
        self.m.activate("k1"); self.m.activate("k2")
        self.assertTrue((self.live / "README.txt").exists()); self.assertTrue((self.live / "1.20.1" / "inner.jar").exists())

    def test_corrupt_manifest_loses_nothing(self):
        self.put("a.jar"); self.m.activate("k1"); self.m.manifest.write_text("{garbage"); r = self.m.activate("k2")
        self.assertEqual(len(all_contents(self.base)), 1); self.assertEqual(self.m.active_key(), "k2")

    def test_interruption_mid_switch_loses_nothing_and_rerun_finishes(self):
        for n in "abcde": self.put(f"{n}.jar")
        self.m.activate("k1"); self.m.activate("k2")
        for n in "vwxyz": self.put(f"{n}.jar")
        self.m.activate("k1")                                                  # k1 live (a..e), k2 stored (v..z)
        real, calls = os.replace, {"n": 0}

        def flaky(src, dst):
            calls["n"] += 1
            if calls["n"] == 3: raise OSError("simulated crash / locked file")
            return real(src, dst)
        with mock.patch("os.replace", flaky), self.assertRaises(ModSetError):
            self.m.activate("k2")
        self.assertEqual(len(all_contents(self.base)), 10)                     # nothing lost mid-way
        self.m.activate("k2")                                                  # re-run completes
        self.assertEqual(self.names(), [f"{n}.jar" for n in "vwxyz"]); self.assertEqual(self.names(self.base / "mod-sets/k1/mods"), [f"{n}.jar" for n in "abcde"])
        self.assertEqual(len(all_contents(self.base)), 10)

    def test_list_sets_counts(self):
        self.put("a.jar"); self.put("lib.jar"); self.m.activate("k1"); self.m.set_dependency("lib.jar", True); self.m.activate("k2"); self.put("z.jar")
        sets = {s.key: s for s in self.m.list_sets()}
        self.assertEqual((sets["k1"].mods, sets["k1"].deps, sets["k1"].active), (1, 1, False))
        self.assertEqual((sets["k2"].mods, sets["k2"].deps, sets["k2"].active), (1, 0, True))
        self.assertEqual(self.m.list_sets()[0].key, "k2")                      # active first


if __name__ == "__main__":
    unittest.main(verbosity=2)


from suffer.core.instances import InstanceStore


class StoreVersionChangeTests(unittest.TestCase):
    def test_legacy_instance_keeps_mods_for_old_version_when_changing(self):
        root = Path(tempfile.mkdtemp()); st = InstanceStore(root)
        inst = st.add(Instance("Old", "1.20.1", "Fabric")); d = st.path_for(inst)
        (d / "mods" / "old-mod.jar").write_bytes(b"o")                          # 0.3.0 style: just files in mods/, no manifest
        st.change_version(inst.id, "1.21.4", "Fabric")
        self.assertEqual(os.listdir(d / "mods"), [])                           # new version starts clean
        self.assertTrue((d / "mod-sets/1.20.1-fabric/mods/old-mod.jar").is_file())   # and the old mods were filed under the OLD version
        (d / "mods" / "new.jar").write_bytes(b"n")
        st.change_version(inst.id, "1.20.1", "Fabric")
        self.assertEqual(os.listdir(d / "mods"), ["old-mod.jar"]); self.assertEqual(InstanceStore(root).get(inst.id).mc_version, "1.20.1")
        st.change_version(inst.id, "1.21.4", "Fabric"); self.assertEqual(os.listdir(d / "mods"), ["new.jar"])

    def test_loader_change_is_a_different_set_too(self):
        st = InstanceStore(Path(tempfile.mkdtemp())); inst = st.add(Instance("X", "1.20.1", "Fabric")); d = st.path_for(inst)
        (d / "mods" / "fab.jar").write_bytes(b"f"); st.change_version(inst.id, "1.20.1", "Forge")
        self.assertEqual(os.listdir(d / "mods"), []); self.assertTrue((d / "mod-sets/1.20.1-fabric/mods/fab.jar").exists())

    def test_failure_rolls_back_the_instance(self):
        st = InstanceStore(Path(tempfile.mkdtemp())); inst = st.add(Instance("X", "1.20.1", "Fabric")); d = st.path_for(inst)
        (d / "mods" / "a.jar").write_bytes(b"a")
        real = os.replace; n = {"c": 0}

        def flaky(a, b):
            n["c"] += 1
            if n["c"] >= 3: raise PermissionError("file in use")                # e.g. jar locked by a running game on Windows
            return real(a, b)
        with mock.patch("os.replace", flaky), self.assertRaises(ModSetError):
            st.change_version(inst.id, "1.21.4", "Fabric")
        self.assertEqual((inst.mc_version, inst.loader), ("1.20.1", "Fabric"))   # unchanged
        self.assertEqual(len(all_contents(d)), 1)                                # no mod lost
