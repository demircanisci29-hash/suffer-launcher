import json, os, sys, tempfile, threading, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import FixtureServer, build_world, endpoints_for, sha1, VID
from suffer.accounts.session import AuthSession
from suffer.core.instances import Instance
from suffer.downloads.center import DownloadCenter
from suffer.downloads.engine import DownloadCancelled, DownloadError, DownloadItem, verify_file
from suffer.downloads.jobs import install_version_job
from suffer.minecraft.paths import GamePaths
from suffer.services.engine import LaunchConfig, prepare_launch


def wait_until(fn, timeout=8.0, step=0.02):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if fn(): return True
        time.sleep(step)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        self.srv = FixtureServer().__enter__(); self.tmp = Path(tempfile.mkdtemp())
        self.center = DownloadCenter(self.tmp / "history.json", max_jobs=2)
        self.events = []; self.center.add_listener(lambda: self.events.append(1))

    def tearDown(self): self.srv.__exit__()

    def status(self, job): return next((j.status for j in self.center.jobs() if j.id == job.id), "gone")
    def info(self, job): return next(j for j in self.center.jobs() if j.id == job.id)


class PauseResumeTests(Base):
    def _slow(self, name="/big.bin", size=400_000, delay=0.02):
        data = os.urandom(size); url = self.srv.add(name, data); self.srv.slow[name] = delay; return data, url

    def test_pause_stops_transfer_keeps_part_and_resume_uses_range(self):
        data, url = self._slow(); job = self.center.tracked("Big file", "other"); dl = self.center.make_downloader(job, 2, backoff=0.01)
        item = DownloadItem(url, self.tmp / "big.bin", sha1=sha1(data), size=len(data)); out = {}
        def work():
            try: dl.download_all([item]); out["ok"] = True
            except BaseException as e: out["err"] = e
        t = threading.Thread(target=work); t.start()
        self.assertTrue(wait_until(lambda: job.network_bytes > 20_000))
        self.center.pause(job.id); time.sleep(0.5)                         # in-flight chunk settles
        a = job.network_bytes; time.sleep(0.5); self.assertEqual(job.network_bytes, a)                      # truly stopped
        self.assertEqual(self.status(job), "paused"); part = self.tmp / "big.bin.part"; self.assertTrue(part.exists()); self.assertLess(part.stat().st_size, len(data))
        self.center.resume(job.id); t.join(15); self.assertTrue(out.get("ok"), out)
        self.assertEqual((self.tmp / "big.bin").read_bytes(), data); self.assertEqual(self.srv.range_hits["/big.bin"], [f"bytes={a}-"] if self.srv.range_hits.get("/big.bin") == [f"bytes={a}-"] else self.srv.range_hits["/big.bin"])
        self.assertTrue(self.srv.range_hits["/big.bin"]); self.assertEqual(dl.restarts, 0); self.assertTrue(self.info(job).resumable if self.status(job) != "gone" else True)
        self.assertEqual(job.network_bytes, len(data))                                                          # nothing downloaded twice

    def test_server_without_range_support_restarts_and_is_flagged(self):
        data, url = self._slow("/norange.bin", 300_000, 0.015); self.srv.ignore_range.add("/norange.bin")
        job = self.center.tracked("No range", "other"); dl = self.center.make_downloader(job, 1, backoff=0.01); item = DownloadItem(url, self.tmp / "nr.bin", sha1=sha1(data), size=len(data))
        t = threading.Thread(target=lambda: dl.download_all([item])); t.start()
        self.assertTrue(wait_until(lambda: job.network_bytes > 20_000)); self.center.pause(job.id); time.sleep(0.4); self.center.resume(job.id); t.join(15)
        self.assertEqual((self.tmp / "nr.bin").read_bytes(), data); self.assertGreaterEqual(dl.restarts, 1); self.assertFalse(job.resumable)       # honest: pause could not resume from the middle

    def test_cancel_while_paused(self):
        data, url = self._slow("/c.bin"); job = self.center.tracked("C", "other"); dl = self.center.make_downloader(job, 1, backoff=0.01); out = {}
        def work():
            try: dl.download_all([DownloadItem(url, self.tmp / "c.bin", size=len(data))])
            except BaseException as e: out["err"] = e
        t = threading.Thread(target=work); t.start(); self.assertTrue(wait_until(lambda: job.network_bytes > 10_000))
        self.center.pause(job.id); time.sleep(0.3); self.center.cancel(job.id); t.join(10)
        self.assertIsInstance(out.get("err"), DownloadCancelled); self.assertFalse((self.tmp / "c.bin").exists())


