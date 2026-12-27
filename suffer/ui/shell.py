"""The parts of the main window that are visible on every page: title bar and status bar."""
from __future__ import annotations
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QFontMetrics, QPainter
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QVBoxLayout, QWidget

from .. import __version__
from ..app_context import PAGE_ACCOUNTS, PAGE_DOWNLOADS
from ..minecraft.progress import fmt_speed
from .liquid import ElidedLabel, LiquidGlassButton, LiquidGlassPanel, LiquidGlassProgressBar, WindowButton, label, panel_layout
from .liquid.buttons import Interactive
from .liquid.icons import draw_icon, logo_pixmap
from .liquid.painter import GlassSpec, glass
from .liquid.theme import font, theme
from .liquid.tokens import HALO, Radius, Type
from .widgets import Avatar, Chip, InstanceIcon

# phase of the launch service -> (button text, icon, button stops something)
LAUNCH_BUTTON = {"idle": ("Launch", "play", False), "preparing": ("Cancel", "close", True), "running": ("Stop game", "stop", True)}


def account_line(acc) -> tuple[str, str]:
    """(short status, colour role) of an account."""
    if acc is None:
        return "No account", "warning"
    if acc.is_offline:
        return "Offline", "text2"
    return ("Sign in again", "warning") if acc.needs_login else ("Microsoft", "success")


class Logo(QWidget):
    def __init__(self, size: int = 32, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        QPainter(self).drawPixmap(0, 0, logo_pixmap(self.width(), self.devicePixelRatioF()))


class AccountButton(Interactive, QAbstractButton):
    """Avatar, name and status of the active account; opens the Accounts page."""

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self._name, self._status, self._role = "", "", "text2"
        self._avatar = Avatar(24, self); self._avatar.move(HALO + 6, HALO + 5); self._avatar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedHeight(34 + 2 * HALO); self.setFocusPolicy(Qt.FocusPolicy.TabFocus); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda: ctx.navigate.emit(PAGE_ACCOUNTS))
        ctx.accountsChanged.connect(self.refresh)
        self.refresh()

    def refresh(self, *_):
        acc = self.ctx.account_store.active()
        self._name = acc.username if acc else "Add an account"
        self._status, self._role = account_line(acc)
        self._avatar.set_skin(acc.skin_file if acc else "")
        self.setAccessibleName(f"Account: {self._name}, {self._status}")
        self.setToolTip("Accounts")
        self.setFixedWidth(self.sizeHint().width()); self.update()

    def _widths(self) -> tuple[int, int]:
        return (min(150, QFontMetrics(font(Type.LABEL, True)).horizontalAdvance(self._name) + 2), QFontMetrics(font(Type.CAPTION)).horizontalAdvance(self._status) + 2)

    def sizeHint(self) -> QSize:
        n, s = self._widths()
        return QSize(2 * HALO + 38 + n + 10 + s + 16, 34 + 2 * HALO)

    def paintEvent(self, _):
        p, w, h, d = QPainter(self), self.width(), self.height(), self.devicePixelRatioF()
        spec = GlassSpec("button", Radius.CONTROL, (HALO,) * 4)
        p.drawPixmap(0, 0, glass(w, h, d, spec))
        if self._h > .004:
            p.setOpacity(self._h); p.drawPixmap(0, 0, glass(w, h, d, GlassSpec(spec.kind, spec.radius, spec.pad, "hover"))); p.setOpacity(1)
        n, s = self._widths()
        p.setFont(font(Type.LABEL, True)); p.setPen(theme.color("text"))
        p.drawText(QRectF(HALO + 38, 0, n + 2, h), Qt.AlignmentFlag.AlignVCenter, QFontMetrics(p.font()).elidedText(self._name, Qt.TextElideMode.ElideRight, n))
        p.setFont(font(Type.CAPTION)); p.setPen(theme.color(self._role))
        p.drawText(QRectF(HALO + 38 + n + 10, 0, s + 4, h), Qt.AlignmentFlag.AlignVCenter, self._status)
        if self._key_focus:
            p.drawPixmap(0, 0, glass(w, h, d, GlassSpec(spec.kind, spec.radius, spec.pad, "focus")))


