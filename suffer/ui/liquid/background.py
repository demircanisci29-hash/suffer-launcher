"""The black hole background: a playlist of videos with crossfades, a still image, or a painted dark gradient.

Two surfaces can show it:
  * `GpuSurface`    a Qt Quick scene (BlackHoleScene.qml). Decoded frames stay on the graphics card and the widgets above are not
                    repainted when the video moves. This is the normal case.
  * `PaintSurface`  plain QPainter, for systems without Qt Quick or a usable graphics driver. Every frame repaints the window.
`BlackHoleBackground` contains everything else (playlist, transitions, fallbacks, pausing) and does not care which one is used.
Only one video is decoded at a time, except during a crossfade.

Rules learned from measuring (see PHASE9_TECHNICAL_REPORT.md), please keep them:
  * never call QVideoFrame.toImage() / map() for hardware frames on the GUI thread: 100 ms and more per call;
  * never close a video while another one plays: the driver tears the decoder down for about 300 ms. Park it (pause) instead.
    While everything is paused, closing takes 10 ms - and frees about 100 MB, so that is done when the launcher sleeps."""
from __future__ import annotations
import logging
import os
import random
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QImageReader, QLinearGradient, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

from ...paths import BLACKHOLE_STILL, BLACKHOLE_VIDEO_DIR
from ..anim import later
from .contrast import required_limit, required_veil
from .effects import Tween
from .painter import light_sprite
from .playlist import Playlist, discover
from .theme import theme
from .tokens import Timing

try:
    from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
    HAVE_MULTIMEDIA = True
except ImportError:                                      # the launcher works without it: still image or gradient
    QMediaPlayer = QVideoSink = None
    HAVE_MULTIMEDIA = False

log = logging.getLogger(__name__)
FIRST_FRAME_MS = 7000                                    # a file that shows nothing within this time counts as broken
SLEEP_MS = 8000                                          # paused for this long (usually because Minecraft runs): close the videos, too
GLOW = 320                                               # radius of the pointer light


@dataclass(frozen=True)
class BackgroundConfig:
    mode: str = "video"                                  # video | static | procedural
    fallback: str = "static"                             # static | procedural: shown while there is no video
    folder: Path = BLACKHOLE_VIDEO_DIR
    interval_s: float = 10.0
    crossfade: bool = True
    low_power: bool = False                              # never decode two videos at once

    @classmethod
    def from_settings(cls, s) -> "BackgroundConfig":
        return cls(s.background, s.background_fallback, Path(s.background_dir) if s.background_dir else BLACKHOLE_VIDEO_DIR,
                   float(s.background_interval_s), bool(s.background_crossfade), s.performance_mode == "low")


@dataclass(frozen=True)
class BackgroundStatus:
    state: str                                           # loading | video | image | gradient
    file: str = ""
    playable: int = 0
    total: int = 0
    problems: tuple[tuple[str, str], ...] = ()           # (file name, reason)
    reason: str = ""                                     # why no video is shown although it is switched on

    def text(self) -> str:
        t = {"loading": "Loading the background…", "video": f"Playing {self.file}  ·  {self.playable} video{'s' if self.playable != 1 else ''} in the playlist",
             "image": "Showing the still image", "gradient": "Showing the dark gradient"}[self.state]
        if self.reason:
            t += f"  ·  {self.reason}"
        if self.problems:
            t += "\nCannot be played: " + ", ".join(f"{n} ({why})" for n, why in self.problems[:4])
        return t


