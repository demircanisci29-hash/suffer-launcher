from __future__ import annotations
import logging
import math
from PySide6.QtCore import Qt, QPoint, QPointF, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QStackedWidget, QWidget
from .anim import Motion
from .liquid.tokens import Timing

log = logging.getLogger(__name__)


def snapshot(w: QWidget) -> QPixmap:
    """Like QWidget.grab(), but see-through: grab() fills the picture with the window colour, which would hide the background."""
    d = w.devicePixelRatioF()
    pm = QPixmap(math.ceil(w.width() * d), math.ceil(w.height() * d))
    pm.setDevicePixelRatio(d)
    pm.fill(Qt.GlobalColor.transparent)
    w.render(pm, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
    return pm


class _Overlay(QWidget):
    """Draws two cached snapshots (old fading out, new fading in + sliding). Far cheaper than an opacity effect on a live page."""

    def __init__(self, parent, old: QPixmap, new: QPixmap, direction: int):
        super().__init__(parent)
        self.old, self.new, self.dir, self.t = old, new, direction, 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _):
        p = QPainter(self)
        t = self.t
        p.setOpacity(max(0.0, 1.0 - t * 1.6)); p.drawPixmap(QPointF(0, round(-12 * t * self.dir)), self.old)
        p.setOpacity(min(1.0, t * 1.25)); p.drawPixmap(QPointF(0, round(20 * (1 - t) * self.dir)), self.new)


class AnimatedStack(QStackedWidget):
    """QStackedWidget whose page changes fade + slide (direction follows the page order). Can be interrupted at any time."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._anim: QVariantAnimation | None = None
        self._overlay: _Overlay | None = None
        self._target: QWidget | None = None

    @property
    def animating(self) -> bool:
        return self._anim is not None

    def _finish(self):
        if self._anim is not None:
            self._anim.stop(); self._anim.deleteLater(); self._anim = None
        if self._target is not None:
            self._target.show(); self._target = None
        if self._overlay is not None:
            self._overlay.hide(); self._overlay.deleteLater(); self._overlay = None

    def go(self, index: int):
        cur = self.currentIndex()
        if index == cur or index < 0 or index >= self.count():
            return
        self._finish()
        if not Motion.enabled or Motion.performance == "low" or not self.isVisible():
            self.setCurrentIndex(index)
            return
        try:
            direction = 1 if index > cur else -1
            old_w, new_w = self.currentWidget(), self.widget(index)
            old_pm = snapshot(old_w)
            new_w.setGeometry(self.rect())
            new_pm = snapshot(new_w)                                # rendered once; layouts are activated by render()
            self.setCurrentIndex(index)
            new_w.hide()                                            # the overlay shows it until the animation ends
            self._target = new_w
            self._overlay = _Overlay(self, old_pm, new_pm, direction)
            self._overlay.setGeometry(self.rect()); self._overlay.show(); self._overlay.raise_()
            anim = QVariantAnimation(self)
            anim.setDuration(Timing.PAGE); anim.setStartValue(0.0); anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.valueChanged.connect(self._tick)
            anim.finished.connect(self._finish)
            self._anim = anim
            anim.start()
        except Exception:  # noqa: BLE001 - never let an animation break navigation
            log.exception("page transition failed; switching without animation")
            self._finish()
            self.setCurrentIndex(index)
            self.widget(index).show()

    def _tick(self, v):
        if self._overlay is not None:
            self._overlay.t = float(v)
            self._overlay.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._overlay is not None:
            self._overlay.setGeometry(self.rect())