class TopBar(QWidget):
    def __init__(self, win, ctx):
        super().__init__(win)
        self.win = win
        self.setFixedHeight(46)
        h = QHBoxLayout(self); h.setContentsMargins(12, 0, 2, 0); h.setSpacing(9)
        h.addWidget(Logo(30)); h.addWidget(label("Suffer Launcher", 16, True, shadow=True))
        self.version = Chip(__version__, "text2"); self.version.setToolTip(f"Version {__version__}"); h.addWidget(self.version)
        h.addStretch(1)
        self.account = AccountButton(ctx); h.addWidget(self.account); h.addSpacing(6)
        self.b_min = WindowButton("minus", "Minimise"); self.b_min.clicked.connect(win.showMinimized)
        self.b_max = WindowButton("maximize", "Maximise"); self.b_max.clicked.connect(win.toggle_max)
        self.b_close = WindowButton("close", "Close", danger=True); self.b_close.clicked.connect(win.close)
        box = QHBoxLayout(); box.setSpacing(0)
        for b in (self.b_min, self.b_max, self.b_close):
            box.addWidget(b)
        h.addLayout(box)

    def show_maximized_state(self, on: bool) -> None:
        self.b_max.setIconName("restore" if on else "maximize")
        self.b_max.setToolTip("Restore" if on else "Maximise"); self.b_max.setAccessibleName("Restore" if on else "Maximise")

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.win.windowHandle():
            self.win.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.win.toggle_max()


class Dot(QWidget):
    """A small status light."""

    def __init__(self, role: str = "success", parent: QWidget | None = None):
        super().__init__(parent)
        self._role = role
        self.setFixedSize(16, 16)

    def role(self) -> str:
        return self._role

    def setRole(self, role: str) -> None:
        if role != self._role:
            self._role = role; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        for r, a in ((7.0, .16), (5.2, .24), (3.4, 1.0)):
            p.setBrush(theme.color(self._role, a)); p.drawEllipse(QRectF(8 - r, 8 - r, 2 * r, 2 * r))


class DownloadSummary(Interactive, QAbstractButton):
    """Active downloads and their speed; opens the Downloads page."""

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx, self._text, self._active = ctx, "", False
        self.setFixedHeight(40); self.setCursor(Qt.CursorShape.PointingHandCursor); self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip("Downloads")
        self.clicked.connect(lambda: ctx.navigate.emit(PAGE_DOWNLOADS))
        ctx.download_service.changed.connect(self.refresh)
        self.refresh()

    def refresh(self, *_):
        n = sum(1 for j in self.ctx.downloads.jobs() if j.active)
        text = f"{n} download{'s' if n != 1 else ''}  ·  {fmt_speed(self.ctx.downloads.total_speed())}" if n else "No downloads"
        if text != self._text:
            self._text = text; self.setAccessibleName(text)
            self._active = bool(n)
            self.setFixedWidth(QFontMetrics(font(Type.CAPTION, bool(n))).horizontalAdvance(text) + 46); self.update()

    def text(self) -> str:
        return self._text

    def paintEvent(self, _):
        p, h = QPainter(self), self.height()
        if self._h > .01 or self._key_focus:
            p.setOpacity(1.0 if self._key_focus else self._h)
            p.drawPixmap(0, 0, glass(self.width(), h, self.devicePixelRatioF(), GlassSpec("ghost", Radius.SMALL, (2, 4, 2, 4), "hover")))
            p.setOpacity(1.0)
        c = theme.color("accent2" if self._active else "text2")
        draw_icon(p, "download", QRectF(11, h / 2 - 8, 16, 16), c)
        p.setFont(font(Type.CAPTION, self._active)); p.setPen(c)
        p.drawText(QRectF(34, 0, self.width() - 36, h), Qt.AlignmentFlag.AlignVCenter, self._text)


