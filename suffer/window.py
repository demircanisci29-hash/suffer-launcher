from __future__ import annotations
import logging
import sys
from dataclasses import replace
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QPainter, QPainterPath, QRegion
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from .app_context import AppContext, PAGE_DOWNLOADS, PAGE_HOME, PAGE_SETTINGS
from .pages.accounts import AccountsPage
from .pages.cloud_sync import CloudSyncPage
from .pages.downloads import DownloadsPage
from .pages.home import HomePage
from .pages.instances import InstancesPage
from .pages.mod_store import ModStorePage
from .pages.mods import ModsPage
from .pages.packs import ResourcePacksPage
from .pages.screenshots import ScreenshotsPage
from .pages.settings import SettingsPage
from .pages.worlds import WorldsPage
from .ui.anim import Motion, Tween
from .ui.busy import adopt_mods
from .ui.liquid import LiquidGlassMessageBox, LiquidGlassNavRail, NotificationCenter
from .ui.liquid.background import BackgroundConfig, BlackHoleBackground
from .ui.liquid.effects import LiveResize, PointerLight
from .ui.liquid.painter import set_cache_budget
from .ui.liquid.theme import black, theme
from .ui.liquid.tokens import Radius, Timing
from .ui.shell import BottomBar, TopBar
from .ui.stack import AnimatedStack

log = logging.getLogger(__name__)
EDGE = 5                                                 # px at the window border that resize it


def round_native_corners(win: QWidget) -> bool:
    """Windows 11 rounds the corners of a frameless window itself (and adds the shadow), at no cost for us."""
    if sys.platform != "win32" or sys.getwindowsversion().build < 22000 or QGuiApplication.platformName() != "windows":
        return False
    import ctypes
    pref = ctypes.c_int(2)                               # DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWCP_ROUND = 2
    return ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(win.winId())), 33, ctypes.byref(pref), 4) == 0


