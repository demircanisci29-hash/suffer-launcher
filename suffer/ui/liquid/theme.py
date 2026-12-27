"""The active theme: palette, glass intensity, fonts, application palette and style sheet.

Widgets read `theme` while they paint, so switching the theme only needs a repaint. `theme.revision` is part of every render-cache
key; it changes whenever something visual changes."""
from __future__ import annotations
from functools import lru_cache

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from .tokens import DEFAULT_THEME, THEMES, Palette, Type

FONT_FAMILIES = ["Segoe UI Variable Text", "Segoe UI", "Inter", "SF Pro Text", "Noto Sans", "Arial"]
DISPLAY_FAMILIES = ["Segoe UI Variable Display", "Segoe UI", "Inter", "SF Pro Display", "Noto Sans", "Arial"]
MONO_FAMILIES = ["Cascadia Mono", "Consolas", "JetBrains Mono", "DejaVu Sans Mono", "monospace"]
ROLES = ("text", "text2", "muted", "accent", "accent2", "deep", "success", "warning", "error", "bg0", "bg1", "bg2")


class Theme(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.palette: Palette = THEMES[DEFAULT_THEME]
        self.intensity: float = 1.0                    # 0.5 .. 1.5: strength of the light on the glass
        self.revision: int = 0

    def configure(self, theme_id: str | None = None, intensity_percent: int | None = None) -> bool:
        """Apply settings. Emits `changed` (and returns True) only if something is different now."""
        pal = THEMES.get(theme_id or self.palette.id, THEMES[DEFAULT_THEME])
        k = self.intensity if intensity_percent is None else max(50, min(150, int(intensity_percent))) / 100
        if pal is self.palette and k == self.intensity:
            return False
        recolour, self.palette, self.intensity = pal is not self.palette, pal, k
        self.revision += 1
        app = QApplication.instance()
        if app is not None:
            apply_to(app) if recolour else repaint(app)
        self.changed.emit()
        return True

    def color(self, role: str, alpha: float | None = None) -> QColor:
        """A colour by role ("text2", "accent" ...) or by hex value, optionally with an opacity of 0..1."""
        c = QColor(getattr(self.palette, role) if role in ROLES else role)
        if alpha is not None:
            c.setAlphaF(max(0.0, min(1.0, alpha)))
        return c


theme = Theme()


def white(alpha: float) -> QColor:
    return QColor(255, 255, 255, max(0, min(255, round(alpha * 255))))


def black(alpha: float) -> QColor:
    return QColor(0, 0, 0, max(0, min(255, round(alpha * 255))))


def mix(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF(), b.getRgbF())))


@lru_cache(maxsize=128)
def font(px: int = Type.BODY, bold: bool = False, mono: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(MONO_FAMILIES if mono else DISPLAY_FAMILIES if px >= Type.SUBHEAD else FONT_FAMILIES)
    f.setPixelSize(int(px))
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    if mono:
        f.setStyleHint(QFont.StyleHint.Monospace)
    return f


def rgba(role: str, alpha: float = 1.0) -> str:
    c = theme.color(role)
    return f"rgba({c.red()},{c.green()},{c.blue()},{round(alpha * 255)})"


def style_sheet() -> str:
    """Only for parts Qt draws itself (menus, item views, rich text). Everything else is painted by the liquid components."""
    p = theme.palette
    return f"""
QToolTip {{ background: {p.bg2}; color: {p.text}; border: 1px solid rgba(255,255,255,56); padding: 6px 9px; }}
QScrollArea, QScrollArea > QWidget > QWidget#scrollContent {{ background: transparent; border: none; }}
QAbstractItemView {{ background: transparent; color: {p.text}; border: none; outline: 0; }}
QMenu {{ background: transparent; color: {p.text}; border: none; padding: 8px; }}
QMenu::item {{ padding: 8px 26px 8px 12px; margin: 1px 2px; border-radius: 8px; background: transparent; }}
QMenu::item:selected {{ background: {rgba('accent', .24)}; }}
QMenu::item:disabled {{ color: {p.muted}; }}
QMenu::separator {{ height: 1px; background: rgba(255,255,255,30); margin: 5px 10px; }}
QMenu::icon {{ padding-left: 10px; }}
QTextBrowser, QPlainTextEdit {{ background: transparent; color: {p.text}; border: none; }}
QComboBox {{ combobox-popup: 0; }}
QLineEdit {{ background: transparent; border: none; color: {p.text}; }}
QLineEdit:disabled {{ color: {p.muted}; }}
"""


def qt_palette() -> QPalette:
    p, q = theme.palette, QPalette()
    R = QPalette.ColorRole
    for role, col in ((R.Window, p.bg1), (R.Base, p.bg1), (R.AlternateBase, p.bg2), (R.Button, p.bg2), (R.WindowText, p.text), (R.Text, p.text), (R.ButtonText, p.text),
                      (R.BrightText, "#FFFFFF"), (R.ToolTipBase, p.bg2), (R.ToolTipText, p.text), (R.Highlight, p.deep), (R.HighlightedText, p.text), (R.Link, p.accent2),
                      (R.LinkVisited, p.accent), (R.PlaceholderText, p.muted)):
        q.setColor(role, QColor(col))
    for role in (R.WindowText, R.Text, R.ButtonText):
        q.setColor(QPalette.ColorGroup.Disabled, role, QColor(p.muted))
    if hasattr(R, "Accent"):
        q.setColor(R.Accent, QColor(p.accent))
    return q


def apply_to(app: QApplication) -> None:
    app.setPalette(qt_palette())
    app.setStyleSheet(style_sheet())
    for w in app.allWidgets():                         # labels carry their colour in their own palette
        retint = getattr(w, "retint", None)
        if callable(retint):
            retint()
    repaint(app)


def repaint(app: QApplication) -> None:
    for w in app.allWidgets():
        w.update()


def install(app: QApplication) -> None:
    """Once at start-up: neutral base style (custom painting on top), dark native parts, fonts, colours."""
    app.setStyle("Fusion")
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):               # Qt 6.8+: native dialogs and title bars follow the dark interface
        hints.setColorScheme(Qt.ColorScheme.Dark)
    app.setFont(font(Type.BODY))
    apply_to(app)
