"""The background engine: playlist discovery, transitions, fallbacks, pausing, resource use. Plays tiny real videos."""
import os, shutil, subprocess, sys, unittest
from unittest import mock
from gui_helpers import *
from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QColor
from suffer.ui.liquid import background as B
from suffer.ui.liquid.playlist import Playlist, discover

needs_media = unittest.skipUnless(B.HAVE_MULTIMEDIA, "Qt Multimedia is not installed")


class PlaylistTests(unittest.TestCase):
    def setUp(self): import tempfile; self._d = tempfile.TemporaryDirectory(); self.d = Path(self._d.name); self.addCleanup(self._d.cleanup)

    def test_discovery(self):
        for n in ("clip 10.mp4", "clip 2.MP4", "clip 1.webm", "b.mkv", "a.mov", "c.m4v"): (self.d / n).write_bytes(b"x")
        for n in ("notes.txt", "cover.png", ".hidden.mp4", "~tmp.mp4", "new.part.mp4", "clip.mp4.part"): (self.d / n).write_bytes(b"x")
        (self.d / "empty.mp4").write_bytes(b""); (self.d / "folder.mp4").mkdir()
        self.assertEqual([p.name for p in discover(self.d)], ["a.mov", "b.mkv", "c.m4v", "clip 1.webm", "clip 2.MP4", "clip 10.mp4"])

    def test_missing_folder_or_a_file_is_just_empty(self):
        f = self.d / "x.mp4"; f.write_bytes(b"x"); self.assertEqual(discover(self.d / "nope"), []); self.assertEqual(discover(f), [])

    def test_order_skips_bad_files_and_wraps(self):
        a, b, c = (Path(x) for x in "abc"); p = Playlist(); self.assertIsNone(p.next()); p.load([a, b, c]); self.assertEqual(p.next(), a); p.current = a; self.assertEqual(p.next(), b); p.mark_bad(b, "broken"); self.assertEqual(p.next(), c); p.current = c; self.assertEqual(p.next(), a)
        p.mark_bad(a, "broken"); self.assertIsNone(p.next(), "no *other* video"); self.assertEqual(p.playable(), [c]); p.load([a, b]); self.assertEqual((p.bad, p.current, p.next()), ({}, None, a))

    def test_built_in_videos_are_there(self):
        from suffer.paths import BLACKHOLE_STILL, BLACKHOLE_VIDEO_DIR
        self.assertGreaterEqual(len(discover(BLACKHOLE_VIDEO_DIR)), 2, "several videos, so that there is something to blend"); self.assertTrue(BLACKHOLE_STILL.is_file())


class EngineTest(GuiTest):
    def folder(self, *names) -> Path:
        d = self.tmp / "videos"; d.mkdir(exist_ok=True)
        for n in names:
            (d / n).write_bytes(b"this is not a video " * 40) if n.startswith("broken") else shutil.copy(VIDEOS / n, d / n)
        return d

    def engine(self, folder, fade=120, **kw) -> B.BlackHoleBackground:
        host = self.shown(QWidget(), (320, 180)); bg = B.BlackHoleBackground(B.BackgroundConfig(folder=folder, **{"interval_s": .4, **kw}), host, fade_ms=fade); self.keep(bg); bg.setGeometry(host.rect()); bg.show(); self.seen = []; bg.statusChanged.connect(lambda: bg.status().file and (not self.seen or self.seen[-1] != bg.status().file) and self.seen.append(bg.status().file)); return bg


