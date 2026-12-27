import datetime as dt, gzip, io, json, os, struct, sys, tempfile, threading, unittest, zipfile
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from suffer.worlds import manager as wm
from suffer.worlds.nbt import NBTError, parse, read_gzip_nbt, MAX_UNCOMPRESSED
from suffer.screens import manager as sm


class L(int): pass
class B(int): pass


def enc(v):
    if isinstance(v, str): b = v.encode(); return 8, struct.pack(">H", len(b)) + b
    if isinstance(v, B): return 1, struct.pack(">b", v)
    if isinstance(v, L): return 4, struct.pack(">q", v)
    if isinstance(v, int): return 3, struct.pack(">i", v)
    if isinstance(v, dict): return 10, comp(v)
    if isinstance(v, list): t = enc(v[0])[0] if v else 1; return 9, struct.pack(">bi", t, len(v)) + b"".join(enc(x)[1] for x in v)
    raise TypeError(v)


def comp(d):
    out = b""
    for k, v in d.items():
        t, p = enc(v); kb = k.encode(); out += struct.pack(">b", t) + struct.pack(">H", len(kb)) + kb + p
    return out + b"\x00"


def nbt_bytes(root: dict) -> bytes: return struct.pack(">b", 10) + struct.pack(">H", 0) + comp(root)


def level_dat(name="My World", version="1.20.1", mode=1, hardcore=0, last=1_700_000_000_000) -> bytes:
    return gzip.compress(nbt_bytes({"Data": {"LevelName": name, "Version": {"Name": version, "Id": 3465}, "GameType": mode, "hardcore": B(hardcore), "LastPlayed": L(last), "DayTime": L(5)}}))


def make_world(inst: Path, folder="World1", **kw) -> Path:
    w = inst / "saves" / folder; (w / "region").mkdir(parents=True, exist_ok=True)
    (w / "level.dat").write_bytes(level_dat(**kw)); (w / "region" / "r.0.0.mca").write_bytes(b"R" * 300); (w / "session.lock").write_bytes(b"lock"); (w / "icon.png").write_bytes(b"\x89PNG")
    return w


def tree(base: Path) -> dict: return {p.relative_to(base).as_posix(): p.read_bytes() for p in sorted(base.rglob("*")) if p.is_file()}


class NBTTests(unittest.TestCase):
    def test_parse_level_dat(self):
        d = read_gzip_nbt(self._file(level_dat("Äpfel 🌍", "1.21.4", 0, 1)))["Data"]
        self.assertEqual((d["LevelName"], d["Version"]["Name"], d["GameType"], d["hardcore"], d["LastPlayed"]), ("Äpfel 🌍", "1.21.4", 0, 1, 1_700_000_000_000))

    def _file(self, data: bytes) -> Path:
        p = Path(tempfile.mkdtemp()) / "level.dat"; p.write_bytes(data); return p

    def test_hostile_and_broken_data_raise_nbt_error_only(self):
        deep = b"".join(struct.pack(">b", 10) + struct.pack(">H", 1) + b"a" for _ in range(200))                 # 200 nested compounds
        bad = {"truncated": nbt_bytes({"a": "x" * 50})[:-8], "deep": struct.pack(">bH", 10, 0) + deep, "not_compound": b"\x08\x00\x00", "empty": b"",
               "huge_list": struct.pack(">bH", 10, 0) + struct.pack(">b", 9) + struct.pack(">H", 1) + b"l" + struct.pack(">bi", 1, 2_000_000_000),
               "neg_len": struct.pack(">bH", 10, 0) + struct.pack(">b", 7) + struct.pack(">H", 1) + b"b" + struct.pack(">i", -5), "bad_tag": struct.pack(">bH", 10, 0) + b"\x63\x00\x01a"}
        for name, data in bad.items():
            with self.assertRaises(NBTError, msg=name): parse(data)
        with self.assertRaises(NBTError): read_gzip_nbt(self._file(b"not gzip"))
        with self.assertRaises(NBTError): read_gzip_nbt(self._file(gzip.compress(b"\x00" * (MAX_UNCOMPRESSED + 10))))                      # decompression bomb