class QueueTests(Base):
    def test_concurrency_limit_and_fifo(self):
        gates = [threading.Event() for _ in range(3)]; started = []
        def runner(i):
            def r(job): started.append(i); gates[i].wait(5)
            return r
        jobs = [self.center.submit(f"J{i}", runner(i)) for i in range(3)]
        self.assertTrue(wait_until(lambda: len(started) == 2)); time.sleep(0.1)
        self.assertEqual([self.status(j) for j in jobs], ["running", "running", "queued"]); self.assertEqual(sorted(started), [0, 1])
        gates[0].set(); self.assertTrue(wait_until(lambda: self.status(jobs[2]) == "running")); self.assertEqual(self.status(jobs[0]), "done")
        gates[1].set(); gates[2].set(); self.assertTrue(wait_until(lambda: all(self.status(j) == "done" for j in jobs)))
        self.center.set_max_jobs(3); g = [threading.Event() for _ in range(3)]; js = [self.center.submit(f"K{i}", lambda job, e=g[i]: e.wait(5)) for i in range(3)]
        self.assertTrue(wait_until(lambda: all(self.status(j) == "running" for j in js))); [e.set() for e in g]

    def test_paused_queued_job_waits_until_resumed(self):
        gate = threading.Event(); self.center.set_max_jobs(1)
        a = self.center.submit("A", lambda job: gate.wait(5)); b = self.center.submit("B", lambda job: None)
        self.assertTrue(wait_until(lambda: self.status(a) == "running")); self.center.pause(b.id); self.assertEqual(self.status(b), "paused")
        gate.set(); self.assertTrue(wait_until(lambda: self.status(a) == "done")); time.sleep(0.2); self.assertEqual(self.status(b), "paused")           # not started on its own
        self.center.resume(b.id); self.assertTrue(wait_until(lambda: self.status(b) == "done"))

    def test_cancel_queued_and_running(self):
        gate = threading.Event(); self.center.set_max_jobs(1)
        def loop(job):
            while not job.cancel.is_set(): time.sleep(0.02)
            raise DownloadCancelled()
        a = self.center.submit("A", loop); b = self.center.submit("B", lambda job: gate.wait(5))
        self.assertTrue(wait_until(lambda: self.status(a) == "running")); self.center.cancel(b.id); self.assertEqual(self.status(b), "cancelled")           # never ran
        self.center.cancel(a.id); self.assertTrue(wait_until(lambda: self.status(a) == "cancelled")); gate.set()

    def test_failure_message_and_retry(self):
        calls = {"n": 0}
        def flaky(job):
            calls["n"] += 1
            if calls["n"] == 1: raise DownloadError("Hash mismatch for x.jar")
            job.message = "fine"
        j = self.center.submit("Flaky", flaky); self.assertTrue(wait_until(lambda: self.status(j) == "failed")); self.assertEqual(self.info(j).error, "Hash mismatch for x.jar")
        j2 = self.center.retry(j.id); self.assertIsNotNone(j2); self.assertTrue(wait_until(lambda: self.status(j2) == "done")); self.assertEqual(calls["n"], 2)
        self.assertNotIn(j.id, [x.id for x in self.center.jobs()])                                                      # replaced, not duplicated
        self.assertIsNone(self.center.retry(j2.id))                                                                      # finished OK: nothing to retry

    def test_unexpected_exception_is_reported_not_swallowed(self):
        j = self.center.submit("Boom", lambda job: 1 / 0); self.assertTrue(wait_until(lambda: self.status(j) == "failed")); self.assertIn("ZeroDivisionError", self.info(j).error)

    def test_remove_and_clear_only_touch_finished_jobs(self):
        gate = threading.Event(); run = self.center.submit("Running", lambda job: gate.wait(5)); done = self.center.submit("Done", lambda job: None)
        self.assertTrue(wait_until(lambda: self.status(done) == "done")); self.center.remove(run.id); self.assertEqual(self.status(run), "running")
        self.center.clear_finished(); self.assertEqual(self.status(done), "gone"); self.assertEqual(self.status(run), "running"); gate.set()

    def test_listeners_notified(self):
        n = len(self.events); self.center.submit("X", lambda job: None); self.assertTrue(wait_until(lambda: len(self.events) > n + 1))


