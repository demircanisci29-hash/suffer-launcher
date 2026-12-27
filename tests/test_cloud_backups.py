import hashlib, io, json, os, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloud_helpers import CloudServer, PW
from test_cloud_sync import Device
from suffer.cloud import backups as bk
from suffer.cloud.client import CloudError
from suffer.core.instances import Instance


def tree(base: Path) -> dict:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in sorted(base.rglob("*")) if p.is_file()}


def make_instance(dev: Device) -> tuple:
    inst = dev.add("Source", "1.20.1", "Fabric"); d = dev.store.path_for(inst)
    files = {"config/sodium.toml": b"cfg", "config/sub/deep.json": b"{}", "options.txt": b"fov:70\n", "servers.dat": b"srv", "saves/World1/level.dat": b"L1", "saves/World1/region/r.0.0.mca": b"R" * 500,
             "saves/World2/level.dat": b"L2", "mods/x.jar": b"JAR", "logs/latest.log": b"log", ".suffer_modsets.json": b"{}", "mods-registry.json": b"{}", "crash-reports/c.txt": b"crash", "accounts.json": b"SECRET"}
    for rel, data in files.items():
        f = d / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(data)
    return inst, d


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.srv = CloudServer(); self.dev = Device(self.srv.url); self.dev.sign_in(register=True); self.inst, self.d = make_instance(self.dev); self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self): self.srv.close()

    def names(self, z): return sorted(n for n in zipfile.ZipFile(z).namelist() if n != bk.MANIFEST)

    def test_archive_contains_only_allowed_files(self):
        z = bk.make_archive(self.d, "Source", "1.20.1", "Fabric", "full", ["World1"], self.tmp / "b.zip")
        self.assertEqual(self.names(z), sorted(["files/config/sodium.toml", "files/config/sub/deep.json", "files/options.txt", "files/servers.dat", "files/saves/World1/level.dat", "files/saves/World1/region/r.0.0.mca"]))
        z2 = bk.make_archive(self.d, "Source", "1.20.1", "Fabric", "config", [], self.tmp / "c.zip"); self.assertFalse(any("saves" in n for n in self.names(z2)))
        z3 = bk.make_archive(self.d, "Source", "1.20.1", "Fabric", "world", ["World2"], self.tmp / "w.zip"); self.assertEqual(self.names(z3), ["files/saves/World2/level.dat"])
        blob = b"".join(zipfile.ZipFile(z).read(n) for n in zipfile.ZipFile(z).namelist()); self.assertNotIn(b"SECRET", blob); self.assertNotIn(b"JAR", blob)      # no mods, no account data

    def test_selection_errors_are_readable(self):
        for kind, worlds, text in (("world", [], "nothing to back up"), ("hack", [], "Unknown backup type"), ("world", ["../x"], "Invalid world name"), ("world", ["Missing"], "nothing to back up")):
            with self.assertRaises(bk.BackupError) as cm: bk.make_archive(self.d, "S", "1", "Fabric", kind, worlds, self.tmp / "z.zip")
            self.assertIn(text, str(cm.exception))
        with self.assertRaises(bk.BackupError) as cm: bk.make_archive(self.d, "S", "1", "Fabric", "full", ["World1"], self.tmp / "z.zip", max_bytes=100)
        self.assertIn("accepts at most", str(cm.exception)); self.assertEqual(list(self.tmp.glob("z.zip*")), [])
        self.assertEqual(bk.list_worlds(self.d), ["World1", "World2"])

    def test_upload_list_restore_roundtrip_with_undo_folder(self):
        prog = []; bid = self.dev.mgr.create_backup(self.inst, self.d, "full", ["World1"], "before update", progress=lambda p, t: prog.append(p))
        self.assertEqual(prog[-1], 100) if prog else None; lst = self.dev.mgr.list_backups(); self.assertEqual([(b["id"], b["name"], b["kind"]) for b in lst], [(bid, "before update", "full")]); self.assertEqual(lst[0]["meta"]["worlds"], ["World1"])
        other = Device(self.srv.url); other.sign_in(); inst2 = other.add("Target", "1.20.1", "Fabric"); d2 = other.store.path_for(inst2)
        (d2 / "config").mkdir(); (d2 / "config" / "old.toml").write_bytes(b"OLD"); (d2 / "options.txt").write_bytes(b"old options"); (d2 / "mods").mkdir(exist_ok=True); (d2 / "mods" / "keep.jar").write_bytes(b"KEEP")
        undo = other.mgr.restore_backup(lst[0], d2); t = tree(d2)
        self.assertEqual(t["config/sodium.toml"], b"cfg"); self.assertEqual(t["options.txt"], b"fov:70\n"); self.assertEqual(t["saves/World1/region/r.0.0.mca"], b"R" * 500); self.assertNotIn("saves/World2/level.dat", t)
        self.assertEqual(t["mods/keep.jar"], b"KEEP")                                                      # mods are never touched by a restore
        self.assertNotIn("config/old.toml", t); self.assertEqual((undo / "config" / "old.toml").read_bytes(), b"OLD"); self.assertEqual((undo / "options.txt").read_bytes(), b"old options")   # replaced files are kept
        self.assertFalse((d2 / ".cloud-restore-tmp").exists())

    def test_tampered_blob_is_detected_and_discarded(self):
        self.dev.mgr.create_backup(self.inst, self.d, "config", [], "c"); b = self.dev.mgr.list_backups()[0]
        blob = next(p for p in (self.srv.data_dir / "blobs").rglob("*") if p.is_file()); blob.write_bytes(blob.read_bytes()[:-1] + b"X")            # server-side corruption
        with self.assertRaises(CloudError) as cm: self.dev.mgr.restore_backup(b, self.d)
        self.assertIn("corrupted", str(cm.exception)); self.assertEqual(tree(self.d)["options.txt"], b"fov:70\n")

    def _hostile(self, entries, kind="config", symlink=None):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr(bk.MANIFEST, json.dumps({"format": 1, "kind": kind}))
            for n, data in entries.items(): z.writestr(n, data)
            if symlink:
                zi = zipfile.ZipInfo(symlink); zi.external_attr = 0o120777 << 16; z.writestr(zi, "/etc/passwd")
        p = self.tmp / "hostile.zip"; p.write_bytes(buf.getvalue()); c = self.dev.mgr.client(); sha = c.put_blob(p); c.create_backup("evil", self.inst.id, kind, sha, {})
        return next(b for b in c.list_backups() if b["name"] == "evil")

    def test_hostile_backup_archives_are_rejected_and_change_nothing(self):
        before = tree(self.d)
        for entries, sym in (({"files/../../evil.txt": b"x"}, None), ({"files/mods/x.jar": b"JAR2"}, None), ({"files/config/ok.toml": b"1", "files/accounts.json": b"x"}, None), ({"files/saves/../../x": b"x"}, None),
                             ({"files/options.txt": b"1"}, "files/config/link"), ({"files/saves/OnlyName": b"x"}, None), ({"evil.txt": b"x"}, None)):
            b = self._hostile(entries, symlink=sym) if sym else self._hostile(entries)
            if entries == {"evil.txt": b"x"}:                                   # not under files/: ignored entirely -> nothing extracted, nothing replaced
                bk.restore_archive(self.tmp / "hostile.zip", self.d); self.assertEqual(tree(self.d), before); continue
            with self.assertRaises(bk.BackupError, msg=entries): self.dev.mgr.restore_backup(b, self.d)
            self.assertEqual(tree(self.d), before); self.assertFalse((self.d / ".cloud-restore-tmp").exists())
        self.assertFalse((self.tmp / "evil.txt").exists()); self.assertFalse((self.d.parent / "evil.txt").exists())

    def test_not_a_backup_and_incompatible_format(self):
        p = self.tmp / "x.zip"; p.write_bytes(b"not a zip")
        with self.assertRaises(bk.BackupError): bk.restore_archive(p, self.d)
        with zipfile.ZipFile(p, "w") as z: z.writestr("random.txt", "x")
        with self.assertRaises(bk.BackupError): bk.restore_archive(p, self.d)
        with zipfile.ZipFile(p, "w") as z: z.writestr(bk.MANIFEST, json.dumps({"format": 99}))
        with self.assertRaises(bk.BackupError): bk.restore_archive(p, self.d)

    def test_failed_swap_puts_originals_back(self):
        z = bk.make_archive(self.d, "S", "1", "Fabric", "config", [], self.tmp / "b.zip"); before = tree(self.d); real, n = os.replace, {"c": 0}
        def flaky(a, b):
            n["c"] += 1
            if n["c"] == 4: raise PermissionError("locked")                  # fail part-way through the swap
            return real(a, b)
        with mock.patch("os.replace", flaky), self.assertRaises(bk.BackupError): bk.restore_archive(z, self.d)
        self.assertEqual(tree(self.d), before)

    def test_quota_and_delete_free_space(self):
        with CloudServer(quota_bytes=3000) as s:
            d = Device(s.url); d.sign_in(register=True); inst, idir = make_instance(d); (idir / "saves" / "World1" / "big.bin").write_bytes(os.urandom(5000))
            with self.assertRaises(CloudError) as cm: d.mgr.create_backup(inst, idir, "world", ["World1"], "big")
            self.assertIn("full", str(cm.exception).lower())
            bid = d.mgr.create_backup(inst, idir, "config", [], "small"); used = d.mgr.account()["used_bytes"]; self.assertGreater(used, 0)
            d.mgr.delete_backup(bid); self.assertEqual(d.mgr.account()["used_bytes"], 0); self.assertEqual(d.mgr.list_backups(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
