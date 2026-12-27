from __future__ import annotations
from pathlib import Path
from ..downloads.engine import Downloader
from ..downloads.jobs import install_version_job
from ..minecraft.paths import GamePaths
from ..minecraft.versions import load_manifest
from .liquid import LiquidGlassCheckbox, LiquidGlassDialog, LiquidGlassDropdown, label
from .liquid.tokens import Type


class InstallVersionDialog(LiquidGlassDialog):
    """Pre-download a Minecraft version (queued in the Download Center)."""

    def __init__(self, ctx, parent=None):
        super().__init__("Download a Minecraft version", parent, width=450, subtitle="Downloads and verifies the game files in the background so the first launch is instant.")
        self.ctx, self.manifest, self._closed = ctx, None, False
        self.combo = LiquidGlassDropdown(("Loading versions…",), name="Minecraft version"); self.body.addWidget(self.combo)
        self.snap = LiquidGlassCheckbox("Show snapshots", False); self.snap.toggled.connect(self._fill); self.body.addWidget(self.snap)
        self.err = label("", Type.CAPTION, True, "error", wrap=True); self.body.addWidget(self.err)
        self.add_button("Cancel").clicked.connect(self.reject)
        self.ok = self.add_button("Download", "primary", "download"); self.ok.setEnabled(False); self.ok.clicked.connect(self._go)
        root = Path(ctx.settings.game_dir)
        ctx.tasks.submit(lambda c_: load_manifest(Downloader(), GamePaths(root).cache, ctx_endpoints()), self._loaded)

    def _loaded(self, manifest, err):
        if self._closed:
            return
        if err:
            self.combo.clear(); self.combo.addItem("(unavailable)"); self.err.setText(err); return
        self.manifest = manifest
        self._fill()

    def _fill(self, *_):
        if not self.manifest:
            return
        self.combo.clear()
        for vid in self.manifest.ids(("release", "snapshot") if self.snap.isChecked() else ("release",)):
            self.combo.addItem(vid, vid)
        self.ok.setEnabled(self.combo.count() > 0)

    def _go(self):
        vid = self.combo.currentData()
        if vid:
            install_version_job(self.ctx.downloads, Path(self.ctx.settings.game_dir), vid, max(1, self.ctx.settings.download_workers))
            self.accept()

    def done(self, r):
        self._closed = True
        super().done(r)


def ctx_endpoints():
    from ..minecraft.endpoints import DEFAULT
    return DEFAULT