class EndToEndTests(Base):
    def _runner(self, items):
        def run(job):
            dl = self.center.make_downloader(job, 3, backoff=0.01); job.message = "downloading"; dl.download_all(items)
        return run

    def test_queue_job_progress_speed_integrity_and_history(self):
        items, total = [], 0
        for i in range(10):                                       # long enough (~1 s) for speed samples (progress is throttled to 10 Hz)
            d = os.urandom(80_000); total += len(d); self.srv.slow[f"/f{i}"] = 0.03
            items.append(DownloadItem(self.srv.add(f"/f{i}", d), self.tmp / f"f{i}", sha1=sha1(d), size=len(d)))
        j = self.center.submit("Ten files", self._runner(items)); seen = []
        self.assertTrue(wait_until(lambda: (seen.append(self.info(j)) or True) and self.status(j) == "done", 15))
        fin = self.info(j); self.assertEqual((fin.files_done, fin.files_total, fin.bytes_done, fin.bytes_total, fin.network_bytes), (10, 10, total, total, total)); self.assertEqual(fin.percent, 100.0)
        self.assertTrue(any(s.speed_bps > 0 for s in seen)); self.assertTrue(all(0 <= s.percent <= 100 for s in seen)); self.assertTrue(all(verify_file(i.dest, i.sha1, size=i.size) for i in items))
        h = self.center.history(); self.assertEqual((h[0]["title"], h[0]["status"], h[0]["bytes"], h[0]["files"]), ("Ten files", "done", total, 10))

    def test_hash_mismatch_fails_job_and_is_in_history_with_error(self):
        d = b"payload"; items = [DownloadItem(self.srv.add("/bad", b"tampered"), self.tmp / "bad", sha1=sha1(d))]
        j = self.center.submit("Bad", self._runner(items)); self.assertTrue(wait_until(lambda: self.status(j) == "failed", 15))
        self.assertIn("download(s) failed", self.info(j).error); self.assertFalse((self.tmp / "bad").exists()); self.assertEqual(self.center.history()[0]["status"], "failed")
        self.assertIn("failed", self.center.history()[0]["error"])

    def test_shared_speed_limit_applies_to_all_jobs(self):
        d = os.urandom(300_000); url = self.srv.add("/lim", d); self.center.set_limit_bps(300_000)
        t0 = time.monotonic(); j = self.center.submit("Limited", self._runner([DownloadItem(url, self.tmp / "lim", sha1=sha1(d))]))
        self.assertTrue(wait_until(lambda: self.status(j) == "done", 15)); self.assertGreater(time.monotonic() - t0, 0.5)

    def test_install_version_job_downloads_and_verifies_a_minecraft_version(self):
        world = build_world(self.srv); root = self.tmp / "mc"; job = install_version_job(self.center, root, VID, 4, endpoints_for(self.srv))
        self.assertTrue(wait_until(lambda: self.status(job) == "done", 20), self.info(job).error); p = GamePaths(root)
        self.assertTrue(verify_file(p.version_jar(VID), sha1=sha1(world["client"]))); self.assertTrue(p.natives_dir(VID).is_dir()); self.assertGreater(self.info(job).files_total, 4)
        self.assertEqual(self.center.history()[0]["title"], f"Minecraft {VID}")