class WorldListTests(unittest.TestCase):
    def setUp(self): self.inst = Path(tempfile.mkdtemp())

    def test_info_fields_and_ordering(self):
        make_world(self.inst, "old", name="Old", version="1.19.4", mode=0, last=1_600_000_000_000); make_world(self.inst, "new", name="Fresh", version="1.21.4", mode=1, hardcore=1, last=1_700_000_000_000)
        ws = wm.list_worlds(self.inst); self.assertEqual([w.folder for w in ws], ["new", "old"])
        w = ws[0]; self.assertEqual((w.name, w.version, w.game_mode, w.hardcore, w.readable), ("Fresh", "1.21.4", "Creative", True, True))
        self.assertEqual(w.last_played, dt.datetime.fromtimestamp(1_700_000_000)); self.assertTrue(w.icon.name == "icon.png"); self.assertEqual(ws[1].game_mode, "Survival")

    def test_unreadable_and_non_worlds(self):
        w = make_world(self.inst, "broken"); (w / "level.dat").write_bytes(b"garbage"); (self.inst / "saves" / "notaworld").mkdir(); (self.inst / "saves" / "file.txt").write_text("x")
        real = make_world(self.inst, "real"); os.symlink(real, self.inst / "saves" / "link")
        ws = {x.folder: x for x in wm.list_worlds(self.inst)}; self.assertEqual(set(ws), {"broken", "real"}); self.assertFalse(ws["broken"].readable); self.assertEqual(ws["broken"].name, "broken")
        self.assertEqual(wm.list_worlds(self.tmp()), []); self.assertEqual(wm.folder_size(real), len(level_dat()) + 300 + 4 + 4)

    def tmp(self): return Path(tempfile.mkdtemp())

    def test_names(self):
        self.assertEqual(wm.clean_name('a<b>:c"/d\\e|f?g*'), "a_b__c__d_e_f_g_"); self.assertEqual(wm.clean_name("  ..  "), "World"); self.assertEqual(len(wm.clean_name("x" * 500)), 100)
        (self.inst / "saves" / "W").mkdir(parents=True); (self.inst / "saves" / "W (2)").mkdir(); self.assertEqual(wm.unique_folder(self.inst / "saves", "W"), "W (3)")


