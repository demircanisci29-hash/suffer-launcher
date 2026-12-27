from __future__ import annotations
import sys
from typing import Callable
from PySide6.QtCore import QObject, QTimer, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QGuiApplication


def prefers_reduced_motion() -> bool:
    """True if the user turned animations off in the operating system."""
    app = QGuiApplication.instance()
    if isinstance(app, QGuiApplication):
        hints = app.styleHints()                         # keep both wrappers alive: the inner object belongs to the outer one
        access = hints.accessibility() if hasattr(hints, "accessibility") else None
        if hasattr(access, "motionPreference"):          # newer Qt versions report it on every platform
            return "reduce" in access.motionPreference().name.lower()
    if sys.platform == "win32":
        import ctypes
        on = ctypes.c_int(1)
        if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0):       # SPI_GETCLIENTAREAANIMATION
            return not on.value
    return False


def later(ms: int, owner: QObject, fn: Callable[[], None]) -> None:
    """Call `fn` once after `ms` milliseconds, unless `owner` has been deleted by then."""
    t = QTimer(owner)
    t.setSingleShot(True)
    t.timeout.connect(fn)
    t.timeout.connect(t.deleteLater)
    t.start(ms)


class Motion:
    """Global switches (Settings -> Appearance). When `enabled` is off every tween jumps to its end instantly."""
    enabled = True
    performance = "quality"                              # quality | balanced | low

    @classmethod
    def configure(cls, animations: bool, performance: str = "quality") -> None:
        cls.enabled = bool(animations) and not prefers_reduced_motion()
        cls.performance = performance

    @classmethod
    def light_on_glass(cls) -> bool:
        """The highlight that follows the pointer across a glass surface repaints that surface: full quality only."""
        return cls.performance == "quality"


class Tween(QObject):
    """Animates a float towards a target and reports every step through `on_value`.

    One QVariantAnimation per tween, reused for its whole life: `to()` can be called at any moment and continues from the current
    value, so animations are interruptible and never pile up."""

    def __init__(self, parent: QObject, on_value: Callable[[float], None], duration: int = 160,
                 easing: QEasingCurve.Type = QEasingCurve.Type.OutCubic, initial: float = 0.0,
                 on_done: Callable[[], None] | None = None):
        super().__init__(parent)
        self.value = float(initial)
        self.target = float(initial)
        self._cb = on_value
        self._done = on_done
        self._dur = duration
        self._anim = QVariantAnimation(self)
        self._anim.setEasingCurve(easing)
        self._anim.valueChanged.connect(self._step)
        self._anim.finished.connect(self._finished)

    @property
    def running(self) -> bool:
        return self._anim.state() == QVariantAnimation.State.Running

    def _step(self, v):
        self.value = float(v)
        self._cb(self.value)

    def _finished(self):
        if self._done is not None:
            self._done()

    def to(self, target: float, duration: int | None = None):
        target = float(target)
        if self.running and target == self.target:
            return                                       # already on its way
        self._anim.stop()
        if not Motion.enabled or abs(target - self.value) < 1e-4:
            self.jump(target)
            self._finished()
            return
        self.target = target
        self._anim.setDuration(duration or self._dur)
        self._anim.setStartValue(self.value)
        self._anim.setEndValue(target)
        self._anim.start()

    def jump(self, value: float):
        self._anim.stop()
        self.value = self.target = float(value)
        self._cb(self.value)

    def pause(self):
        if self.running:
            self._anim.pause()

    def resume(self):
        if self._anim.state() == QVariantAnimation.State.Paused:
            self._anim.resume()