# ---------------------------------------------------------------- pictures
def brightness(img: QImage) -> float:
    """How bright the bright areas of a picture are (0..1): the 95th percentile of a coarse, averaged grid."""
    if img.isNull():
        return 0.0
    small = img.scaled(128, 72, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
    small = small.scaled(32, 18, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_Grayscale8)
    data, line = bytes(small.constBits()), small.bytesPerLine()
    cells = sorted(v for y in range(small.height()) for v in data[y * line:y * line + small.width()])
    return cells[int(len(cells) * .95)] / 255


def space_image(w: int = 1600, h: int = 900) -> QImage:
    """The painted fallback: a dark gradient with faint nebulae and stars. Needs no file."""
    img = QImage(w, h, QImage.Format.Format_RGB32)
    p = QPainter(img)
    g = QLinearGradient(0, 0, w * .35, h)
    for t, role in ((0, "bg2"), (.5, "bg1"), (1, "bg0")):
        g.setColorAt(t, theme.color(role))
    p.fillRect(img.rect(), g)
    for x, y, r, role, a in ((.18, .10, .62, "deep", .42), (.86, .84, .58, "accent2", .20), (.62, .30, .42, "accent", .17), (.05, .95, .40, "deep", .26)):
        n = QRadialGradient(QPointF(w * x, h * y), w * r)
        n.setColorAt(0, theme.color(role, a)); n.setColorAt(.45, theme.color(role, a * .36)); n.setColorAt(1, theme.color(role, 0))
        p.fillRect(img.rect(), n)
    p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
    rnd = random.Random(9)
    for _ in range(int(w * h / 5200)):
        a = rnd.random() ** 3
        c = QColor(226, 224, 255); c.setAlphaF(.12 + .8 * a)
        p.setBrush(c); s = .5 + 1.1 * a
        p.drawEllipse(QPointF(rnd.random() * w, rnd.random() * h), s, s)
    p.end()
    return img


def still_image() -> QImage:
    r = QImageReader(str(BLACKHOLE_STILL))
    return r.read() if r.canRead() else QImage()


# ---------------------------------------------------------------- software surface
class PaintSurface(QWidget):
    kind = "software"
    tooSlow = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.sinks = [QVideoSink(self), QVideoSink(self)] if HAVE_MULTIMEDIA else [None, None]
        self._frames: list[QImage | None] = [None, None]
        self._mix, self._top = [0.0, 0.0], 0
        self._backdrop, self._scaled = QImage(), QPixmap()
        self._glow = (0.0, 0.0, 0.0)
        self.veil = self._veil_goal = .3                  # darkness over the picture, follows its brightness
        self._count, self._last = 0, 0.0
        self._painted, self._ema, self._n = 0.0, 0.0, 0
        if HAVE_MULTIMEDIA:
            self.sinks[0].videoFrameChanged.connect(self._frame_a); self.sinks[1].videoFrameChanged.connect(self._frame_b)

    def _frame_a(self, f): self._frame(0, f)
    def _frame_b(self, f): self._frame(1, f)

    def _frame(self, i: int, frame) -> None:
        now = time.perf_counter()
        if self._mix[i] <= 0 or not frame.isValid() or now - self._last < .030:         # invisible or faster than ~30 per second
            return
        self._last = now
        img = self._frames[i] = frame.toImage()           # software decoding: the frame is already in main memory
        self._count += 1
        if self._count % 12 == 1:
            self._veil_goal = required_veil(brightness(img), theme.intensity, theme.palette)
        self.veil += (self._veil_goal - self.veil) * .10
        self.update()

    def set_layers(self, top: int, mix_a: float, mix_b: float) -> None:
        self._top, self._mix = top, [mix_a, mix_b]
        for i in (0, 1):
            if self._mix[i] <= 0:
                self._frames[i] = None
            elif self._frames[i] is None and self.sinks[i] is not None and self.sinks[i].videoFrame().isValid():
                self._frames[i] = self.sinks[i].videoFrame().toImage()
        self.update()

    def freeze(self, i: int, got) -> None:
        """Hand the picture of layer i to `got`."""
        got(self._frames[i] or QImage())

    def set_backdrop(self, img: QImage) -> None:
        self._backdrop, self._scaled = img, QPixmap()
        self._veil_goal = required_veil(brightness(img), theme.intensity, theme.palette)
        if self._mix == [0.0, 0.0]:
            self.veil = self._veil_goal
        self.update()

    def set_glow(self, x: float, y: float, strength: float) -> None:
        old, self._glow = self._glow, (x, y, strength)
        for a, b, s in (old, self._glow):
            if s > .004:
                self.update(int(a) - GLOW, int(b) - GLOW, GLOW * 2, GLOW * 2)

    def refresh_theme(self) -> None:
        self.set_backdrop(self._backdrop)

    def reset_clock(self) -> None:
        self._ema, self._n = 0.0, 0

    @staticmethod
    def _cover(size: QSize, r: QRectF) -> QRectF:
        k = max(r.width() / max(1, size.width()), r.height() / max(1, size.height()))
        w, h = size.width() * k, size.height() * k
        return QRectF(r.center().x() - w / 2, r.center().y() - h / 2, w, h)

    def _paint_backdrop(self, p: QPainter, r: QRectF) -> None:
        if self._backdrop.isNull():
            p.fillRect(r, theme.color("bg0")); return
        if self._scaled.isNull() or self._scaled.deviceIndependentSize().toSize() != self.size():
            d = self.devicePixelRatioF()                  # scaled once per window size
            pm = QPixmap((self.size() * d).expandedTo(QSize(1, 1))); pm.setDevicePixelRatio(d)
            q = QPainter(pm); q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            q.drawImage(self._cover(self._backdrop.size(), r), self._backdrop); q.end()
            self._scaled = pm
        p.drawPixmap(0, 0, self._scaled)

    def paintEvent(self, _):
        p, r = QPainter(self), QRectF(self.rect())
        live = [i for i in (1 - self._top, self._top) if self._mix[i] > 0 and self._frames[i] is not None]
        if not any(self._mix[i] >= 1 for i in live):
            self._paint_backdrop(p, r)
        for i in live:
            p.setOpacity(self._mix[i]); p.drawImage(self._cover(self._frames[i].size(), r), self._frames[i])
        p.setOpacity(1.0)
        p.fillRect(r, theme.color("bg0", self.veil))
        g = QLinearGradient(0, 0, 0, 190)                 # shade behind the title bar and the page titles
        for t, a in ((0, .69), (.6, .47), (1, 0)):
            g.setColorAt(t, theme.color("bg0", a))
        p.fillRect(QRectF(0, 0, r.width(), 190), g)
        x, y, s = self._glow
        if s > .004:
            p.setOpacity(s); p.drawPixmap(QPointF(x - GLOW, y - GLOW), light_sprite(GLOW, self.devicePixelRatioF()))
        p.end()
        if live:
            self._watch()

    def _watch(self) -> None:
        """If the window cannot keep up with the video for a few seconds, ask for a still background."""
        now = time.perf_counter()
        dt, self._painted = now - self._painted, now
        if 0 < dt < .5:
            self._ema = dt if not self._ema else self._ema * .9 + dt * .1
            self._n += 1
            if self._n > 90 and self._ema > .085:
                self._n = 0; self.tooSlow.emit()

    def release(self) -> None:
        for s, f in zip(self.sinks, (self._frame_a, self._frame_b)):
            if s is not None:
                try:
                    s.videoFrameChanged.disconnect(f)
                except (RuntimeError, TypeError):
                    pass
        self._frames = [None, None]


# ---------------------------------------------------------------- GPU surface
def make_gpu_surface(parent: QWidget) -> QWidget | None:
    """The Qt Quick surface, or None (with the reason in the log) if this system cannot run it."""
    choice = os.environ.get("SUFFER_BACKGROUND_SURFACE", "").lower()                     # for diagnosis: gpu | software
    if choice == "software" or not HAVE_MULTIMEDIA or (choice != "gpu" and QGuiApplication.platformName() in ("offscreen", "minimal", "vnc")):
        return None
    try:
        from PySide6.QtQuick import QQuickImageProvider, QQuickItem
        from PySide6.QtQuickWidgets import QQuickWidget
    except ImportError as e:
        log.warning("Qt Quick is not available (%s); painting the background in software", e)
        return None

    class Images(QQuickImageProvider):
        def __init__(self):
            super().__init__(QQuickImageProvider.ImageType.Image)
            self.pics: dict[str, QImage] = {}

        def requestImage(self, name, _size, _requested):
            return self.pics.get(name.split("/")[0], QImage(1, 1, QImage.Format.Format_ARGB32_Premultiplied))

    class GpuSurface(QQuickWidget):
        kind = "gpu"
        broken = Signal(str)

        def __init__(self, owner: QWidget):
            super().__init__(owner)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus); self.setAcceptDrops(False)
            self.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
            self.setClearColor(theme.color("bg0"))
            self._images, self._rev = Images(), 0
            self.engine().addImageProvider("liquid", self._images)
            self.sceneGraphError.connect(self._scene_error)
            self.setSource(QUrl.fromLocalFile(str(Path(__file__).with_name("BlackHoleScene.qml"))))
            self.root = self.rootObject()
            if self.root is None:
                raise RuntimeError("; ".join(e.toString() for e in self.errors()) or "the scene could not be loaded")
            self.sinks = [self.root.property("sinkA"), self.root.property("sinkB")]
            self.refresh_theme()

        def _scene_error(self, _code, message: str) -> None:
            self.broken.emit(message)

        def _picture(self, prop: str, name: str, img: QImage) -> None:
            self._rev += 1
            self._images.pics[name] = img
            self.root.setProperty(prop, "" if img.isNull() else f"image://liquid/{name}/{self._rev}")

        def set_layers(self, top: int, mix_a: float, mix_b: float) -> None:
            self.root.setProperty("topB", top == 1); self.root.setProperty("mixA", mix_a); self.root.setProperty("mixB", mix_b)

        def freeze(self, i: int, got) -> None:
            """Copy the picture of layer i on the graphics card; `got` is called when it is ready. A window that is not drawn
            (minimised) never delivers it, so `got` is called with an empty picture after a second."""
            item = self.root.findChild(QQuickItem, "videoB" if i else "videoA")
            shot = item.grabToImage() if item is not None else None

            def finish(img: QImage) -> None:
                nonlocal shot
                if shot is not None:
                    shot = None
                    got(img)
            if shot is not None:
                shot.ready.connect(lambda: finish(shot.image() if shot is not None else QImage()))
            later(1000, self, lambda: finish(QImage()))

        def set_backdrop(self, img: QImage) -> None:
            self._picture("backdrop", "backdrop", img)

        def set_glow(self, x: float, y: float, strength: float) -> None:
            self.root.setProperty("glowX", x); self.root.setProperty("glowY", y); self.root.setProperty("glowStrength", strength)

        def refresh_theme(self) -> None:
            self.root.setProperty("limit", required_limit(theme.intensity, theme.palette))
            accent = theme.color("accent"); top = max(accent.redF(), accent.greenF(), accent.blueF())
            self.root.setProperty("tint", QColor.fromRgbF(accent.redF() / top, accent.greenF() / top, accent.blueF() / top))
            self.root.setProperty("veil", required_veil(1.0, theme.intensity, theme.palette))
            self.root.setProperty("glowSize", GLOW * 2)
            self._picture("glow", "glow", light_sprite(GLOW, 1.0).toImage())

        def reset_clock(self) -> None:
            pass

        def release(self) -> None:
            self.root = None
            self.setSource(QUrl())

    try:
        return GpuSurface(parent)
    except Exception as e:  # noqa: BLE001 - a graphics problem must never stop the launcher
        log.warning("the GPU background cannot be used (%s); painting it in software", e)
        return None