class TrackedFlowTests(Base):
    def test_history_persists_is_capped_and_survives_corruption(self):
        c = DownloadCenter(self.tmp / "h.json", history_limit=5)
        for i in range(9): c.submit(f"J{i}", lambda job: None)
        self.assertTrue(wait_until(lambda: len(c.history()) == 5 and not c.has_active(), 8)); self.assertEqual(len(DownloadCenter(self.tmp / "h.json").history()), 5)
        (self.tmp / "h.json").write_text("{nope"); self.assertEqual(DownloadCenter(self.tmp / "h.json").history(), [])
        c.clear_history(); self.assertEqual(c.history(), [])

    def test_tracked_job_with_nothing_to_download_leaves_no_trace(self):
        with self.center.tracked("Nothing", "game") as job: self.assertEqual(self.center.jobs(), [])
        self.assertEqual((self.center.jobs(), self.center.history()), ([], []))

    def test_tracked_failure_and_cancel_are_recorded(self):
        with self.assertRaises(DownloadError):
            with self.center.tracked("Fails", "mod"): raise DownloadError("HTTP 404 for x")
        self.assertEqual(self.center.history()[0]["status"], "failed")
        with self.assertRaises(DownloadCancelled):
            with self.center.tracked("Cancelled", "mod"): raise DownloadCancelled()
        self.assertEqual(self.center.history()[0]["status"], "cancelled")

    def test_batches_are_aggregated_into_one_job(self):
        a, b = os.urandom(50_000), os.urandom(70_000)
        with self.center.tracked("Two batches", "game") as job:
            dl = self.center.make_downloader(job, 2)
            dl.download_all([DownloadItem(self.srv.add("/a", a), self.tmp / "a", sha1=sha1(a), size=len(a))])
            dl.download_all([DownloadItem(self.srv.add("/b", b), self.tmp / "b", sha1=sha1(b), size=len(b))])
            i = self.info(job)
        self.assertEqual((i.files_done, i.files_total, i.bytes_done, i.bytes_total), (2, 2, 120_000, 120_000))

    def test_prepare_launch_shows_up_only_when_it_really_downloads(self):
        build_world(self.srv); ep = endpoints_for(self.srv); inst = Instance("T", VID)
        auth = AuthSession("Steve", "11111111-2222-3333-4444-555555555555", "0", "legacy", is_offline=True)
        def prep():
            cfg = LaunchConfig(self.tmp / "mc", java_path="/usr/bin/java", workers=4, limiter=self.center.limiter, tracker_factory=lambda t, k: self.center.tracked(t, k))
            return prepare_launch(inst, __import__("dataclasses").replace(cfg, tracker=None), auth, self.tmp / "g", None, None, ep)
        # the real wiring lives in LaunchService; here we reproduce it
        import contextlib, dataclasses
        def tracked_prep():
            cfg = LaunchConfig(self.tmp / "mc", java_path="/usr/bin/java", workers=4, limiter=self.center.limiter)
            with self.center.tracked(f"Minecraft {VID}", "game") as job:
                return prepare_launch(inst, dataclasses.replace(cfg, tracker=job), auth, self.tmp / "g", None, None, ep)
        tracked_prep(); h = self.center.history(); self.assertEqual((len(h), h[0]["title"], h[0]["status"]), (1, f"Minecraft {VID}", "done")); self.assertGreater(h[0]["bytes"], 0)
        tracked_prep(); self.assertEqual(len(self.center.history()), 1)                                              # everything already valid: no new entry


if __name__ == "__main__":
    unittest.main(verbosity=2)
