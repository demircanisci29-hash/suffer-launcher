import io, json, os, struct, sys, tempfile, threading, unittest, zipfile
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from suffer.core.instances import InstanceStore, Instance
from suffer.core import instance_ops as ops
from suffer.utils.safepath import UnsafePathError


def tree(base: Path) -> dict:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in sorted(base.rglob("*")) if p.is_file()}


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()); self.store = InstanceStore(self.root / "mc")
        self.inst = self.store.add(Instance("Original", "1.20.1", "Fabric", ram_mb=6144)); self.inst.java_path = "/usr/bin/java"; self.inst.jvm_args = "-Dx=1"
        self.d = self.store.path_for(self.inst)
        for rel, data in {"mods/a.jar": b"A", "mods/b.jar.disabled": b"B", "mod-sets/1.21.4-fabric/mods/z.jar": b"Z", "config/c.toml": b"cfg", "options.txt": b"fov:70\n",
                          "saves/World1/level.dat": b"L", "logs/latest.log": b"log", "crash-reports/crash.txt": b"crash", ".suffer_modsets.json": b"{}"}.items():
            f = self.d / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(data)


class DuplicateTests(Base):
    def test_copy_is_independent_and_skips_noise(self):
        events = []; new = ops.duplicate_instance(self.store, self.inst.id, "Copy", lambda d, t, c: events.append((d, t)))
        nd = self.store.path_for(new)
        self.assertNotEqual(new.id, self.inst.id); self.assertEqual((new.name, new.mc_version, new.loader, new.ram_mb, new.jvm_args), ("Copy", "1.20.1", "Fabric", 6144, "-Dx=1"))
        t = tree(nd); self.assertEqual(t["mods/a.jar"], b"A"); self.assertEqual(t["mod-sets/1.21.4-fabric/mods/z.jar"], b"Z"); self.assertEqual(t["saves/World1/level.dat"], b"L")
        self.assertNotIn("logs/latest.log", t); self.assertNotIn("crash-reports/crash.txt", t)
        (nd / "mods" / "a.jar").write_bytes(b"CHANGED"); self.assertEqual((self.d / "mods" / "a.jar").read_bytes(), b"A")      # independent
        self.assertEqual(events[-1][0], events[-1][1]); self.assertEqual(InstanceStore(self.root / "mc").get(new.id).name, "Copy")  # persisted

    def test_cancel_leaves_no_partial_instance(self):
        ev = threading.Event(); calls = {"n": 0}
        def prog(d, t, c):
            calls["n"] += 1
            if calls["n"] == 2: ev.set()
        with self.assertRaises(ops.Cancelled): ops.duplicate_instance(self.store, self.inst.id, "Copy", prog, ev)
        self.assertEqual(len(self.store.items), 1); self.assertEqual(sorted(p.name for p in (self.root / "mc" / "instances").iterdir()), [self.inst.id])

    def test_empty_name_rejected(self):
        with self.assertRaises(ops.InstanceOpError): ops.duplicate_instance(self.store, self.inst.id, "  ")


class ExportImportTests(Base):
    def test_roundtrip_excludes_saves_logs_and_machine_paths(self):
        z = ops.export_instance(self.store, self.inst.id, self.root / "x.zip")
        names = zipfile.ZipFile(z).namelist(); self.assertIn(ops.MANIFEST, names); self.assertIn("files/mods/a.jar", names)
        self.assertFalse(any("saves" in n or "logs" in n or "crash" in n for n in names))
        self.assertNotIn("/usr/bin/java", zipfile.ZipFile(z).read(ops.MANIFEST).decode())
        new = ops.import_instance(self.store, z, "Imported"); nd = self.store.path_for(new)
        self.assertEqual((new.name, new.mc_version, new.loader, new.ram_mb, new.java_path), ("Imported", "1.20.1", "Fabric", 6144, ""))
        self.assertEqual(tree(nd)["mods/a.jar"], b"A"); self.assertEqual(tree(nd)["mod-sets/1.21.4-fabric/mods/z.jar"], b"Z"); self.assertTrue((nd / "saves").is_dir())

    def test_export_can_include_saves(self):
        z = ops.export_instance(self.store, self.inst.id, self.root / "x.zip", include=ops.DEFAULT_EXPORT + ("saves",))
        self.assertIn("files/saves/World1/level.dat", zipfile.ZipFile(z).namelist())

    _n = 0

    def _zip(self, entries: dict, manifest=None, symlink=None) -> Path:
        ExportImportTests._n += 1
        p = self.root / f"bad{ExportImportTests._n}.zip"
        with zipfile.ZipFile(p, "w") as z:
            if manifest is not None: z.writestr(ops.MANIFEST, json.dumps(manifest) if not isinstance(manifest, str) else manifest)
            for n, d in entries.items(): z.writestr(n, d)
            if symlink:
                zi = zipfile.ZipInfo(symlink); zi.external_attr = (0o120777 << 16); z.writestr(zi, "/etc/passwd")
        return p

    def test_rejects_hostile_or_broken_archives_without_leaving_files(self):
        good = {"format": 1, "name": "X", "mc_version": "1.20.1", "loader": "Fabric"}
        cases = [(self._zip({}, None), ops.InstanceOpError), (self._zip({}, "{not json"), ops.InstanceOpError), (self._zip({}, {**good, "format": 99}), ops.InstanceOpError),
                 (self._zip({}, {"format": 1, "name": "X"}), ops.InstanceOpError),
                 (self._zip({"files/../../evil.txt": b"x"}, good), ops.InstanceOpError), (self._zip({"files/ok.txt": b"1"}, good, symlink="files/link"), ops.InstanceOpError)]
        for path, exc in cases:
            before = set((self.root / "mc" / "instances").iterdir())
            with self.assertRaises(exc): ops.import_instance(self.store, path)
            self.assertEqual(set((self.root / "mc" / "instances").iterdir()), before)          # nothing left behind
        self.assertEqual(len(self.store.items), 1); self.assertFalse((self.root / "evil.txt").exists())
        with self.assertRaises(ops.InstanceOpError): ops.import_instance(self.store, self.root / "nope.zip")

    def test_unknown_loader_becomes_vanilla(self):
        p = self._zip({"files/mods/a.jar": b"1"}, {"format": 1, "name": "X", "mc_version": "1.20.1", "loader": "Totally"}); self.assertEqual(ops.import_instance(self.store, p).loader, "Vanilla")

    def test_export_cancel_removes_partial_file(self):
        ev = threading.Event(); ev.set()
        with self.assertRaises(ops.Cancelled): ops.export_instance(self.store, self.inst.id, self.root / "x.zip", cancel=ev)
        self.assertEqual([p.name for p in self.root.glob("x.zip*")], [])