@needs_media
class TransitionTests(EngineTest):
    def test_plays_all_videos_in_order_and_starts_over(self):
        Motion.enabled = True; bg = self.engine(self.folder("clip-1.mp4", "clip-2.mp4", "clip-10.mp4")); peak = []
        until(lambda: (peak.append(bg.decoders()), len(self.seen) >= 4)[1], 15, "four videos"); self.assertEqual(self.seen[:4], ["clip-1.mp4", "clip-2.mp4", "clip-10.mp4", "clip-1.mp4"]); self.assertEqual(max(peak), 2, "two decoders during the crossfade"); self.assertEqual(peak[0], 0)

    def test_second_decoder_stops_after_the_crossfade(self):
        Motion.enabled = True; bg = self.engine(self.folder("clip-1.mp4", "clip-2.mp4"), interval_s=1.2); until(lambda: self.seen[-1:] == ["clip-2.mp4"], 12, "first transition"); self.assertEqual(bg.decoders(), 1); old = next(s for s in bg.slots if not s.busy); self.assertNotEqual(old.player.playbackState(), old.player.PlaybackState.PlayingState)
        self.assertEqual(sorted(bg.surface._mix), [0, 1])

    def test_crossfade_blends_the_new_video_over_the_old_one(self):
        Motion.enabled = True; bg = self.engine(self.folder("clip-1.mp4", "clip-2.mp4"), fade=500); mixes = []; real = bg.surface.set_layers; bg.surface.set_layers = lambda t, a, b: (mixes.append((t, a, b)), real(t, a, b))[1]; until(lambda: self.seen[-1:] == ["clip-2.mp4"], 12)
        blend = [m for m in mixes if m[1] > 0 and m[2] > 0]; self.assertGreater(len(blend), 5); top = [m[1 + m[0]] for m in blend]; under = [m[2 - m[0]] for m in blend]; self.assertEqual(top, sorted(top)); self.assertEqual(set(under), {1.0}, "the old video stays opaque below, so the picture never dips to black")

    def test_crossfade_switched_off_cuts(self):
        Motion.enabled = True; bg = self.engine(self.folder("clip-1.mp4", "clip-2.mp4"), crossfade=False); mixes = []; real = bg.surface.set_layers; bg.surface.set_layers = lambda t, a, b: (mixes.append((a, b)), real(t, a, b))[1]; until(lambda: self.seen[-1:] == ["clip-2.mp4"], 12); self.assertFalse([m for m in mixes if 0 < m[1] < 1], "no blending into the second video")

    def test_low_power_never_decodes_two_videos(self):
        Motion.enabled = True; bg = self.engine(self.folder("clip-1.mp4", "clip-2.mp4"), low_power=True); peak = []; until(lambda: (peak.append(bg.decoders()), len(self.seen) >= 3)[1], 15); self.assertEqual(max(peak), 1)

    def test_a_single_video_just_loops(self):
        bg = self.engine(self.folder("clip-1.mp4"), interval_s=.2); until(lambda: bg.status().state == "video", 10); pump(700); self.assertEqual((self.seen, bg.decoders(), bg._interval.isActive()), (["clip-1.mp4"], 1, False)); self.assertEqual(bg.slots[0].player.loops(), -1)

    def test_no_python_code_runs_per_frame_and_no_sound_is_decoded(self):
        bg = self.engine(self.folder("clip-1.mp4")); until(lambda: bg.status().state == "video", 10); s = bg.slots[bg._active]; self.assertFalse(s._waiting); self.assertIsNone(s.player.audioOutput())

    def test_interval_can_be_changed_while_playing(self):
        bg = self.engine(self.folder("clip-1.mp4", "clip-2.mp4"), interval_s=60); until(lambda: bg.status().state == "video", 10); self.assertGreater(bg._interval.remainingTime(), 50_000); from dataclasses import replace; bg.apply(replace(bg.config, interval_s=.2)); until(lambda: self.seen[-1:] == ["clip-2.mp4"], 8)


