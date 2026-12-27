import os, stat, sys, tempfile, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import FixtureServer, build_world, endpoints_for
from suffer.java.detect import parse_java_version, probe, detect_all, select_java, JavaInstall
from suffer.java.runtime import ensure_runtime, plan, platform_key
from suffer.minecraft.paths import GamePaths
from suffer.minecraft.launch import analyze_exit, split_args
from suffer.downloads.engine import Downloader
from suffer.utils.safepath import UnsafePathError
from suffer.accounts.session import offline_uuid, offline_session, valid_offline_name, AuthSession


def fake_java(dir_: Path, banner: str) -> Path:
    p = dir_ / "java"
    p.write_text(f"#!/bin/sh\necho '{banner}' >&2\n"); p.chmod(0o755); return p


class JavaTests(unittest.TestCase):
    def test_parse_versions(self):
        cases = {'openjdk version "1.8.0_392"': 8, 'java version "1.7.0_80"': 7, 'openjdk version "17.0.9" 2023-10-17': 17,
                 'openjdk version "21" 2023-09-19': 21, 'openjdk version "21.0.13.1" 2026-11-17': 21, 'openjdk version "25-ea"': 25}
        for text, major in cases.items():
            self.assertEqual(parse_java_version(text)[0], major, text)
        self.assertIsNone(parse_java_version("not java"))

    def test_probe_real_java(self):
        real = probe("/usr/bin/java"); self.assertIsNotNone(real); self.assertEqual(real.major, 21)

    def test_probe_fake_java8_and_garbage(self):
        d = Path(tempfile.mkdtemp())
        j8 = probe(fake_java(d, 'openjdk version "1.8.0_392"')); self.assertEqual(j8.major, 8)
        bad = d / "bad"; bad.write_text("#!/bin/sh\necho hi\n"); bad.chmod(0o755)
        self.assertIsNone(probe(bad)); self.assertIsNone(probe(d / "does-not-exist"))

    def test_detect_all_finds_real_java(self):
        found = detect_all(); self.assertTrue(any(j.major == 21 for j in found))

    def test_select_java(self):
        j = lambda m, bits=64: JavaInstall(Path(f"/j{m}"), m, str(m), bits)
        installs = [j(8), j(17), j(21)]
        self.assertEqual(select_java(installs, 17), (installs[1], True))
        self.assertEqual(select_java([j(21), j(17)], 8)[0].major, 17)   # nearest newer (never older)
        self.assertEqual(select_java([j(17)], 21), (None, False))
        best, exact = select_java([j(21), j(8)], 8); self.assertEqual((best.major, exact), (8, True))
        best, exact = select_java([j(21)], 17); self.assertEqual((best.major, exact), (21, False))

    def test_split_args(self):
        self.assertEqual(split_args('-Xss1M "-Dpath=C:\\My Dir\\x" -XX:+UseG1GC'), ["-Xss1M", "-Dpath=C:\\My Dir\\x", "-XX:+UseG1GC"])

    @unittest.skipIf(os.name == "nt", "fixture runtime is a POSIX shell wrapper")
    def test_runtime_download_from_mojang_style_index(self):
        tmp = Path(tempfile.mkdtemp()); paths = GamePaths(tmp)
        with FixtureServer() as srv:
            build_world(srv); ep = endpoints_for(srv)
            inst = ensure_runtime("java-runtime-delta", paths, Downloader(backoff=0.01), ep)
            self.assertEqual(inst.major, 21); self.assertTrue((tmp / "runtime" / "java-runtime-delta" / platform_key() / "java-runtime-delta" / "bin" / "java").is_file())
            hits = srv.hits.get("/runtime/java", 0)
            ensure_runtime("java-runtime-delta", paths, Downloader(backoff=0.01), ep)
            self.assertEqual(srv.hits.get("/runtime/java", 0), hits)          # second call reuses the install

    def test_runtime_manifest_path_traversal_rejected(self):
        with self.assertRaises(UnsafePathError):
            plan({"files": {"../../evil": {"type": "file", "downloads": {"raw": {"url": "u"}}}}}, Path(tempfile.mkdtemp()))


class AccountSessionTests(unittest.TestCase):
    def test_offline_uuid_matches_java_name_uuid(self):
        self.assertEqual(offline_uuid("Notch"), "b50ad385-829d-3141-a216-7e7d7539ba7f")
        self.assertEqual(offline_uuid("Notch"), offline_uuid("Notch")); self.assertNotEqual(offline_uuid("Notch"), offline_uuid("Steve"))

    def test_offline_session_and_validation(self):
        s = offline_session("Steve_01"); self.assertTrue(s.is_offline); self.assertEqual(s.user_type, "legacy")
        for bad in ("", "ab", "x" * 17, "bad name", "ünï"):
            self.assertFalse(valid_offline_name(bad)); 
        with self.assertRaises(ValueError): offline_session("a b")

    def test_repr_never_leaks_token(self):
        s = AuthSession("Steve", "u", "SUPERSECRETTOKEN123", "msa")
        self.assertNotIn("SUPERSECRETTOKEN123", repr(s)); self.assertNotIn("SUPERSECRETTOKEN123", str(s))


class CrashTests(unittest.TestCase):
    def test_clean_exit_is_not_a_crash(self): self.assertIsNone(analyze_exit(Path(tempfile.mkdtemp()), 0, [], time.time()))

    def test_crash_report_parsed(self):
        gd = Path(tempfile.mkdtemp()); (gd / "crash-reports").mkdir()
        (gd / "crash-reports" / "crash-2026-01-01_00.00.00-client.txt").write_text(
            "---- Minecraft Crash Report ----\nDescription: Exception in server tick loop\n\njava.lang.NoSuchMethodError: foo\n")
        r = analyze_exit(gd, 1, ["some log"], time.time() - 5)
        self.assertIn("Exception in server tick loop", r.summary); self.assertTrue(any("mod" in h.lower() for h in r.hints)); self.assertIsNotNone(r.report_file)

    def test_old_crash_report_ignored(self):
        gd = Path(tempfile.mkdtemp()); (gd / "crash-reports").mkdir(); f = gd / "crash-reports" / "crash-old.txt"
        f.write_text("Description: old"); os.utime(f, (1000, 1000))
        self.assertIsNone(analyze_exit(gd, 1, [], time.time()).report_file)

    def test_hints_from_log_tail(self):
        gd = Path(tempfile.mkdtemp())
        r = analyze_exit(gd, 1, ["Exception in thread main java.lang.UnsupportedClassVersionError: x (class file version 65.0)"], time.time())
        self.assertTrue(any("Java" in h for h in r.hints))
        self.assertTrue(any("memory" in h.lower() for h in analyze_exit(gd, 1, ["java.lang.OutOfMemoryError: Java heap space"], time.time()).hints))
        self.assertTrue(any("RAM" in h or "memory" in h.lower() for h in analyze_exit(gd, 1, ["Error occurred during initialization of VM", "Could not reserve enough space for 9999M object heap"], time.time()).hints))


if __name__ == "__main__":
    unittest.main(verbosity=2)