class BackupTests(Base):
    def test_backup_restore_reverts_everything_including_version(self):
        b = ops.backup_instance(self.store, self.inst.id, "before update!"); self.assertTrue(b.name.endswith("before_update.zip"))
        info = ops.list_backups(self.store, self.inst.id)[0]; self.assertEqual((info.mc_version, info.loader, info.label), ("1.20.1", "Fabric", "before update!"))
        (self.d / "mods" / "a.jar").write_bytes(b"BROKEN"); (self.d / "mods" / "new.jar").write_bytes(b"N"); (self.d / "saves" / "World1" / "level.dat").unlink()
        self.store.change_version(self.inst.id, "1.21.4", "Fabric")
        ops.restore_backup(self.store, self.inst.id, b)
        t = tree(self.d); self.assertEqual(t["mods/a.jar"], b"A"); self.assertNotIn("mods/new.jar", t); self.assertEqual(t["saves/World1/level.dat"], b"L")
        self.assertEqual(InstanceStore(self.root / "mc").get(self.inst.id).mc_version, "1.20.1"); self.assertEqual(self.inst.name, "Original")
        self.assertEqual([p.name for p in (self.root / "mc" / "instances").iterdir()], [self.inst.id])        # no temp/pre-restore leftovers

    def test_failed_restore_keeps_original_files(self):
        b = ops.backup_instance(self.store, self.inst.id); (self.d / "mods" / "a.jar").write_bytes(b"MY-LATEST-WORK")
        real, n = os.replace, {"c": 0}
        def flaky(a, b_):
            n["c"] += 1
            if n["c"] == 2: raise PermissionError("locked")                  # 1st: cur->old, 2nd: tmp->cur
            return real(a, b_)
        with mock.patch("os.replace", flaky), self.assertRaises(ops.InstanceOpError): ops.restore_backup(self.store, self.inst.id, b)
        self.assertEqual((self.d / "mods" / "a.jar").read_bytes(), b"MY-LATEST-WORK")

    def test_corrupt_backup_is_rejected_before_touching_files(self):
        bad = self.root / "bad.zip"; bad.write_bytes(b"not a zip")
        with self.assertRaises(ops.InstanceOpError): ops.restore_backup(self.store, self.inst.id, bad)
        self.assertEqual((self.d / "mods" / "a.jar").read_bytes(), b"A")

    def test_list_and_delete(self):
        a = ops.backup_instance(self.store, self.inst.id); b = ops.backup_instance(self.store, self.inst.id, "second")
        (self.store.backups_dir / self.inst.id / "junk.zip").write_bytes(b"x")
        self.assertEqual(len(ops.list_backups(self.store, self.inst.id)), 2); ops.delete_backup(a); self.assertEqual(len(ops.list_backups(self.store, self.inst.id)), 1)


def png(w=64, h=64) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + b"\x08\x06\x00\x00\x00" + b"\x00" * 20


class IconTests(Base):
    def test_set_and_clear_icon(self):
        img = self.root / "a.png"; img.write_bytes(png()); inst = ops.set_custom_icon(self.store, self.inst.id, img)
        self.assertEqual(inst.custom_icon, "icon.png"); self.assertTrue(self.store.icon_path(inst).is_file())
        jpg = self.root / "b.jpg"; jpg.write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 50); ops.set_custom_icon(self.store, self.inst.id, jpg)
        self.assertEqual(self.inst.custom_icon, "icon.jpg"); self.assertFalse((self.d / "icon.png").exists())        # old artwork replaced
        ops.clear_custom_icon(self.store, self.inst.id); self.assertEqual(self.inst.custom_icon, ""); self.assertIsNone(self.store.icon_path(self.inst))

    def test_rejects_non_images_and_oversized(self):
        for name, data in (("x.svg", b"<svg onload=alert(1)>"), ("x.png", b"not an image"), ("big.png", png() + b"0" * (3 * 1024 * 1024)), ("huge.png", png(5000, 5000))):
            p = self.root / name; p.write_bytes(data)
            with self.assertRaises(ops.InstanceOpError): ops.set_custom_icon(self.store, self.inst.id, p)
        self.assertEqual(self.inst.custom_icon, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