@needs_media
class ProblemTests(EngineTest):
    def test_broken_files_are_skipped_and_reported(self):
        bg = self.engine(self.folder("broken-0.mp4", "clip-1.mp4", "sound-only.mp4", "clip-2.mp4")); until(lambda: len(self.seen) >= 3, 15); st = bg.status(); self.assertEqual(set(self.seen), {"clip-1.mp4", "clip-2.mp4"}); self.assertEqual((st.playable, st.total), (2, 4)); self.assertEqual({n for n, _ in st.problems}, {"broken-0.mp4", "sound-only.mp4"}); self.assertIn("broken-0.mp4", st.text())

    def test_only_broken_files_show_the_fallback(self):
        bg = self.engine(self.folder("broken-1.mp4", "broken-2.mp4")); until(lambda: bg.status().state in ("image", "gradient"), 12); self.assertEqual((bg.status().state, bg.decoders()), ("image", 0)); self.assertIn("no playable video", bg.status().reason)

    def test_missing_and_empty_folder(self):
        for d in (self.tmp / "nowhere", self.folder()): bg = self.engine(d); until(lambda: bg.status().state == "image", 5); self.assertEqual(bg.status().reason, "no videos in the folder")

    def test_refresh_finds_new_files_and_keeps_the_running_video(self):
        d = self.folder(); bg = self.engine(d, interval_s=60); until(lambda: bg.status().state == "image", 5); self.folder("clip-1.mp4"); bg.refresh_playlist(); until(lambda: bg.status().state == "video", 10); p = bg.slots[bg._active].player; self.folder("clip-2.mp4"); bg.refresh_playlist(); until(lambda: bg.status().total == 2, 5); self.assertEqual(bg.status().file, "clip-1.mp4"); self.assertIs(bg.slots[bg._active].player, p); self.assertTrue(bg._interval.isActive())

    def test_running_video_disappears(self):
        d = self.folder("clip-1.mp4", "clip-2.mp4"); bg = self.engine(d, interval_s=60); until(lambda: bg.status().file == "clip-1.mp4", 10); bg.playlist.items.remove(d / "clip-1.mp4"); bg._scan_id += 1; bg._on_scanned(bg._scan_id, [d / "clip-2.mp4"]); until(lambda: bg.status().file == "clip-2.mp4", 10)


class FallbackTests(EngineTest):
    def test_image_gradient_and_switching_at_run_time(self):
        from dataclasses import replace
        bg = self.engine(self.folder(), mode="static"); self.assertEqual((bg.status().state, bg.status().reason), ("image", "")); bg.apply(replace(bg.config, mode="procedural")); self.assertEqual(bg.status().state, "gradient"); bg.apply(replace(bg.config, mode="static")); self.assertEqual(bg.status().state, "image")
        bg.apply(replace(bg.config, mode="video", fallback="procedural")); until(lambda: bg.status().state == "gradient", 5); bg.apply(replace(bg.config, fallback="static")); self.assertEqual(bg.status().state, "image")

    def test_missing_still_image_falls_back_to_the_gradient(self):
        with mock.patch.object(B, "BLACKHOLE_STILL", self.tmp / "gone.jpg"): self.assertEqual(self.engine(self.folder(), mode="static").status().state, "gradient")

    def test_gradient_is_dark_and_not_flat(self):
        im = B.space_image(320, 180); px = [im.pixelColor(x, y).lightness() for x in range(0, 320, 7) for y in range(0, 180, 7)]; self.assertLess(sum(px) / len(px), 60); self.assertGreater(max(px) - min(px), 20)

    def test_without_qt_multimedia(self):
        with mock.patch.object(B, "HAVE_MULTIMEDIA", False): bg = self.engine(self.folder("clip-1.mp4")); self.assertEqual((bg.status().state, bg.status().reason, bg.slots, bg.surface.kind), ("image", "Qt Multimedia is not installed", [], "software")); bg.pause(); bg.resume(); bg.refresh_playlist(); pump(100); self.assertFalse(picture(bg).isNull())

    def test_import_works_when_the_module_is_really_missing(self):
        code = ("import sys; sys.modules['PySide6.QtMultimedia'] = None; sys.modules['PySide6.QtQuickWidgets'] = None\n"
                "from gui_helpers import *; import suffer.window as W; import suffer.ui.liquid.background as B; import tempfile\n"
                "app(); c = make_context(Path(tempfile.mkdtemp()), background='video'); w = W.MainWindow(c); w.show(); pump(150); print(B.HAVE_MULTIMEDIA, w.bg.status().state, w.bg.surface.kind); w.close()")
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT / "tests", env={**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "tests")])}, capture_output=True, text=True, timeout=60); self.assertEqual(r.stdout.split(), ["False", "image", "software"], r.stderr[-800:]); self.assertEqual(r.returncode, 0)

    def test_brightness_measure(self):
        for grey in (0, 128, 255): im = QImage(400, 200, QImage.Format.Format_RGB32); im.fill(QColor(grey, grey, grey)); self.assertAlmostEqual(B.brightness(im), grey / 255, 1)
        self.assertEqual(B.brightness(QImage()), 0)

    def test_software_surface_darkens_bright_pictures(self):
        s = self.keep(B.PaintSurface(None)); s.resize(320, 180); im = QImage(320, 180, QImage.Format.Format_RGB32); im.fill(QColor("white")); s.set_backdrop(im); from suffer.ui.liquid import contrast as C; self.assertAlmostEqual(s.veil, C.required_veil(1.0), 2); self.assertLessEqual(picture(s).pixelColor(160, 175).lightnessF(), C.brightest_backdrop() + .03)

    def test_pictures_keep_their_aspect_ratio(self):
        for size, area in ((QSize(1920, 1080), QRectF(0, 0, 1240, 760)), (QSize(1080, 1920), QRectF(0, 0, 1600, 400)), (QSize(100, 100), QRectF(0, 0, 50, 300))):
            r = B.PaintSurface._cover(size, area); self.assertAlmostEqual(r.width() / r.height(), size.width() / size.height(), 3); self.assertGreaterEqual(r.width() + .01, area.width()); self.assertGreaterEqual(r.height() + .01, area.height()); self.assertEqual(r.center(), area.center())