# ---------------------------------------------------------------- one decoder
class VideoSlot(QObject):
    """One media player feeding one layer. Loading, first-frame detection, errors and release."""
    ready = Signal(int)
    failed = Signal(int, str)

    def __init__(self, index: int, sink, parent: QObject):
        super().__init__(parent)
        self.index, self.sink, self.path = index, sink, None
        self._waiting = False
        self._want_play = True
        self._run = 0                                     # changes with every load/stop: late events of an old file are ignored
        self._failed_run = -1
        self.player = None
        self._dog = QTimer(self); self._dog.setSingleShot(True); self._dog.setInterval(FIRST_FRAME_MS); self._dog.timeout.connect(self._too_late)

    @property
    def busy(self) -> bool:
        """Decoding right now (or about to). A parked player is not."""
        return self.path is not None

    def _make(self) -> None:
        self.player = QMediaPlayer(self)                  # no audio output on purpose: the background is silent
        self.player.setVideoSink(self.sink)
        self.player.setLoops(QMediaPlayer.Loops.Infinite)
        self.player.errorOccurred.connect(self._error)
        self.player.mediaStatusChanged.connect(self._status)

    def load(self, path: Path, play: bool = True) -> None:
        self._stop_waiting()
        self._run += 1
        if self.player is None:
            self._make()
        self.path, self._waiting, self._want_play = path, True, play
        self.sink.videoFrameChanged.connect(self._frame)
        if play:
            self._dog.start()
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play() if play else self.player.pause()

    def _frame(self, frame) -> None:
        if self._waiting and frame.isValid():
            self._stop_waiting()
            self.ready.emit(self.index)

    def _stop_waiting(self) -> None:
        if self._waiting:
            self._waiting = False
            self._dog.stop()
            try:
                self.sink.videoFrameChanged.disconnect(self._frame)           # no Python code per frame while it plays
            except (RuntimeError, TypeError):
                pass

    def _fail(self, why: str) -> None:
        """Report a broken file once. Deferred, because the player still sends events about it (an error is followed by
        "invalid media") and those must not be blamed on the file that is loaded next."""
        if self.path is not None and self._failed_run != self._run:
            self._failed_run = self._run
            self._stop_waiting()
            later(0, self, lambda run=self._run: self._report(run, why))

    def _report(self, run: int, why: str) -> None:
        if run == self._run and self.path is not None:
            self.failed.emit(self.index, why)

    def _error(self, _code, text: str) -> None:
        self._fail(text or "unknown error")

    def _status(self, st) -> None:
        S = QMediaPlayer.MediaStatus
        if st == S.InvalidMedia:
            self._fail("not a playable video")
        elif st in (S.LoadedMedia, S.BufferedMedia) and self.path is not None:
            if not self.player.hasVideo():
                self._fail("no video track")
            elif self.player.activeAudioTrack() != -1:
                self.player.setActiveAudioTrack(-1)       # do not decode sound nobody hears
        elif st == S.EndOfMedia and self.path is not None and self._want_play:
            self.player.setPosition(0); self.player.play()          # in case a backend ignores setLoops

    def _too_late(self) -> None:
        self._fail("no picture")

    def set_playing(self, on: bool) -> None:
        self._want_play = on
        if self.player is not None and self.path is not None:
            self.player.play() if on else self.player.pause()
            if self._waiting:                             # a paused player may show nothing: that does not make the file bad
                self._dog.start() if on else self._dog.stop()

    def park(self) -> None:
        """Stop decoding but keep the file open until the next one is loaded (closing it here would block, see above)."""
        self._stop_waiting()
        self._run += 1
        self.path = None
        if self.player is not None:
            self.player.pause()

    def stop(self) -> None:
        """Stop decoding and close the file."""
        self._stop_waiting()
        self._run += 1
        self.path = None
        if self.player is not None:
            self.player.stop(); self.player.setSource(QUrl())

    def release(self) -> None:
        self.stop()
        if self.player is not None:
            self.player.setVideoSink(None); self.player.deleteLater(); self.player = None


