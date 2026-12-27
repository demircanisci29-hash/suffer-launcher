import os, sys, tempfile, threading, time, unittest, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import FixtureServer, sha1, make_zip
from suffer.downloads.engine import (Downloader, DownloadItem, DownloadError, HashMismatch, DownloadCancelled,
                                     verify_file, file_hash)
from suffer.utils.safepath import safe_join, safe_extract_zip, UnsafePathError
from suffer.utils.logging_setup import redact, redact_command, register_secret


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.srv = FixtureServer().__enter__()
        self.dl = Downloader(workers=4, retries=3, backoff=0.01)

    def tearDown(self): self.srv.__exit__()

    def test_download_and_hash_ok(self):
        data = os.urandom(200_000); url = self.srv.add("/a.bin", data)
        item = DownloadItem(url, self.tmp / "a.bin", sha1=sha1(data), size=len(data))
        self.dl.download(item)
        self.assertEqual((self.tmp / "a.bin").read_bytes(), data)
        self.assertFalse((self.tmp / "a.bin.part").exists())
        self.assertTrue(verify_file(item.dest, sha1=sha1(data), size=len(data)))

    def test_hash_mismatch_fails_and_leaves_no_file(self):
        url = self.srv.add("/b.bin", b"hello world")
        item = DownloadItem(url, self.tmp / "b.bin", sha1="0" * 40)
        with self.assertRaises(DownloadError):
            self.dl.download(item)
        self.assertFalse(item.dest.exists()); self.assertFalse((self.tmp / "b.bin.part").exists())
        self.assertGreaterEqual(self.srv.hits["/b.bin"], 2)          # it retried

    def test_skip_when_already_valid(self):
        data = b"x" * 1000; url = self.srv.add("/c.bin", data)
        item = DownloadItem(url, self.tmp / "c.bin", sha1=sha1(data), size=1000)
        self.dl.download(item); self.dl.download(item)
        self.assertEqual(self.srv.hits["/c.bin"], 1)

    def test_retry_on_500_then_success(self):
        data = b"retry me"; url = self.srv.add("/d.bin", data); self.srv.fail_first["/d.bin"] = 2
        self.dl.download(DownloadItem(url, self.tmp / "d.bin", sha1=sha1(data)))
        self.assertEqual((self.tmp / "d.bin").read_bytes(), data)
        self.assertEqual(self.srv.hits["/d.bin"], 3)

    def test_404_is_not_retried(self):
        url = self.srv.base + "/missing"
        with self.assertRaises(DownloadError):
            self.dl.download(DownloadItem(url, self.tmp / "m.bin"))
        self.assertEqual(self.srv.hits["/missing"], 1)

    def test_resume_partial_file_with_range(self):
        data = os.urandom(100_000); url = self.srv.add("/e.bin", data)
        (self.tmp / "e.bin.part").write_bytes(data[:40_000])
        self.dl.download(DownloadItem(url, self.tmp / "e.bin", sha1=sha1(data), size=len(data)))
        self.assertEqual((self.tmp / "e.bin").read_bytes(), data)
        self.assertEqual(self.srv.range_hits["/e.bin"], ["bytes=40000-"])

    def test_cancel_keeps_part_then_resume_completes(self):
        data = os.urandom(400_000); url = self.srv.add("/f.bin", data); self.srv.slow["/f.bin"] = 0.02
        cancel = threading.Event(); item = DownloadItem(url, self.tmp / "f.bin", sha1=sha1(data), size=len(data))
        threading.Timer(0.25, cancel.set).start()
        with self.assertRaises(DownloadCancelled):
            self.dl.download(item, cancel)
        part = self.tmp / "f.bin.part"; self.assertTrue(part.exists()); self.assertLess(part.stat().st_size, len(data))
        self.srv.slow.clear(); self.dl.download(item)
        self.assertEqual(item.dest.read_bytes(), data)

    def test_download_all_progress_and_speed(self):
        items, total = [], 0
        for i in range(8):
            d = os.urandom(60_000); total += len(d)
            items.append(DownloadItem(self.srv.add(f"/m{i}.bin", d), self.tmp / f"m{i}.bin", sha1=sha1(d), size=len(d)))
            self.srv.slow[f"/m{i}.bin"] = 0.005
        events = []
        self.dl.download_all(items, events.append)
        last = events[-1]
        self.assertEqual((last.files_done, last.files_total, last.bytes_done, last.bytes_total), (8, 8, total, total))
        self.assertAlmostEqual(last.percent, 100.0, places=3)
        self.assertTrue(any(e.speed_bps > 0 for e in events))
        self.assertTrue(all(0 <= e.percent <= 100 for e in events))

    def test_download_all_failure_raises_and_does_not_set_callers_event(self):
        good = b"ok"; items = [DownloadItem(self.srv.add("/g.bin", good), self.tmp / "g.bin", sha1=sha1(good)),
                               DownloadItem(self.srv.base + "/nope", self.tmp / "n.bin")]
        cancel = threading.Event()
        with self.assertRaises(DownloadError):
            self.dl.download_all(items, cancel=cancel)
        self.assertFalse(cancel.is_set())

    def test_rate_limit_slows_download(self):
        data = os.urandom(300_000); url = self.srv.add("/r.bin", data)
        dl = Downloader(limit_bps=300_000, backoff=0.01)
        t = time.monotonic(); dl.download(DownloadItem(url, self.tmp / "r.bin", sha1=sha1(data)))
        self.assertGreater(time.monotonic() - t, 0.5)                # ~1s expected minus 0.25s burst

    def test_get_json(self):
        url = self.srv.add("/j.json", {"a": 1}); self.assertEqual(self.dl.get_json(url), {"a": 1})


class SafetyTests(unittest.TestCase):
    def test_safe_join_blocks_traversal(self):
        base = Path(tempfile.mkdtemp())
        self.assertTrue(str(safe_join(base, "a", "b.txt")).startswith(str(base.resolve())))
        for bad in ("../x", "a/../../x", "/etc/passwd"):
            with self.assertRaises(UnsafePathError):
                safe_join(base, bad)

    def test_zip_slip_rejected_and_nothing_written_outside(self):
        base = Path(tempfile.mkdtemp()); dest = base / "out"
        evil = make_zip({"ok.txt": b"1", "../evil.txt": b"2"})
        import io
        with zipfile.ZipFile(io.BytesIO(evil)) as z, self.assertRaises(UnsafePathError):
            safe_extract_zip(z, dest)
        self.assertFalse((base / "evil.txt").exists())

    def test_zip_normal_extract(self):
        import io
        dest = Path(tempfile.mkdtemp())
        with zipfile.ZipFile(io.BytesIO(make_zip({"a/b.txt": b"hi", "c.txt": b"yo"}))) as z:
            safe_extract_zip(z, dest, skip=lambda n: n.startswith("c"))
        self.assertEqual((dest / "a" / "b.txt").read_bytes(), b"hi"); self.assertFalse((dest / "c.txt").exists())


class RedactionTests(unittest.TestCase):
    def test_redaction(self):
        self.assertNotIn("abc123secrettoken", redact("Authorization: Bearer abc123secrettoken"))
        self.assertNotIn("abc123secrettoken", redact('{"access_token": "abc123secrettoken"}'))
        self.assertEqual(redact_command(["java", "--accessToken", "TOKEN", "--uuid", "u"]), ["java", "--accessToken", "***", "--uuid", "u"])
        register_secret("my-registered-secret"); self.assertNotIn("my-registered-secret", redact("x my-registered-secret y"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
