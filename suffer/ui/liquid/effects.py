"""Shared effects: one light that follows the pointer, and cheap painting while the window is being resized."""
from __future__ import annotations
import weakref
from typing import Callable

from PySide6.QtCore import QEvent, QObject, QPointF, QTimer
from PySide6.QtWidgets import QWidget

from ..anim import Motion, Tween
from .tokens import Timing

AMBIENT, OVER_GLASS = 0.58, 1.0                       # strength of the light over open space and over glass


class PointerLight(QObject):
    """The light around the mouse pointer. There is exactly one per window, and it does no work while the pointer rests.

    It watches the mouse events of the *native window* and never consumes them, so no widget needs mouse tracking and clicks are
    not affected. It drives two things: the ambient glow, which the background draws behind the glass (no widget repaints), and -
    in full quality - the highlight on the single glass surface under the pointer."""

    def __init__(self, window: QWidget, ambient: Callable[[float, float, float], None]):
        super().__init__(window)
        self._win, self._ambient = window, ambient
        self.enabled = True
        self._handle = None
        self._target, self._pos = QPointF(-500, -500), QPointF(-500, -500)
        self._inside = False
        self._surface: weakref.ref | None = None
        self._strength = Tween(self, lambda _v: self._emit(), Timing.LIGHT)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    @property
    def active(self) -> bool:
        """True while something moves (tests use it to prove that the light goes to sleep)."""
        return self._timer.isActive() or self._strength.running

    def attach(self) -> None:
        """Call when the window is shown: the native window exists only then (and can be replaced later)."""
        h = self._win.windowHandle()
        if h is not None and h is not self._handle:
            self._handle = h
            h.installEventFilter(self)

    def set_enabled(self, on: bool) -> None:
        self.enabled = on
        if not on:
            self._leave()

    def eventFilter(self, _obj, e) -> bool:
        t = e.type()
        if t == QEvent.Type.MouseMove:
            if self.enabled:
                self.move(e.position())
        elif t in (QEvent.Type.Leave, QEvent.Type.Hide, QEvent.Type.FocusOut) and self._inside:
            self._leave()
        return False                                     # only look, never take

    # ------------------------------------------------------------ movement
    def move(self, pos: QPointF) -> None:
        self._target = QPointF(pos)
        if not self._inside:
            self._inside = True
            self._pos = QPointF(pos)                     # appears where the pointer enters instead of flying in
        if Motion.enabled:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._pos = QPointF(pos)
            self._place()

    def _leave(self) -> None:
        self._inside = False
        self._timer.stop()
        self._strength.to(0.0)
        self._light_surface(None)

    def _tick(self) -> None:
        d = self._target - self._pos
        if abs(d.x()) + abs(d.y()) < .6:
            self._pos = QPointF(self._target)
            self._timer.stop()
        else:
            self._pos += d * .28                         # the light trails the pointer softly
        self._place()

    def _place(self) -> None:
        s = self._find_surface()
        self._strength.to(OVER_GLASS if s is not None else AMBIENT)
        self._emit()
        self._light_surface(s if Motion.light_on_glass() else None)

    def _emit(self) -> None:
        self._ambient(self._pos.x(), self._pos.y(), self._strength.value)

    def _find_surface(self):
        w = self._win.childAt(self._target.toPoint())
        while w is not None and w is not self._win:
            if getattr(w, "takes_light", False):
                return w
            w = w.parentWidget()
        return None

    def _light_surface(self, s) -> None:
        old = self._surface() if self._surface else None
        if old is not None and old is not s:
            old.set_light(None)
        self._surface = weakref.ref(s) if s is not None else None
        if s is not None:
            s.set_light(QPointF(s.mapFrom(self._win, self._pos.toPoint())))


class LiveResize:
    """While the user drags the window edge, surfaces stretch their last pixmap; the exact one is drawn when the size settles."""
    active = False
    _surfaces: "weakref.WeakSet[QWidget]" = weakref.WeakSet()
    _timer: QTimer | None = None

    @classmethod
    def touch(cls, owner: QObject) -> None:
        cls.active = True
        if cls._timer is None:
            cls._timer = QTimer(owner)
            cls._timer.setSingleShot(True)
            cls._timer.setInterval(110)
            cls._timer.timeout.connect(cls._settle)
            owner.destroyed.connect(cls._forget)
        cls._timer.start()

    @classmethod
    def stretched(cls, w: QWidget) -> None:
        cls._surfaces.add(w)

    @classmethod
    def _settle(cls) -> None:
        cls.active = False
        todo, cls._surfaces = list(cls._surfaces), weakref.WeakSet()
        for w in todo:
            try:
                w.update()
            except RuntimeError:                         # deleted meanwhile
                pass

    @classmethod
    def _forget(cls, *_):
        cls._timer, cls.active = None, False


__all__ = ["AMBIENT", "OVER_GLASS", "LiveResize", "Motion", "PointerLight", "Tween"]