class Scrim(QWidget):
    """Darkens the window while a dialog is open."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._tw = Tween(self, lambda _v: self.update(), Timing.DIALOG, on_done=lambda: self.setVisible(self._tw.value > 0))
        self.hide()

    def fade(self, on: bool) -> None:
        if on:
            self.setGeometry(self.parentWidget().rect()); self.show(); self.raise_()
        self._tw.to(1.0 if on else 0.0)

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), black(.46 * self._tw.value))


class EdgeHandle(QWidget):
    """An invisible strip at the window border. Dragging it resizes the frameless window (done by the operating system)."""

    def __init__(self, win: QWidget, edges: Qt.Edge, cursor: Qt.CursorShape):
        super().__init__(win)
        self.edges = edges
        self.setCursor(cursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemResize(self.edges)

    def place(self, w: int, h: int) -> None:
        E, c = Qt.Edge, EDGE * 2                          # corners are easier to hit than the plain edges
        x = 0 if self.edges & E.LeftEdge else w - EDGE if self.edges & E.RightEdge else c
        y = 0 if self.edges & E.TopEdge else h - EDGE if self.edges & E.BottomEdge else c
        wide, tall = not self.edges & (E.LeftEdge | E.RightEdge), not self.edges & (E.TopEdge | E.BottomEdge)
        if wide or tall:
            self.setGeometry(x, y, w - 2 * c if wide else EDGE, h - 2 * c if tall else EDGE)
        else:
            self.setGeometry(0 if x == 0 else w - c, 0 if y == 0 else h - c, c, c)
        self.raise_()


class MainWindow(QWidget):
    # icon, label - in the order of the PAGE_* constants
    NAV = (("home", "Home"), ("instances", "Instances"), ("mods", "Mods"), ("store", "Store"), ("worlds", "Worlds"), ("screenshots", "Screenshots"),
           ("download", "Downloads"), ("cloud", "Cloud"), ("packs", "Resource Packs"), ("user", "Accounts"), ("settings", "Settings"))
    PAGES = (HomePage, InstancesPage, ModsPage, ModStorePage, WorldsPage, ScreenshotsPage, DownloadsPage, CloudSyncPage, ResourcePacksPage, AccountsPage, SettingsPage)

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        theme.configure(s.theme, s.glass_intensity)
        self.setWindowTitle("Suffer Launcher")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window | Qt.WindowType.WindowMinimizeButtonHint | Qt.WindowType.WindowMaximizeButtonHint | Qt.WindowType.WindowSystemMenuHint)
        self.setMinimumSize(1040, 660)
        self._shown_once = self._native_round = False
        self._dimmed = 0
        self._video_blocked = ""                         # set for this session if the computer cannot keep up with the video

        self.bg = BlackHoleBackground(BackgroundConfig.from_settings(s), self)
        root = QVBoxLayout(self); root.setContentsMargins(8, 5, 8, 4); root.setSpacing(0)
        self.top = TopBar(self, ctx); root.addWidget(self.top)
        body = QHBoxLayout(); body.setSpacing(6); root.addLayout(body, 1)
        self.rail = LiquidGlassNavRail(196)
        self.nav = [self.rail.add(icon, text) for icon, text in self.NAV]
        self.rail.chosen.connect(self.go)
        body.addWidget(self.rail)
        self.stack = AnimatedStack()
        self.pages = [cls(ctx) for cls in self.PAGES]
        for pg in self.pages:
            self.stack.addWidget(pg)
        body.addWidget(self.stack, 1)
        self.bar = BottomBar(ctx); root.addWidget(self.bar)

        E, C = Qt.Edge, Qt.CursorShape
        self.edges = [EdgeHandle(self, e, c) for e, c in (
            (E.LeftEdge, C.SizeHorCursor), (E.RightEdge, C.SizeHorCursor), (E.TopEdge, C.SizeVerCursor), (E.BottomEdge, C.SizeVerCursor),
            (E.LeftEdge | E.TopEdge, C.SizeFDiagCursor), (E.RightEdge | E.BottomEdge, C.SizeFDiagCursor),
            (E.RightEdge | E.TopEdge, C.SizeBDiagCursor), (E.LeftEdge | E.BottomEdge, C.SizeBDiagCursor))]
        self.scrim = Scrim(self)
        self.toasts = NotificationCenter(self, lambda: QPointF(6, self.bar.height() + 2))
        self.light = PointerLight(self, self.bg.set_glow)
        self.rail.select(PAGE_HOME)
        ctx.navigate.connect(self.go)
        ctx.notice.connect(lambda title, text, tone: self.toasts.notify(title, text, tone))
        ctx.ask_mods = self._ask_mods
        ctx.settingsChanged.connect(self._apply_appearance)
        ctx.download_service.changed.connect(self._update_badge)
        QGuiApplication.instance().applicationStateChanged.connect(self._activity)
        self.bg.tooSlow.connect(self._on_slow)
        self.bg.statusChanged.connect(self._background_status); ctx.backgroundRefresh.connect(self.bg.refresh_playlist)
        self._background_status()
        self._apply_appearance()

    # -------------------------------------------------------------- mods from the time when a profile was Vanilla
    def _ask_mods(self, inst, n: int):
        box = LiquidGlassMessageBox(self, f"“{inst.name}” has no mods yet", f"{n} mod{'s were' if n > 1 else ' was'} added while this profile was Vanilla. Vanilla ignores mods, {inst.loader} can use them.", "question",
                                    "Without them the game looks like Vanilla. Mods that would clash are switched off; you can change that on the Mods page.", width=480)
        box.add_choice("", "Cancel", "ghost"); box.add_choice("without", "Start without them"); box.add_choice("use", "Use them", "primary", default=True)
        choice = box.run()
        if choice == "use":
            adopt_mods(self, self.ctx, inst, self.ctx.launch_selected)
        elif choice == "without":
            self.ctx.launch_without_mods()

    # -------------------------------------------------------------- navigation
    def go(self, index: int):
        if 0 <= index < len(self.pages):
            self.rail.select(index)
            self.pages[index].on_show()               # refresh first so the transition snapshot is up to date
            self.stack.go(index)

    def _update_badge(self):
        self.nav[PAGE_DOWNLOADS].setBadge(sum(1 for j in self.ctx.downloads.jobs() if j.active))

    # -------------------------------------------------------------- appearance
    def _apply_appearance(self):
        s = self.ctx.settings
        theme.configure(s.theme, s.glass_intensity)
        config = BackgroundConfig.from_settings(s)
        if self._video_blocked and config.mode == "video":
            config = replace(config, mode=self._video_blocked)
        else:
            self._video_blocked = ""                     # the user switched the video off: next time it may try again
        self.bg.apply(config)
        self.light.set_enabled(s.mouse_glow and s.performance_mode != "low")
        set_cache_budget(24 if s.performance_mode == "low" else 48)

    def _welcome(self):
        """Once after the update from phase 8: saved choices are respected, but they may hide what is new."""
        s = self.ctx.settings
        if s.from_older_version:
            s.from_older_version = False
            s.save()                                     # from now on the file has the new fields: the hint does not come back
            if s.background != "video" or not s.animations:
                off = " and ".join(t for t, on in (("the background video", s.background == "video"), ("animations", s.animations)) if not on)
                self.toasts.notify("The launcher has a new look", f"Your saved settings keep {off} switched off. Click here to change that.", "info", self._open_appearance, seconds=14)

    def _open_appearance(self):
        self.pages[PAGE_SETTINGS].show_section("Appearance")
        self.go(PAGE_SETTINGS)

    def _background_status(self):
        self.ctx.background_status = st = self.bg.status()
        self.ctx.backgroundStatus.emit(st)

    def _on_slow(self):
        """Only possible without a usable graphics driver. The saved setting is not changed."""
        log.warning("the window repaints too slowly with a video background; showing the still image for this session")
        self._video_blocked = self.ctx.settings.background_fallback
        self._apply_appearance()
        self.toasts.notify("Background video paused", "This computer paints the video without the graphics card, and that was too slow. The still image is shown for now.", "warning", seconds=12)

    def _activity(self, *_):
        self.bg.update_activity()

    def set_dimmed(self, on: bool):
        """Called by dialogs; may be nested."""
        self._dimmed = max(0, self._dimmed + (1 if on else -1))
        self.scrim.fade(self._dimmed > 0)

    # -------------------------------------------------------------- window
    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def resizeEvent(self, e):
        if self._shown_once:
            LiveResize.touch(self)
        super().resizeEvent(e)
        self.bg.setGeometry(self.rect()); self.bg.lower()
        self.scrim.setGeometry(self.rect())
        for h in self.edges:
            h.place(self.width(), self.height())
        self._mask()

    def _mask(self):
        """Round corners where the system does not draw them."""
        if self._native_round or not self._shown_once or self.isMaximized() or QGuiApplication.platformName() == "offscreen":
            self.clearMask(); return
        path = QPainterPath(); path.addRoundedRect(QRectF(self.rect()), Radius.WINDOW, Radius.WINDOW)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.WindowStateChange:
            self.top.show_maximized_state(self.isMaximized())
            for h in self.edges:
                h.setVisible(not self.isMaximized())
            self._mask()
            self.bg.update_activity()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.bg.pause()

    def showEvent(self, e):
        super().showEvent(e)
        self.light.attach()
        if not self._shown_once:
            self._shown_once = True
            self._native_round = round_native_corners(self)
            self._mask()
            if Motion.enabled:
                self.setWindowOpacity(0.0)
                self._fade = Tween(self, self.setWindowOpacity, Timing.WINDOW); self._fade.to(1.0)
            self._welcome()
        QTimer.singleShot(0, self._activity)

    def closeEvent(self, e):
        for pg in self.pages:
            pg.on_close()                                # unsaved input (for example a slider that was just moved) is stored
        super().closeEvent(e)
        if e.isAccepted():
            self.light.set_enabled(False)
            self.bg.release()
