"""Shared by the GUI tests. Everything runs on Qt's invisible "offscreen" platform and in temporary folders: the user's real
~/.suffer_launcher is never read or written."""
from __future__ import annotations
import json, os, sys, tempfile, time, unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false;qt.multimedia.*=false")
if os.name == "nt":
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QImage, QPainter, QRegion
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget
except ImportError as e:                       # the other tests need no Qt at all
    raise unittest.SkipTest(f"PySide6 is not available: {e}")
from suffer.ui.anim import Motion
from suffer.ui.liquid.theme import install, theme

ROOT = Path(__file__).resolve().parent.parent
VIDEOS = Path(__file__).resolve().parent / "fixtures" / "videos"


def app() -> QApplication:
    a = QApplication.instance()
    if a is None:
        a = QApplication(["tests"])
        a.setQuitOnLastWindowClosed(False)
        install(a)
    return a


def pump(ms: int = 0) -> None:
    """Run the event loop for a while (0 = just what is pending)."""
    end = time.monotonic() + ms / 1000
    while True:
        app().processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(.004)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def until(condition, timeout: float = 8.0, what: str = "") -> None:
    end = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > end:
            raise AssertionError(f"timed out after {timeout} s: {what or condition}")
        app().processEvents(); time.sleep(.004)


def picture(w: QWidget) -> QImage:
    """What a widget paints, on a transparent background."""
    img = QImage(w.size(), QImage.Format.Format_ARGB32_Premultiplied); img.fill(Qt.GlobalColor.transparent)
    w.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
    return img


def make_context(tmp: Path, instances: int = 2, **settings):
    """An AppContext with its own user folder. Quiet by default: no video, no animations."""
    from suffer.app_context import AppContext
    from suffer.core.instances import Instance
    user = tmp / "user"; user.mkdir(parents=True, exist_ok=True)
    data = {"game_dir": str(tmp / "minecraft"), "background": "static", "animations": False, "theme": "liquid_blackhole", **settings}
    if data["theme"] is None:                  # a settings file from before phase 9
        del data["theme"]
    (user / "settings.json").write_text(json.dumps(data), encoding="utf-8")
    ctx = AppContext(user)
    for i in range(instances):
        ctx.add_instance(Instance(f"World {i + 1}", "1.21.4", ("Fabric", "Vanilla", "Forge", "NeoForge", "Quilt")[i % 5]))
    return ctx


class GuiTest(unittest.TestCase):
    def setUp(self):
        app()
        self._dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.tmp = Path(self._dir.name)
        Motion.enabled, Motion.performance = False, "quality"
        theme.configure("liquid_blackhole", 100)
        self._keep: list = []

    def tearDown(self):
        for w in reversed(self._keep):
            try:
                w.close() if hasattr(w, "pages") else getattr(w, "release", lambda: None)()
                w.hide(); w.deleteLater()
            except RuntimeError:
                pass
        self._keep.clear(); pump(); Motion.enabled = False; self._dir.cleanup()

    def keep(self, w):
        """Hide and delete the widget after the test."""
        self._keep.append(w)
        return w

    def shown(self, w, size=None):
        self.keep(w)
        if size:
            w.resize(*size)
        w.show(); pump()
        return w


__all__ = ["GuiTest", "Motion", "Path", "QImage", "QPainter", "QPoint", "QPointF", "QTest", "QWidget", "Qt", "ROOT", "VIDEOS", "app", "make_context", "picture", "pump", "theme", "until"]
