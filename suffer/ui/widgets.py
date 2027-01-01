"""Launcher-specific widgets built from the liquid components (suffer/ui/liquid)."""
from __future__ import annotations
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ..core.instances import DEFAULT_VERSIONS, Instance
from .liquid import LiquidGlassDialog, LiquidGlassDropdown, LiquidGlassInput, LiquidGlassSlider, label
from .liquid.icons import block_pixmap, draw_icon
from .liquid.painter import GlassSpec, glass, shape
from .liquid.theme import font, theme
from .liquid.tokens import Type
from .version_picker import VersionPicker


# ---------------------------------------------------------------- pictures
class InstanceIcon(QWidget):
    """The user's own picture of an instance, or the block that stands for its loader."""

    def __init__(self, size: int = 48, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._kind, self._pm = "Vanilla", None

    def set_instance(self, ctx, inst: Instance | None) -> None:
        self._kind = inst.loader if inst else "Stone"
        path = ctx.store.icon_path(inst) if inst else None
        pm = QPixmap(str(path)) if path else QPixmap()
        self._pm = None if pm.isNull() else pm
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        s, d = self.width(), self.devicePixelRatioF()
        if self._pm is None:
            p.drawPixmap(0, 0, block_pixmap(self._kind, s, d))
            return
        draw_picture(p, self._pm, QRectF(self.rect()), s * .2)


def draw_picture(p: QPainter, pm: QPixmap, r: QRectF, radius: float) -> None:
    """A picture that fills `r` (cropped, not stretched) with round corners and a thin glass edge."""
    p.save()
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    path = shape(r, radius)
    p.setClipPath(path)
    k = max(r.width() / pm.width(), r.height() / pm.height())
    w, h = r.width() / k, r.height() / k
    p.drawPixmap(r, pm, QRectF((pm.width() - w) / 2, (pm.height() - h) / 2, w, h))
    p.setClipping(False)
    p.setPen(theme.color("#FFFFFF", .28)); p.drawPath(shape(r.adjusted(.5, .5, -.5, -.5), radius))
    p.restore()


class IconTile(QWidget):
    """A line icon on a small piece of glass."""

    def __init__(self, icon: str, size: int = 40, role: str = "accent", parent: QWidget | None = None):
        super().__init__(parent)
        self._icon, self._role = icon, role
        self.setFixedSize(size, size)

    def set_icon(self, icon: str, role: str | None = None) -> None:
        self._icon, self._role = icon, role or self._role
        self.update()

    def paintEvent(self, _):
        p, s = QPainter(self), self.width()
        p.drawPixmap(0, 0, glass(s, s, self.devicePixelRatioF(), GlassSpec("chip", s * .28, (1, 1, 1, 1))))
        k = s * .5
        draw_icon(p, self._icon, QRectF((s - k) / 2, (s - k) / 2, k, k), theme.color(self._role))


class Avatar(QWidget):
    """The player's head from the cached skin (face + hat layer), or a neutral user icon."""

    def __init__(self, size: int = 40, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._img: QImage | None = None

    def set_skin(self, path: str) -> None:
        img = QImage(path) if path else QImage()
        self._img = img if (not img.isNull() and img.width() >= 64 and img.height() >= 32) else None
        self.update()

    def paintEvent(self, _):
        p, s = QPainter(self), self.width()
        if self._img is None:
            p.drawPixmap(0, 0, glass(s, s, self.devicePixelRatioF(), GlassSpec("chip", s * .28, (1, 1, 1, 1))))
            draw_icon(p, "user", QRectF(s * .24, s * .24, s * .52, s * .52), theme.color("accent"))
            return
        k = self._img.width() / 64                                                             # HD skins are multiples of 64
        r = QRectF(self.rect()).adjusted(s * .07, s * .07, -s * .07, -s * .07)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setClipPath(shape(QRectF(self.rect()), s * .2))
        p.drawImage(r, self._img, QRectF(8 * k, 8 * k, 8 * k, 8 * k))                          # nearest neighbour = crisp pixels
        p.drawImage(QRectF(self.rect()), self._img, QRectF(40 * k, 8 * k, 8 * k, 8 * k))       # hat layer


class Chip(QWidget):
    """A small glass label, for example a version or a status."""

    def __init__(self, text: str = "", role: str = "text", icon: str | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self._text, self._role, self._icon = text, role, icon
        self.setFont(font(Type.CAPTION, True))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._fit()

    def text(self) -> str:
        return self._text

    def set(self, text: str, role: str | None = None, icon: str | None = None) -> None:
        self._text, self._role = text, role or self._role
        self._icon = icon if icon is not None else self._icon
        self.setVisible(bool(text))
        self._fit(); self.update()

    def _fit(self) -> None:
        self.setFixedSize(self.fontMetrics().horizontalAdvance(self._text) + 22 + (18 if self._icon else 0), 26)
        self.setAccessibleName(self._text)

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(0, 0, glass(self.width(), self.height(), self.devicePixelRatioF(), GlassSpec("chip", 9, (1, 1, 1, 1))))
        c, x = theme.color(self._role), 11
        if self._icon:
            draw_icon(p, self._icon, QRectF(9, self.height() / 2 - 7, 14, 14), c); x = 28
        p.setFont(self.font()); p.setPen(c)
        p.drawText(QRectF(x, 0, self.width() - x, self.height()), Qt.AlignmentFlag.AlignVCenter, self._text)


# ---------------------------------------------------------------- selection and grids
class InstanceCombo(LiquidGlassDropdown):
    """Dropdown bound to the shared selected instance."""

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(name="Selected instance", parent=parent)
        self.ctx = ctx
        self.setMinimumWidth(210)
        self.refresh()
        self.currentIndexChanged.connect(self._changed)
        ctx.instancesChanged.connect(self.refresh)
        ctx.selectedChanged.connect(self.refresh)

    def refresh(self, *_):
        old = self.blockSignals(True)
        self.clear()
        for inst in self.ctx.store.items:
            self.addItem(f"{inst.name}   ·   {inst.meta}", inst.id)
        i = self.findData(self.ctx.selected_id)
        if i >= 0:
            self.setCurrentIndex(i)
        self.blockSignals(old)
        self.setEnabled(self.count() > 0)
        self.updateGeometry(); self.update()

    def _changed(self, _):
        iid = self.currentData()
        if iid:
            self.ctx.select(iid)


class CardGrid(QWidget):
    """Responsive grid: as many columns as fit, all equally wide."""

    def __init__(self, card_w: int, gap: int = 6, max_cols: int = 0, parent: QWidget | None = None):
        super().__init__(parent)
        self._cw, self._gap, self._max = card_w, gap, max_cols
        self._items: list[QWidget] = []
        self._cols = 0
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(gap)
        self._grid.setAlignment(Qt.AlignmentFlag.AlignTop)

    def columns(self) -> int:
        return self._cols

    def set_items(self, widgets: list[QWidget]) -> None:
        while self._grid.count():
            w = self._grid.takeAt(0).widget()
            if w:
                w.hide(); w.setParent(None); w.deleteLater()
        self._items = list(widgets)
        self._place(force=True)

    def add_items(self, widgets: list[QWidget]) -> None:
        """Append without rebuilding the existing tiles (lazy loading)."""
        self._items.extend(widgets)
        self._place(force=True)

    def _calc_cols(self) -> int:
        n = max(1, (self.width() + self._gap) // (self._cw + self._gap))
        return min(n, self._max) if self._max else n

    def _place(self, force: bool = False) -> None:
        cols = self._calc_cols()
        if cols == self._cols and not force:
            return
        for c in range(max(cols, self._cols)):
            self._grid.setColumnStretch(c, 1 if c < cols else 0)
            self._grid.setColumnMinimumWidth(c, self._cw if c < cols else 0)
        self._cols = cols
        for w in self._items:
            self._grid.removeWidget(w)
        for i, w in enumerate(self._items):
            self._grid.addWidget(w, i // cols, i % cols)

    def minimumSizeHint(self):
        s = super().minimumSizeHint()
        s.setWidth(self._cw)                              # may become narrower than now: the number of columns adapts
        return s

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()


def clear_layout(lay, keep: int = 0) -> None:
    """Remove and delete all widgets of a layout except the last `keep` items (usually one stretch)."""
    while lay.count() > keep:
        it = lay.takeAt(0)
        w = it.widget()
        if w is not None:
            w.hide(); w.setParent(None); w.deleteLater()
        elif it.layout() is not None:
            clear_layout(it.layout()); it.layout().deleteLater()


# ---------------------------------------------------------------- instance dialogs
def _field(title: str, w: QWidget) -> QVBoxLayout:
    col = QVBoxLayout(); col.setSpacing(2)
    l = label(title, Type.CAPTION, True, "text2"); l.setContentsMargins(5, 0, 0, 0)
    if not w.accessibleName():
        w.setAccessibleName(title)
    col.addWidget(l); col.addWidget(w)
    return col


def memory_text(mb: int) -> str:
    return f"{mb / 1024:.1f} GB"


class NewInstanceDialog(LiquidGlassDialog):
    def __init__(self, default_ram: int, parent=None, ctx=None):
        super().__init__("New instance", parent, width=500, subtitle="Every instance has its own mods, worlds and settings.")
        self.name = LiquidGlassInput(placeholder="My next world"); self.name.setMaxLength(64)
        self.body.addLayout(_field("Name", self.name))
        self.pick = VersionPicker(ctx, field=_field); self.version, self.loader = self.pick.version, self.pick.loader; self.body.addWidget(self.pick)
        self.ram_label = label("", Type.CAPTION, True, "text2"); self.ram_label.setContentsMargins(5, 0, 0, 0); self.body.addWidget(self.ram_label)
        self.ram = LiquidGlassSlider(1024, 32768, default_ram, 512, "Memory")
        self.ram.valueChanged.connect(self._ram); self.body.addWidget(self.ram); self._ram(default_ram)
        self.add_button("Cancel").clicked.connect(self.reject)
        self.ok = self.add_button("Create", "primary", "plus"); self.ok.clicked.connect(self._accept)
        self.name.returnPressed.connect(self._accept)
        self.pick.changed.connect(lambda: self.ok.setEnabled(not self.pick.problem()))

    def done(self, r):
        self.pick.close_picker(); super().done(r)

    def _ram(self, v: int):
        self.ram_label.setText(f"Memory: {memory_text(v)}")

    def _accept(self):
        if not self.name.text().strip():
            self.name.setError(True); self.name.setFocus()
        elif not self.pick.problem():
            self.accept()

    def showEvent(self, e):
        super().showEvent(e)
        self.name.setFocus()

    def instance(self) -> Instance:
        return Instance(name=self.name.text().strip(), mc_version=self.pick.mc() or DEFAULT_VERSIONS[0],
                        loader=self.loader.currentText(), ram_mb=self.ram.value())


class ChangeVersionDialog(LiquidGlassDialog):
    def __init__(self, inst: Instance, parent=None, ctx=None):
        super().__init__(f"Change version of “{inst.name}”", parent, width=520,
                         subtitle="Mods and dependencies are kept separately for every version + loader. Your current mods are stored automatically, and "
                                  "the mods of the new version (if you used it before) come back by themselves.")
        self.inst = inst
        self.pick = VersionPicker(ctx, inst.mc_version, inst.loader, _field); self.version, self.loader = self.pick.version, self.pick.loader; self.body.addWidget(self.pick)
        self.set_label = label("", Type.CAPTION, True, "text2", wrap=True); self.set_label.setContentsMargins(5, 0, 5, 0); self.body.addWidget(self.set_label)
        self.add_button("Cancel").clicked.connect(self.reject)
        self.ok = self.add_button("Apply", "primary", "check"); self.ok.clicked.connect(self.accept)
        self.pick.changed.connect(self._upd); self._upd()

    def done(self, r):
        self.pick.close_picker(); super().done(r)

    def _upd(self, *_):
        from ..core.modsets import modset_key
        mc, loader = self.values()
        along = self.inst.loader == "Vanilla" and loader != "Vanilla" and mc == self.inst.mc_version
        self.set_label.setText(f"Mod set: {modset_key(mc, loader)}" + (f"  ·  The {loader} mods you added to this profile come along." if along else ""))
        self.ok.setEnabled(not self.pick.problem())

    def values(self) -> tuple[str, str]:
        return self.pick.mc(), self.pick.loader_name()


def ask_new_instance(parent, ctx) -> bool:
    dlg = NewInstanceDialog(ctx.settings.ram_mb, parent, ctx)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        inst = dlg.instance()
        if inst.ram_mb == ctx.settings.ram_mb:
            inst.ram_mb = 0           # follow the launcher default
        ctx.add_instance(inst)
        ctx.select(inst.id)
        return True
    return False
