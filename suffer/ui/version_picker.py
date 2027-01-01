"""Minecraft version and loader of a profile: every version there is, and whether the loader exists for it."""
from __future__ import annotations
import re
from pathlib import Path
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..core.instances import DEFAULT_VERSIONS, LOADERS
from ..downloads.engine import Downloader, DownloadError
from ..minecraft.endpoints import DEFAULT
from ..minecraft.loaders import LoaderError, list_versions
from ..minecraft.paths import GamePaths
from ..minecraft.versions import VersionManifest, load_manifest
from .liquid import LiquidGlassCheckbox, LiquidGlassDropdown, label
from .liquid.tokens import Type

RELEASES, ALL = ("release",), ("release", "snapshot", "old_beta", "old_alpha")


def available(loader: str, mc: str) -> str | None:
    """The newest version of the loader for this Minecraft version, "" if there is none, None if nobody can be asked (no connection)."""
    try:
        found = list_versions(loader, mc, Downloader(workers=1, retries=1), DEFAULT)
        return found[0] if found else ""
    except LoaderError:
        return ""
    except DownloadError as e:
        return "" if re.search(r"\bHTTP 40[04]\b", str(e)) else None            # that is how Fabric and Quilt answer for versions they do not have
    except Exception:  # noqa: BLE001 - this is only a hint, the launch itself says what is wrong
        return None


class VersionPicker(QWidget):
    """The list comes from Mojang. Until it has arrived, or without a connection, the usual versions can be chosen and any other can be typed."""
    changed = Signal()

    def __init__(self, ctx=None, mc: str = "", loader: str = LOADERS[0], field=None, parent: QWidget | None = None):
        super().__init__(parent)
        self._ctx, self._manifest, self._own, self._asked, self._closed = ctx, None, mc, 0, False
        self._known: dict[tuple, str | None] = {}
        self.version = LiquidGlassDropdown(editable=True, name="Minecraft version"); self.version.setMaxVisibleItems(12)
        self.loader = LiquidGlassDropdown(LOADERS, name="Loader"); self.loader.setCurrentText(loader)
        self.more = LiquidGlassCheckbox("Show snapshots, betas and alphas", False); self.more.toggled.connect(self._fill); self.more.setEnabled(False)
        self.note = label("", Type.CAPTION, False, "text2", wrap=True); self.note.setContentsMargins(5, 0, 5, 0)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        row = QHBoxLayout(); row.setSpacing(4); v.addLayout(row)
        for title, w, share in (("Minecraft version", self.version, 3), ("Loader", self.loader, 2)):
            row.addLayout(field(title, w), share) if field else row.addWidget(w, share)
        v.addSpacing(2); v.addWidget(self.more); v.addWidget(self.note)
        self._fill(); self.version.setCurrentText(mc or DEFAULT_VERSIONS[0])
        self._wait = QTimer(self); self._wait.setSingleShot(True); self._wait.setInterval(350); self._wait.timeout.connect(self._ask)
        self.version.currentTextChanged.connect(self._edited); self.loader.currentTextChanged.connect(self._edited)
        if ctx is not None:
            root = Path(ctx.settings.game_dir)
            ctx.tasks.submit(lambda c: load_manifest(Downloader(), GamePaths(root).cache, DEFAULT), self._arrived)
        self._show()

    # ---------------------------------------------------------------- what was chosen
    def mc(self) -> str:
        return self.version.currentText().strip()

    def loader_name(self) -> str:
        return self.loader.currentText()

    def problem(self) -> str:
        """Why this combination cannot be played, as far as that is known."""
        mc, loader = self.mc(), self.loader_name()
        if not mc:
            return "Choose a Minecraft version."
        if self._manifest and not self._manifest.get(mc) and mc != self._own:
            return f"There is no Minecraft “{mc}”."
        if loader != "Vanilla" and self._known.get((loader, mc)) == "":
            return f"There is no {loader} for Minecraft {mc}."
        return ""

    # ---------------------------------------------------------------- the list
    def _arrived(self, manifest: VersionManifest | None, err: str) -> None:
        if self._closed or manifest is None:
            return
        self._manifest = manifest
        self.more.setEnabled(True); self._fill(); self._show()

    def _fill(self, *_) -> None:
        keep = self.version.currentText()
        ids = self._manifest.ids(ALL if self.more.isChecked() else RELEASES) if self._manifest else list(DEFAULT_VERSIONS)
        old = self.version.blockSignals(True)
        self.version.clear(); self.version.addItems(list(dict.fromkeys([*([self._own] if self._own and self._own not in ids else []), *ids])))
        self.version.setCurrentText(keep)
        self.version.blockSignals(old)

    def count(self) -> int:
        return self.version.count()

    # ---------------------------------------------------------------- the loader
    def _edited(self, *_) -> None:
        self._show(); self._wait.start()

    def _ask(self) -> None:
        loader, mc = self.loader_name(), self.mc()
        if self._ctx is None or self._closed or loader == "Vanilla" or not mc or (loader, mc) in self._known or self.problem():
            return
        self._ctx.tasks.submit(lambda c: available(loader, mc), lambda res, err, k=(loader, mc): self._answer(k, None if err else res))

    def _answer(self, key: tuple, found: str | None) -> None:
        self._known[key] = found
        if not self._closed:
            self._show()

    def _show(self) -> None:
        bad, loader = self.problem(), self.loader_name()
        if bad:
            text = bad
        elif loader == "Vanilla":
            text = "Minecraft as it is. Vanilla does not load mods."
        else:
            found = self._known.get((loader, self.mc()))
            text = f"{loader}{' ' + found if found else ''} loads {loader} mods. On its own it looks like Vanilla: add mods on the Mods page or in the Mod Store."
        self.note.setText(text); self.note.setRole("warning" if bad else "text2")
        self.changed.emit()

    def close_picker(self) -> None:
        self._closed = True; self._wait.stop()