@needs_media
class PauseTests(EngineTest):
    def test_pause_stops_everything_and_resume_continues(self):
        bg = self.engine(self.folder("clip-1.mp4", "clip-2.mp4"), interval_s=30); until(lambda: bg.status().state == "video", 10); pl = bg.slots[bg._active].player; S = pl.PlaybackState; pump(150); bg.pause(); left = bg._left; self.assertTrue(0 < left <= 30_000); self.assertEqual((bg.isPaused(), pl.playbackState(), bg._interval.isActive()), (True, S.PausedState, False)); pump(200)
        bg.resume(); self.assertEqual(pl.playbackState(), S.PlayingState); self.assertAlmostEqual(bg._interval.remainingTime(), left, delta=400); self.assertEqual(bg.status().file, "clip-1.mp4")

    def test_paused_while_loading_does_not_condemn_the_file(self):
        with mock.patch.object(B, "FIRST_FRAME_MS", 200):
            bg = self.engine(self.folder("clip-1.mp4"), interval_s=30); bg.pause(); pump(700); self.assertEqual(bg.playlist.bad, {}); bg.resume(); until(lambda: bg.status().state == "video", 8)

    def test_pause_in_the_middle_of_a_crossfade(self):
        Motion.enabled = True; bg = self.engine(self.folder("clip-1.mp4", "clip-2.mp4"), fade=900, interval_s=1.2); until(lambda: bg.decoders() == 2 and bg._fade.running and .1 < bg._fade.value < .9, 12); bg.pause(); v = bg._fade.value; pump(200); self.assertAlmostEqual(bg._fade.value, v, delta=.05); bg.resume(); until(lambda: self.seen[-1:] == ["clip-2.mp4"], 6); self.assertEqual(bg.decoders(), 1)

    def test_next_video_that_gets_ready_while_paused_waits(self):
        Motion.enabled = True; bg = self.engine(self.folder("clip-1.mp4", "clip-2.mp4"), interval_s=1.0); until(lambda: bg.status().state == "video" and not bg._fade.running, 10); until(lambda: bg.decoders() == 2, 6); bg.pause(); pump(500)
        self.assertEqual((bg.status().file, bg.surface._mix[bg._active]), ("clip-1.mp4", 1.0), "nothing moves while paused"); bg.resume(); until(lambda: self.seen[-1:] == ["clip-2.mp4"], 6)

    def test_sleeps_after_a_while_and_wakes_up_with_the_same_video(self):
        with mock.patch.object(B, "SLEEP_MS", 150): bg = self.engine(self.folder("clip-1.mp4", "clip-2.mp4"), interval_s=1.0)
        until(lambda: bg.status().file == "clip-2.mp4", 10); pump(150); before = picture(bg); bg.pause(); until(bg.isAsleep, 5); self.assertEqual((bg.decoders(), [s.player.source().isEmpty() for s in bg.slots]), (0, [True, True]), "both files are closed"); after = picture(bg)
        for x, y in ((40, 160), (250, 160), (300, 120)): a, b = before.pixelColor(x, y), after.pixelColor(x, y); self.assertLess(max(abs(a.red() - b.red()), abs(a.green() - b.green()), abs(a.blue() - b.blue())), 24, "the last picture stays")
        self.assertEqual(bg.status().state, "video"); self.seen.clear(); bg.resume(); self.assertFalse(bg.isAsleep()); until(lambda: self.seen, 8); self.assertEqual(self.seen[0], "clip-2.mp4"); until(lambda: "clip-1.mp4" in self.seen, 8)

    def test_short_pauses_do_not_close_the_video(self): bg = self.engine(self.folder("clip-1.mp4"), interval_s=30); until(lambda: bg.status().state == "video", 10); bg.pause(); pump(200); self.assertFalse(bg.isAsleep()); bg.resume(); self.assertFalse(bg._sleep.isActive()); self.assertEqual(bg.decoders(), 1)

    def test_file_that_disappears_while_asleep(self):
        with mock.patch.object(B, "SLEEP_MS", 100): bg = self.engine(self.folder("clip-1.mp4"), interval_s=30)
        until(lambda: bg.status().state == "video", 10); bg.pause(); until(bg.isAsleep, 5); (self.tmp / "videos" / "clip-1.mp4").unlink(); bg.resume(); until(lambda: bg.status().state == "image", 10); self.assertIn("no playable video", bg.status().reason)

    def test_activity_follows_the_window_and_the_application(self):
        bg = self.engine(self.folder("clip-1.mp4"), interval_s=30); w = bg.window(); A = Qt.ApplicationState
        with mock.patch.object(B.QGuiApplication, "applicationState", return_value=A.ApplicationActive): bg.update_activity(); self.assertFalse(bg.isPaused()); w.hide(); bg.update_activity(); self.assertTrue(bg.isPaused()); w.show(); bg.update_activity(); self.assertFalse(bg.isPaused())
        with mock.patch.object(B.QGuiApplication, "applicationState", return_value=A.ApplicationInactive): bg.update_activity(); self.assertTrue(bg.isPaused(), "another program is in front, for example the game")

    def test_release_frees_players_even_during_a_crossfade(self):
        Motion.enabled = True; bg = self.engine(self.folder("clip-1.mp4", "clip-2.mp4"), fade=900); until(lambda: bg.decoders() == 2, 12); bg.release(); bg.release(); self.assertEqual((bg.decoders(), [s.player for s in bg.slots], bg._interval.isActive()), (0, [None, None], False)); bg.set_glow(1, 1, 1); bg.pause(); bg.resume(); pump(200)


@needs_media
class SoftwareSurfaceTests(EngineTest):
    def test_too_slow_is_reported_once_the_window_cannot_keep_up(self):
        s = self.keep(B.PaintSurface(None)); hits = []; s.tooSlow.connect(lambda: hits.append(1)); clock = [100.0]
        with mock.patch.object(B.time, "perf_counter", side_effect=lambda: clock[0]):
            for _ in range(200): clock[0] += .03; s._watch()
            self.assertEqual(hits, [])
            for _ in range(200): clock[0] += .15; s._watch()
        self.assertTrue(hits)

    def test_frames_reach_the_screen(self):
        bg = self.engine(self.folder("clip-1.mp4"), interval_s=30); until(lambda: bg.status().state == "video" and bg.surface._frames[bg._active] is not None, 10); c = picture(bg).pixelColor(250, 150); self.assertGreater(c.blue(), c.red(), "clip-1 is blue")


if __name__ == "__main__":
    unittest.main()