# ---------------------------------------------------------------- the widget
class BlackHoleBackground(QWidget):
    statusChanged = Signal()
    tooSlow = Signal()
    _scanned = Signal(int, object)

    def __init__(self, config: BackgroundConfig = BackgroundConfig(), parent: QWidget | None = None, fade_ms: int = Timing.FADE):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.config, self.fade_ms = config, fade_ms
        self.playlist = Playlist()
        self._state, self._reason = "loading", ""
        self._paused, self._closed, self._scan_id = False, False, 0
        self._active = 0                                  # slot that is (or will be) visible
        self._step = self._after_fade = None              # what the running fade does, and what happens when it ends
        self._pictures: dict[str, QImage] = {}
        self._left = 0                                    # ms left of the interval while paused
        self._ready_later: int | None = None              # a video that became ready while paused: blended in after resume()
        self._asleep = False                              # paused and the videos are closed
        self.surface = make_gpu_surface(self) or PaintSurface(self)
        self._adopt_surface()
        self._fade = Tween(self, self._set_fade, fade_ms, QEasingCurve.Type.InOutSine, on_done=self._fade_done)
        self._interval = QTimer(self); self._interval.setSingleShot(True); self._interval.setTimerType(Qt.TimerType.PreciseTimer); self._interval.timeout.connect(self._advance)
        self._sleep = QTimer(self); self._sleep.setSingleShot(True); self._sleep.setInterval(SLEEP_MS); self._sleep.timeout.connect(self._fall_asleep)
        self._scanned.connect(self._on_scanned)
        theme.changed.connect(self._on_theme)
        self._start()

    # ---- surface
    def _adopt_surface(self) -> None:
        s = self.surface
        s.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        s.setGeometry(self.rect()); s.show()
        self.slots = [VideoSlot(i, s.sinks[i], self) for i in (0, 1)] if HAVE_MULTIMEDIA else []
        for slot in self.slots:
            slot.ready.connect(self._on_ready); slot.failed.connect(self._on_failed)
        if s.kind == "gpu":
            s.broken.connect(self._gpu_broken)
        else:
            s.tooSlow.connect(self.tooSlow)

    def _gpu_broken(self, why: str) -> None:
        log.warning("the graphics driver reported a problem (%s); continuing without the GPU", why)
        later(0, self, self.use_software)     # not from inside the failing render call

    def use_software(self) -> None:
        """Replace the GPU surface (after a driver problem)."""
        if self._closed or self.surface.kind != "gpu":
            return
        self._stop_video()
        for s in self.slots:
            s.release(); s.deleteLater()
        self.surface.release(); self.surface.hide(); self.surface.deleteLater()
        self.surface = PaintSurface(self)
        self._adopt_surface(); self.surface.lower()
        self._start()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.surface.setGeometry(self.rect())

    # ---- public interface
    def status(self) -> BackgroundStatus:
        bad = tuple((p.name, why) for p, why in self.playlist.bad.items())
        cur = self.playlist.current
        return BackgroundStatus(self._state, cur.name if cur and self._state == "video" else "", len(self.playlist.playable()), len(self.playlist.items), bad, self._reason)

    def decoders(self) -> int:
        """How many videos are being decoded right now (1, or 2 during a crossfade)."""
        return sum(s.busy for s in self.slots)

    def apply(self, config: BackgroundConfig) -> None:
        """Take over changed settings; anything that did not change keeps running."""
        old, self.config = self.config, config
        if (config.mode, config.folder) != (old.mode, old.folder):
            self._start()
        elif config.fallback != old.fallback:
            self._show_backdrop()
            if self._state in ("image", "gradient"):
                self._set_state(self._backdrop_kind(), self._reason)
        if config.interval_s != old.interval_s and self._interval.isActive():
            self._arm()

    def refresh_playlist(self) -> None:
        """Read the folder again (files were added, replaced or removed)."""
        if self.config.mode == "video" and self.slots:    # no slots: Qt Multimedia is missing
            self._scan()

    def set_glow(self, x: float, y: float, strength: float) -> None:
        if not self._closed:
            self.surface.set_glow(x, y, strength)

    def pause(self) -> None:
        """Stop all work: decoding, fading, timers. The last picture stays visible."""
        if self._paused or self._closed:
            return
        self._paused = True
        if self._interval.isActive():
            self._left = max(1, self._interval.remainingTime()); self._interval.stop()
        self._fade.pause()
        for s in self.slots:
            s.set_playing(False)
        self._sleep.start()

    def _fall_asleep(self) -> None:
        """Paused for a while: keep the picture, but close the videos. That frees their buffers (about 100 MB) for the game."""
        if self._paused and not self._closed and self._state == "video" and not self._asleep:
            self.surface.freeze(self._active, self._frozen)

    def _frozen(self, img: QImage) -> None:
        if not self._paused or self._closed or self._state != "video" or self._asleep:
            return                                        # woke up in the meantime
        if not img.isNull():
            self.surface.set_backdrop(img)
        self._stop_video()
        self._asleep = True

    def resume(self) -> None:
        if not self._paused or self._closed:
            return
        self._paused = False
        self._sleep.stop()
        self.surface.reset_clock()
        if self._asleep:                                  # open the same video again and fade over from the frozen picture
            self._asleep, self._left = False, 0
            self._load(self._active, self.playlist.current)
            return
        for s in self.slots:
            s.set_playing(True)
        self._fade.resume()
        if self._state == "video" and self._left:
            self._interval.start(self._left)
        self._left = 0
        i, self._ready_later = self._ready_later, None
        if i is not None:
            self._on_ready(i)

    def isPaused(self) -> bool:
        return self._paused

    def isAsleep(self) -> bool:
        return self._asleep

    def update_activity(self) -> None:
        """Run only while somebody can see it: window visible, not minimised, launcher in the foreground."""
        w = self.window()
        front = QGuiApplication.applicationState() == Qt.ApplicationState.ApplicationActive
        self.resume() if (w.isVisible() and not w.isMinimized() and front) else self.pause()

    def release(self) -> None:
        """Close files, stop timers and free the players. The widget only shows its last state afterwards."""
        if self._closed:
            return
        self._closed = True
        self._scan_id += 1
        self._interval.stop(); self._sleep.stop(); self._step = self._after_fade = None; self._fade.pause()
        for s in self.slots:
            s.release()
        self.surface.release()
        try:
            theme.changed.disconnect(self._on_theme)
        except (RuntimeError, TypeError):
            pass

    # ---- start and fallback
    def _start(self) -> None:
        self._stop_video()
        self._show_backdrop()
        if self.config.mode != "video":
            self._fall_back("")
        elif not HAVE_MULTIMEDIA:
            self._fall_back("Qt Multimedia is not installed")
        else:
            self._set_state("loading")
            self._scan()

    def _stop_video(self) -> None:
        self._interval.stop()
        self._step, self._after_fade, self._left, self._ready_later, self._asleep = None, None, 0, None, False
        self._fade.jump(0.0)
        for s in self.slots:
            if s.player is not None:
                s.stop()
        self._layers(0, 0.0, 0.0)

    def _backdrop_kind(self) -> str:
        want = self.config.fallback if self.config.mode == "video" else self.config.mode
        return "image" if want == "static" and not self._picture("image").isNull() else "gradient"

    def _picture(self, kind: str) -> QImage:
        if kind not in self._pictures:
            self._pictures[kind] = still_image() if kind == "image" else space_image()
        return self._pictures[kind]

    def _show_backdrop(self) -> None:
        self.surface.set_backdrop(self._picture(self._backdrop_kind()))

    def _fall_back(self, reason: str) -> None:
        self._stop_video()
        self.playlist.current = None
        self._show_backdrop()
        self._set_state(self._backdrop_kind(), reason)

    def _set_state(self, state: str, reason: str = "") -> None:
        self._state, self._reason = state, reason
        self.statusChanged.emit()

    def _on_theme(self) -> None:
        self._pictures.pop("gradient", None)
        self.surface.refresh_theme()
        self._show_backdrop()

    # ---- playlist
    def _scan(self) -> None:
        """Look for videos on a worker thread: the folder may be on a sleeping disk or a network share."""
        self._scan_id += 1
        threading.Thread(target=self._scan_work, args=(self._scan_id, self.config.folder), daemon=True, name="background-scan").start()

    def _scan_work(self, token: int, folder: Path) -> None:
        items = discover(folder)
        try:
            self._scanned.emit(token, items)
        except RuntimeError:                              # the window was closed meanwhile
            pass

    def _on_scanned(self, token: int, items: list) -> None:
        if token != self._scan_id or self._closed or self.config.mode != "video":
            return
        playing = self.playlist.current if self._state == "video" else None
        self.playlist.load(items)
        if not items:
            self._fall_back("no videos in the folder")
        elif playing is not None and playing in items:
            self._arm(); self.statusChanged.emit()        # keeps playing, only the list is new
        else:
            self._stop_video(); self._set_state("loading"); self._load(self._active, self.playlist.next())

    def _load(self, slot: int, path: Path | None) -> None:
        if path is None:
            self._fall_back("no playable video in the folder" if self.playlist.bad else "no videos in the folder")
        else:
            self.slots[slot].load(path, play=not self._paused)

    # ---- transitions
    def _arm(self) -> None:
        """Start waiting for the next video (only if there is another one)."""
        self._interval.stop(); self._left = 0
        if self._state == "video" and self.playlist.next() is not None:
            ms = max(200, int(self.config.interval_s * 1000))
            if self._paused:
                self._left = ms
            else:
                self._interval.start(ms)

    def _advance(self) -> None:
        nxt = self.playlist.next()
        if nxt is None or self._state != "video":
            return
        if self.config.low_power:                         # one decoder: fade to the backdrop, swap the file, fade in again
            i = self._active
            self._fade_to(lambda t: self._layers(i, *self._pair(i, 1 - t)), lambda: self._load(i, nxt), 320)
        else:
            self._load(1 - self._active, nxt)

    def _on_ready(self, i: int) -> None:
        path = self.slots[i].path
        if self._closed or path is None:
            return
        if self._state == "video" and i != self._active:  # the next video is running below: blend it in on top
            if self._paused:
                self._ready_later = i; return
            old, both = self._active, [1.0, 1.0]

            def step(t):
                both[i] = t
                self._layers(i, *both)

            def done():
                self._active = i
                self._layers(i, *self._pair(i, 1.0))
                self.slots[old].park()                    # two videos are only decoded during the crossfade
                self._playing(path)
            self._fade_to(step, done, self.fade_ms if self.config.crossfade else 0)
        else:
            self._active = i
            self._playing(path)
            self._fade_to(lambda t: self._layers(i, *self._pair(i, t)), self._show_backdrop, min(self.fade_ms, 700))

    @staticmethod
    def _pair(i: int, v: float) -> tuple[float, float]:
        return (v, 0.0) if i == 0 else (0.0, v)

    def _playing(self, path: Path) -> None:
        self.playlist.current = path
        self._set_state("video")
        self._arm()

    def _on_failed(self, i: int, why: str) -> None:
        path = self.slots[i].path
        self.slots[i].stop()
        if path is None or self._closed:
            return
        self.playlist.mark_bad(path, why)
        if self._state == "video" and i != self._active:  # only the next one is broken: the current one plays on
            nxt = self.playlist.next()
            self.statusChanged.emit()
            if nxt is not None:
                self._load(i, nxt)
            return
        if self._state == "video":
            self.playlist.current = path                  # continue after the one that failed
        self._interval.stop()
        self._layers(0, 0.0, 0.0)
        self._set_state("loading")
        self._load(i, self.playlist.next())

    def _fade_to(self, step, done, ms: int) -> None:
        self._step, self._after_fade = step, done
        self._fade.jump(0.0)
        if ms <= 0 or self._paused:
            self._fade.jump(1.0); self._fade_done()
        else:
            self._fade.to(1.0, ms)

    def _set_fade(self, t: float) -> None:
        if self._step is not None:
            self._step(t)

    def _fade_done(self) -> None:
        self._step, done, self._after_fade = None, self._after_fade, None
        if done is not None:
            done()

    def _layers(self, top: int, a: float, b: float) -> None:
        self.surface.set_layers(top, a, b)


__all__ = ["BackgroundConfig", "BackgroundStatus", "BlackHoleBackground", "HAVE_MULTIMEDIA", "PaintSurface", "brightness", "make_gpu_surface", "space_image", "still_image"]