class BackupTests(unittest.TestCase):
    def setUp(self): self.inst = Path(tempfile.mkdtemp()); self.bk = Path(tempfile.mkdtemp()); self.w = make_world(self.inst, "World1", name="Mine")

    def test_backup_restore_roundtrip_with_undo(self):
        z = wm.backup_world(self.inst, "World1", self.bk, "before the dragon!"); self.assertTrue(z.name.endswith("before_the_dragon.zip")); self.assertNotIn("session.lock", zipfile.ZipFile(z).read(wm.BACKUP_META).decode() + str(zipfile.ZipFile(z).namelist()))
        b = wm.list_world_backups(self.bk, "World1")[0]; self.assertEqual((b.label, b.level_name), ("before the dragon!", "Mine"))
        (self.w / "region" / "r.0.0.mca").write_bytes(b"CORRUPTED"); (self.w / "new.txt").write_text("later")
        undo = wm.restore_world(self.inst, "World1", z); self.assertEqual((self.w / "region" / "r.0.0.mca").read_bytes(), b"R" * 300); self.assertFalse((self.w / "new.txt").exists())
        self.assertEqual((undo / "region" / "r.0.0.mca").read_bytes(), b"CORRUPTED"); self.assertEqual(os.listdir(self.inst / "saves"), ["World1"]); self.assertFalse((self.inst / ".world-restore-tmp").exists())

    def test_restore_recreates_a_deleted_world(self):
        z = wm.backup_world(self.inst, "World1", self.bk); wm.delete_world(self.inst, "World1"); self.assertIsNone(wm.restore_world(self.inst, "World1", z)); self.assertEqual(wm.list_worlds(self.inst)[0].name, "Mine")

    def test_failed_restore_keeps_the_current_world(self):
        z = wm.backup_world(self.inst, "World1", self.bk); (self.w / "region" / "r.0.0.mca").write_bytes(b"LATEST"); real, n = os.replace, {"c": 0}
        def flaky(a, b):
            n["c"] += 1
            if n["c"] == 2: raise PermissionError("locked")
            return real(a, b)
        with mock.patch("os.replace", flaky), self.assertRaises(wm.WorldError): wm.restore_world(self.inst, "World1", z)
        self.assertEqual((self.w / "region" / "r.0.0.mca").read_bytes(), b"LATEST")

    def _zip(self, entries, meta=True, symlink=None, fmt=1):
        p = Path(tempfile.mkdtemp()) / "b.zip"
        with zipfile.ZipFile(p, "w") as z:
            if meta: z.writestr(wm.BACKUP_META, json.dumps({"format": fmt, "level_name": "x"}))
            for n, d in entries.items(): z.writestr(n, d)
            if symlink:
                zi = zipfile.ZipInfo(symlink); zi.external_attr = 0o120777 << 16; z.writestr(zi, "/etc/passwd")
        return p

    def test_bad_backups_are_rejected_and_change_nothing(self):
        before = tree(self.inst); bad = Path(tempfile.mkdtemp()) / "x.zip"; bad.write_bytes(b"nope")
        for z in (bad, self._zip({"files/level.dat": b"x"}, meta=False), self._zip({"files/level.dat": b"x"}, fmt=9), self._zip({"files/region/a": b"x"}), self._zip({"files/level.dat": b"x", "files/../../evil": b"x"}),
                  self._zip({"files/level.dat": b"x"}, symlink="files/link")):
            with self.assertRaises(wm.WorldError): wm.restore_world(self.inst, "World1", z)
            self.assertEqual(tree(self.inst), before); self.assertFalse((self.inst / ".world-restore-tmp").exists())
        good = self._zip({"files/level.dat": level_dat("Esc")}); wm.restore_world(self.inst, "../escape", good)                               # hostile folder name is sanitised, never followed
        self.assertFalse((self.inst.parent / "escape").exists()); self.assertFalse((self.inst / "escape").exists()); self.assertTrue((self.inst / "saves" / "_escape" / "level.dat").is_file())

    def test_cancel(self):
        ev = threading.Event(); ev.set()
        with self.assertRaises(wm.Cancelled): wm.backup_world(self.inst, "World1", self.bk, cancel=ev)
        self.assertEqual(list(self.bk.rglob("*.zip*")), [])


class ExportImportDeleteTests(unittest.TestCase):
    def setUp(self): self.inst = Path(tempfile.mkdtemp()); self.out = Path(tempfile.mkdtemp()); self.w = make_world(self.inst, "World1", name="Mine")

    def test_export_import_roundtrip_and_clash_suffix(self):
        z = wm.export_world(self.inst, "World1", self.out / "w.zip"); names = zipfile.ZipFile(z).namelist(); self.assertTrue(all(n.startswith("World1/") for n in names)); self.assertNotIn("World1/session.lock", names)
        other = Path(tempfile.mkdtemp()); self.assertEqual(wm.import_world(other, z), "World1"); self.assertEqual(tree(other / "saves" / "World1")["region/r.0.0.mca"], b"R" * 300)
        self.assertEqual(wm.import_world(other, z), "World1 (2)"); self.assertEqual(sorted(os.listdir(other / "saves")), ["World1", "World1 (2)"]); self.assertFalse((other / ".world-import-tmp").exists())

    def test_import_layouts_and_errors(self):
        p = self.out / "My Cool World.zip"
        with zipfile.ZipFile(p, "w") as z: z.writestr("level.dat", level_dat()); z.writestr("region/r.0.0.mca", b"x")
        self.assertEqual(wm.import_world(self.inst, p), "My Cool World")                                                                                   # level.dat at the root -> named after the zip
        two = self.out / "two.zip"
        with zipfile.ZipFile(two, "w") as z: z.writestr("A/level.dat", b"x"); z.writestr("B/level.dat", b"x")
        none = self.out / "none.zip"
        with zipfile.ZipFile(none, "w") as z: z.writestr("readme.txt", b"x")
        for bad in (two, none, self.out / "missing.zip"):
            with self.assertRaises(wm.WorldError): wm.import_world(self.inst, bad)

    def test_hostile_import_leaves_nothing_behind(self):
        before = sorted(os.listdir(self.inst / "saves"))
        evil = self.out / "evil.zip"
        with zipfile.ZipFile(evil, "w") as z: z.writestr("W/level.dat", b"x"); z.writestr("W/../../evil.txt", b"x")
        link = self.out / "link.zip"
        with zipfile.ZipFile(link, "w") as z:
            z.writestr("W/level.dat", b"x"); zi = zipfile.ZipInfo("W/l"); zi.external_attr = 0o120777 << 16; z.writestr(zi, "/etc/passwd")
        for z in (evil, link):
            with self.assertRaises(wm.WorldError): wm.import_world(self.inst, z)
            self.assertEqual(sorted(os.listdir(self.inst / "saves")), before); self.assertFalse((self.inst / ".world-import-tmp").exists())
        self.assertFalse((self.inst / "evil.txt").exists()); self.assertFalse((self.inst.parent / "evil.txt").exists())

    def test_delete_is_guarded(self):
        make_world(self.inst, "Other"); (self.inst / "saves" / "plain").mkdir(); (self.inst / "plain.txt").write_text("keep"); os.symlink(self.w, self.inst / "saves" / "lnk")
        for bad in ("plain", "../plain.txt", "../..", "missing", "", "Other/region"):
            with self.assertRaises(wm.WorldError, msg=bad): wm.delete_world(self.inst, bad)
        self.assertTrue((self.inst / "plain.txt").exists()); self.assertTrue((self.inst / "saves" / "plain").exists())
        with self.assertRaises(wm.WorldError): wm.delete_world(self.inst, "lnk")                                                                             # symlink refused; target intact
        self.assertTrue((self.w / "level.dat").exists()); wm.delete_world(self.inst, "World1"); self.assertFalse(self.w.exists()); self.assertTrue((self.inst / "saves" / "Other" / "level.dat").exists())