class BottomBar(LiquidGlassPanel):
    """Selected instance, version, loader, launch status, downloads and a launch button - on every page."""

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__("bar", Radius.CARD, parent=parent)
        self.ctx = ctx
        self.setFixedHeight(76)
        h = panel_layout(self, vertical=False, margins=(14, 4, 10, 4), spacing=12)
        self.icon = InstanceIcon(38); h.addWidget(self.icon)
        left = QWidget(); left.setFixedWidth(230); col = QVBoxLayout(left); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(1); col.addStretch(1)
        self.name = ElidedLabel("", 14, True); self.meta = ElidedLabel("", Type.CAPTION, False, "text2")
        col.addWidget(self.name); col.addWidget(self.meta); col.addStretch(1); h.addWidget(left)
        self.dot = Dot(); h.addWidget(self.dot)
        mid = QWidget(); mc = QVBoxLayout(mid); mc.setContentsMargins(0, 0, 0, 0); mc.setSpacing(0); mc.addStretch(1)
        self.status = ElidedLabel("", Type.LABEL, False, "text"); mc.addWidget(self.status)
        self.progress = LiquidGlassProgressBar(height=6); self.progress.hide(); mc.addWidget(self.progress); mc.addStretch(1)
        h.addWidget(mid, 1)
        self.downloads = DownloadSummary(ctx); h.addWidget(self.downloads)
        self.launch = LiquidGlassButton("Launch", "play", "primary", "md"); self.launch.setMinimumWidth(116)
        self.launch.clicked.connect(self._launch_clicked); h.addWidget(self.launch)
        ctx.instancesChanged.connect(self.refresh); ctx.selectedChanged.connect(self.refresh); ctx.accountsChanged.connect(self.refresh)
        ctx.launcher.phaseChanged.connect(self.refresh)
        ctx.launchProgress.connect(self._on_progress); ctx.launchDone.connect(self._on_done)
        self.refresh()

    def refresh(self, *_):
        inst, phase = self.ctx.selected(), self.ctx.launcher.phase
        running = self.ctx.store.get(self.ctx.launcher.running_id) if self.ctx.launcher.busy else None
        self.icon.set_instance(self.ctx, inst)
        self.name.setFullText(inst.name if inst else "No instance selected")
        self.meta.setFullText(f"Minecraft {inst.mc_version}  ·  {inst.loader}" if inst else "Create one on the Instances page")
        text, icon, stops = LAUNCH_BUTTON.get(phase, LAUNCH_BUTTON["idle"])
        self.launch.setText(text); self.launch.setIconName(icon); self.launch.setVariant("destructive" if stops else "primary")
        self.launch.setEnabled(inst is not None or phase != "idle")
        self.progress.setVisible(phase == "preparing")
        if phase == "idle":
            acc = self.ctx.account_store.active()
            state = ("No instance yet", "muted") if inst is None else ("Add an account to play", "warning") if acc is None else ("Ready to launch", "success")
            self.status.setFullText(state[0]); self.dot.setRole(state[1])
        elif phase == "running":
            self.status.setFullText(f"{running.name if running else 'Minecraft'} is running"); self.dot.setRole("success")
        else:
            self.dot.setRole("accent2")

    def _on_progress(self, _iid: str, pct: int, text: str):
        # about 10 times per second while preparing: two widgets only, no file-system access
        if self.ctx.launcher.phase == "preparing":
            self.status.setFullText(text); self.progress.set_value(pct)

    def _on_done(self, _iid: str, ok: bool, msg: str):
        self.refresh()
        if not ok and msg != "Cancelled":
            self.status.setFullText("The last launch failed" if msg else "Minecraft stopped unexpectedly"); self.dot.setRole("error")

    def _launch_clicked(self):
        self.ctx.toggle_launch()


__all__ = ["AccountButton", "BottomBar", "Dot", "DownloadSummary", "LAUNCH_BUTTON", "Logo", "TopBar", "account_line"]