class ScreenshotTests(unittest.TestCase):
    def setUp(self):
        self.inst = Path(tempfile.mkdtemp()); self.d = self.inst / "screenshots"; self.d.mkdir()
        for i, n in enumerate(("a.png", "b.jpg", "c.JPEG", "notes.txt", "d.png.exe")): (self.d / n).write_bytes(n.encode()); os.utime(self.d / n, (1_700_000_000 + i * 100,) * 2)
        os.symlink(self.d / "a.png", self.d / "link.png"); (self.inst / "options.txt").write_text("secret")

    def test_listing(self):
        self.assertEqual([s.name for s in sm.list_screenshots(self.inst)], ["c.JPEG", "b.jpg", "a.png"]); self.assertEqual(sm.list_screenshots(Path(tempfile.mkdtemp())), [])

    def test_export_never_overwrites_and_is_confined(self):
        out = Path(tempfile.mkdtemp()); (out / "a.png").write_bytes(b"MINE"); done = sm.export_screenshots(self.inst, [self.d / "a.png", self.d / "b.jpg"], out)
        self.assertEqual(sorted(p.name for p in done), ["a (1).png", "b.jpg"]); self.assertEqual((out / "a.png").read_bytes(), b"MINE")
        with self.assertRaises(sm.ScreenshotError): sm.export_screenshots(self.inst, [self.d / "b.jpg", self.inst / "options.txt"], Path(tempfile.mkdtemp()))
        with self.assertRaises(sm.ScreenshotError): sm.export_screenshots(self.inst, [self.d / ".." / "options.txt"], out)

    def test_delete_validates_everything_before_deleting_anything(self):
        with self.assertRaises(sm.ScreenshotError): sm.delete_screenshots(self.inst, [self.d / "a.png", self.inst / "options.txt"])
        self.assertTrue((self.d / "a.png").exists()); self.assertEqual((self.inst / "options.txt").read_text(), "secret")
        for bad in (self.d / "notes.txt", self.d / ".." / "options.txt", Path("/etc/passwd")):
            with self.assertRaises(sm.ScreenshotError): sm.delete_screenshots(self.inst, [bad])
        self.assertEqual(sm.delete_screenshots(self.inst, [self.d / "a.png", self.d / "b.jpg"]), 2); self.assertEqual([s.name for s in sm.list_screenshots(self.inst)], ["c.JPEG"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
