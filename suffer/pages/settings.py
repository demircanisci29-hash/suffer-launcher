from __future__ import annotations
import threading
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QButtonGroup, QFileDialog, QHBoxLayout, QLineEdit, QStackedWidget, QVBoxLayout, QWidget
from .base import Page
from .. import __version__, CODENAME
from ..core import ingame
from ..paths import BLACKHOLE_VIDEO_DIR, LOG_DIR
from ..ui.anim import prefers_reduced_motion
from ..ui.liquid import (LiquidGlassButton, LiquidGlassDropdown, LiquidGlassIconButton, LiquidGlassInput, LiquidGlassPanel, LiquidGlassRadioButton,
                         LiquidGlassSlider, LiquidGlassTabBar, LiquidGlassToggle, LiquidScrollArea, label, panel_layout)
from ..ui.liquid.tokens import THEMES, Type
from ..ui.shell import Logo
from ..ui.widgets import memory_text

TABS = (("General", "settings"), ("Java", "java"), ("Downloads", "download"), ("Mods", "mods"), ("Appearance", "palette"), ("About", "info"))
PERFORMANCE = (("High quality", "quality"), ("Balanced", "balanced"), ("Low power", "low"))
SAVE_DELAY = 250                                          # ms after the last slider step


def row(title: str, desc: str, control: QWidget, wide: bool = False) -> QHBoxLayout:
    """Title and explanation on the left, the control on the right."""
    h = QHBoxLayout(); h.setSpacing(20); h.setContentsMargins(0, 3, 0, 3)
    col = QVBoxLayout(); col.setSpacing(1)
    col.addWidget(label(title, Type.BODY, True)); d = label(desc, Type.CAPTION, False, "text2", wrap=True); col.addWidget(d)
    h.addLayout(col, 5)
    if not control.accessibleName():
        control.setAccessibleName(title)
    control.setAccessibleDescription(desc)
    if wide:
        control.setMinimumWidth(330)
    h.addWidget(control, 5 if wide else 0, Qt.AlignmentFlag.AlignVCenter)
    return h


def side_by_side(*widgets: QWidget) -> QWidget:
    """Several controls that act as one; the first one takes the free space."""
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(2)
    for i, x in enumerate(widgets):
        h.addWidget(x, 1 if i == 0 else 0)
    return w


class SettingsPage(Page):
    javaFound = Signal(list)

    def __init__(self, ctx):
        super().__init__(ctx, "Settings", "Make the launcher yours.")
        self.s = ctx.settings
        self._save = QTimer(self); self._save.setSingleShot(True); self._save.setInterval(SAVE_DELAY); self._save.timeout.connect(ctx.apply_settings)
        self.tabs = LiquidGlassTabBar()
        bar = QHBoxLayout(); bar.setContentsMargins(3, 0, 0, 0); bar.addWidget(self.tabs); bar.addStretch(1)
        self.body.addLayout(bar)
        self.sections = QStackedWidget(); self.body.addWidget(self.sections, 1)
        for (name, icon), build in zip(TABS, (self._general, self._java, self._downloads, self._mods, self._appearance, self._about)):
            self.tabs.addTab(name, icon)
            holder = QWidget(); v = QVBoxLayout(holder); v.setContentsMargins(0, 0, 2, 6); v.setSpacing(0)
            build(v); v.addStretch(1)
            self.sections.addWidget(LiquidScrollArea(holder))
        self.tabs.currentChanged.connect(self.sections.setCurrentIndex)
        self._java_loaded = False
        ctx.settingsChanged.connect(self.sync_controls)
        ctx.backgroundStatus.connect(self._show_status)
        self._show_status(ctx.background_status)

    def show_section(self, name: str) -> None:
        self.tabs.setCurrentIndex([n for n, _ in TABS].index(name))

    @staticmethod
    def _panel(v: QVBoxLayout, title: str):
        p = LiquidGlassPanel(); lay = panel_layout(p, margins=(24, 16, 22, 18), spacing=8)
        lay.addWidget(label(title, Type.HEADING, True)); v.addWidget(p)
        return lay

    @staticmethod
    def _value(text: str, width: int = 74):
        l = label(text, Type.BODY, True); l.setFixedWidth(width); l.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return l

    # ---------------------------------------------------------------- sections
    def _general(self, v):
        g = self._panel(v, "General")
        self.game_dir = LiquidGlassInput(self.s.game_dir); self.game_dir.editingFinished.connect(self._game_dir_changed)
        b = LiquidGlassButton("Browse", "folder"); b.clicked.connect(self._browse_dir)
        g.addLayout(row("Game directory", "Instances, mods and packs live here.", side_by_side(self.game_dir, b), True))
        self.loglevel = LiquidGlassDropdown(); self.loglevel.setFixedWidth(150)
        for lv in ("ERROR", "WARNING", "INFO", "DEBUG"):
            self.loglevel.addItem(lv, lv)
        self.loglevel.setCurrentIndex(max(0, self.loglevel.findData(self.s.log_level)))
        self.loglevel.currentIndexChanged.connect(self._loglevel_changed)
        logs = LiquidGlassIconButton("folder", "Open the log folder", "secondary"); logs.clicked.connect(lambda: self._open(LOG_DIR))
        g.addLayout(row("Log level", "Logs are written to ~/.suffer_launcher/logs; tokens are always masked.", side_by_side(self.loglevel, logs)))

    def _java(self, v):
        g = self._panel(v, "Java runtime")
        self.java_combo = LiquidGlassDropdown(); self.java_combo.setMinimumWidth(330)
        self.java_combo.addItem("Automatic (recommended)", ""); self.java_combo.addItem("Detecting installed Java…", None)
        self.java_combo.currentIndexChanged.connect(self._java_combo_changed)
        g.addLayout(row("Java", "Automatic picks a compatible Java for each Minecraft version and downloads the official runtime if none is installed.", self.java_combo, True))
        self.java = LiquidGlassInput(self.s.java_path, "Auto-detect"); self.java.editingFinished.connect(self._java_changed)
        b = LiquidGlassButton("Browse", "folder"); b.clicked.connect(self._browse_java)
        g.addLayout(row("Java executable", "Leave empty to detect automatically.", side_by_side(self.java, b), True))
        self.jvm = LiquidGlassInput(self.s.jvm_args, "e.g. -XX:+UseG1GC -Dfile.encoding=UTF-8"); self.jvm.editingFinished.connect(self._jvm_changed)
        g.addLayout(row("JVM arguments", "Applied to every instance without its own arguments.", self.jvm, True))
        m = self._panel(v, "Memory")
        self.ram = LiquidGlassSlider(1024, 32768, self.s.ram_mb, 512); self.ram_lbl = self._value(memory_text(self.s.ram_mb))
        self.ram.valueChanged.connect(self._ram_changed)
        m.addLayout(row("Default memory", "Used by instances that don't set their own value.", side_by_side(self.ram, self.ram_lbl), True))
        self.ram_min = LiquidGlassSlider(0, 16384, self.s.ram_min_mb, 512); self.ram_min_lbl = self._value(self._min_text(self.s.ram_min_mb))
        self.ram_min.valueChanged.connect(self._ram_min_changed)
        m.addLayout(row("Minimum memory", "Initial heap (-Xms). Leave on automatic unless you know you need it.", side_by_side(self.ram_min, self.ram_min_lbl), True))

    def _downloads(self, v):
        g = self._panel(v, "Downloads")
        self.limit = LiquidGlassSlider(0, 51200, self.s.download_limit_kbps, 256); self.limit_lbl = self._value(self._limit_text(self.s.download_limit_kbps), 84)
        self.limit.valueChanged.connect(self._limit_changed)
        g.addLayout(row("Download speed limit", "Applies to game, library and Java downloads.", side_by_side(self.limit, self.limit_lbl), True))
        self.jobs = LiquidGlassSlider(1, 4, self.s.download_max_jobs, 1); self.jobs_lbl = self._value(str(self.s.download_max_jobs), 84)
        self.jobs.valueChanged.connect(self._jobs_changed)
        g.addLayout(row("Simultaneous downloads", "Queued downloads that run at the same time (the game's own file downloads always use several connections).", side_by_side(self.jobs, self.jobs_lbl), True))

    def _mods(self, v):
        g = self._panel(v, "Mods")
        self.cf_key = LiquidGlassInput(); self.cf_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.cf_key.setPlaceholderText("Key saved – paste a new one to replace it" if self.ctx.curseforge_key() else "Paste your CurseForge API key")
        self.cf_key.editingFinished.connect(self._cf_key_changed)
        b = LiquidGlassButton("Remove", "trash"); b.clicked.connect(self._cf_key_clear)
        g.addLayout(row("CurseForge API key", "Optional. Keys are personal: get yours free at console.curseforge.com. It is stored like sign-in tokens (encrypted), never in settings.json. Modrinth needs no key.",
                        side_by_side(self.cf_key, b), True))

    def _appearance(self, v):
        s = self.s
        g = self._panel(v, "Liquid Black Hole")
        self.theme = LiquidGlassDropdown(); self.theme.setFixedWidth(250)
        for p in THEMES.values():
            self.theme.addItem(p.name, p.id)
        self.theme.setCurrentIndex(max(0, self.theme.findData(s.theme)))
        self.theme.currentIndexChanged.connect(self._theme_changed)
        g.addLayout(row("Theme", "Liquid Black Hole is purple and blue. Blueshift and Redshift use the same glass with other light.", self.theme))
        self.intensity = LiquidGlassSlider(50, 150, s.glass_intensity, 5); self.intensity_lbl = self._value(f"{s.glass_intensity} %")
        self.intensity.valueChanged.connect(self._intensity_changed)
        g.addLayout(row("Glass intensity", "How strongly light plays on edges and surfaces.", side_by_side(self.intensity, self.intensity_lbl), True))
        self.glow = LiquidGlassToggle(s.mouse_glow); self.glow.toggled.connect(lambda on: self._set("mouse_glow", on))
        g.addLayout(row("Mouse glow", "A soft light that follows the pointer and shines through the glass.", self.glow))
        self.anim = LiquidGlassToggle(s.animations); self.anim.toggled.connect(lambda on: self._set("animations", on))
        g.addLayout(row("UI animations", "Hover, click and page-transition effects." + (" Your system asks for reduced motion, so they stay off." if prefers_reduced_motion() else ""), self.anim))
        self.performance = LiquidGlassDropdown(); self.performance.setFixedWidth(250)
        for text, key in PERFORMANCE:
            self.performance.addItem(text, key)
        self.performance.setCurrentIndex(max(0, self.performance.findData(s.performance_mode)))
        self.performance.currentIndexChanged.connect(lambda _: self._set("performance_mode", self.performance.currentData()))
        g.addLayout(row("Performance mode", "Balanced: no light on the glass surfaces. Low power: also no pointer light, no page transitions, and never two videos at once.", self.performance))
        self.ingame = LiquidGlassToggle(s.ingame_menu); self.ingame.toggled.connect(lambda on: self._set("ingame_menu", on))
        g.addLayout(row("Black hole menu in Minecraft", f"The game's own menus get the black hole, the pointer light and this glass. Needs {ingame.needs()}.", self.ingame))
        self.opening = LiquidGlassToggle(s.ingame_opening); self.opening.toggled.connect(lambda on: self._set("ingame_opening", on))
        g.addLayout(row("Opening scene in Minecraft", "While the game loads, Steve plays with a small black hole. Then he kicks it into the Mojang logo, and it swallows everything and becomes the menu. A click or the space bar hurries it.", self.opening))

        b = self._panel(v, "Background")
        self.video = LiquidGlassToggle(s.background == "video"); self.video.toggled.connect(self._video_changed)
        b.addLayout(row("Background video", "Pauses by itself while the launcher is minimised or in the background.", self.video))
        self.video_dir = LiquidGlassInput(s.background_dir, "Built-in videos"); self.video_dir.editingFinished.connect(self._video_dir_changed)
        pick = LiquidGlassButton("Browse", "folder"); pick.clicked.connect(self._browse_videos)
        self.dir_open = LiquidGlassIconButton("external", "Open this folder", "secondary"); self.dir_open.clicked.connect(lambda: self._open(self._video_folder()))
        self.dir_reset = LiquidGlassIconButton("close", "Use the built-in videos", "secondary"); self.dir_reset.clicked.connect(lambda: self._use_folder(""))
        b.addLayout(row("Video folder", "Every video in this folder is played (MP4, M4V, MOV, WebM, MKV). Empty = the built-in ones.", side_by_side(self.video_dir, pick, self.dir_open, self.dir_reset), True))
        self.status = label("", Type.CAPTION, False, "text2", wrap=True)
        self.refresh_btn = LiquidGlassButton("Refresh", "refresh"); self.refresh_btn.clicked.connect(self.ctx.backgroundRefresh)
        b.addLayout(row("Playlist", "Reads the folder again after you added or removed videos.", side_by_side(self.status, self.refresh_btn), True))
        self.interval = LiquidGlassSlider(5, 120, s.background_interval_s, 5); self.interval_lbl = self._value(f"{s.background_interval_s} s")
        self.interval.valueChanged.connect(self._interval_changed)
        b.addLayout(row("Time per video", "Then the next video of the playlist follows. A single video simply loops.", side_by_side(self.interval, self.interval_lbl), True))
        self.crossfade = LiquidGlassToggle(s.background_crossfade); self.crossfade.toggled.connect(lambda on: self._set("background_crossfade", on))
        b.addLayout(row("Crossfade", "Blends one video into the next. For about a second two videos are decoded at once; switch it off on slow computers.", self.crossfade))
        self.fb_image, self.fb_gradient = LiquidGlassRadioButton("Still image"), LiquidGlassRadioButton("Dark gradient")
        self.fb_group = QButtonGroup(self); self.fb_group.addButton(self.fb_image, 0); self.fb_group.addButton(self.fb_gradient, 1)
        (self.fb_image if self._fallback() == "static" else self.fb_gradient).set_state(True)
        self.fb_group.idClicked.connect(lambda i: self._fallback_changed(("static", "procedural")[i]))
        fb = side_by_side(self.fb_image, self.fb_gradient); fb.layout().setSpacing(14)
        b.addLayout(row("Without video", "Shown while the video is off, loading or cannot be played.", fb))

    def _about(self, v):
        p = LiquidGlassPanel(); h = panel_layout(p, vertical=False, margins=(24, 20, 24, 22), spacing=20); v.addWidget(p)
        h.addWidget(Logo(76))
        col = QVBoxLayout(); col.setSpacing(2); col.addStretch(1)
        col.addWidget(label("Suffer Launcher", 22, True)); col.addWidget(label(f"Version {__version__}  ·  {CODENAME}", Type.LABEL, False, "text2")); col.addStretch(1)
        h.addLayout(col, 1)

    # ---------------------------------------------------------------- state
    def on_show(self):
        self.sync_controls()
        if self._java_loaded:
            return
        self._java_loaded = True
        self.javaFound.connect(self._fill_java)
        threading.Thread(target=self._detect_java, daemon=True).start()

    def on_close(self):
        super().on_close(); self._flush()

    def hideEvent(self, e):
        self._flush(); super().hideEvent(e)

    def _flush(self):
        if self._save.isActive():
            self._save.stop(); self.ctx.apply_settings()

    def _set(self, name: str, value) -> None:
        setattr(self.s, name, value)
        self.ctx.apply_settings()

    def sync_controls(self, *_):
        """Show values that were changed elsewhere (cloud sync can change the background and the animations)."""
        s = self.s
        for w, on in ((self.video, s.background == "video"), (self.anim, s.animations), (self.glow, s.mouse_glow), (self.crossfade, s.background_crossfade), (self.ingame, s.ingame_menu), (self.opening, s.ingame_opening)):
            if w.isChecked() != on:
                w.set_state(on)
        for box, value in ((self.theme, s.theme), (self.performance, s.performance_mode)):
            if box.currentData() != value:
                old = box.blockSignals(True); box.setCurrentIndex(max(0, box.findData(value))); box.blockSignals(old); box.update()
        (self.fb_image if self._fallback() == "static" else self.fb_gradient).set_state(True)
        self.opening.setEnabled(s.ingame_menu)                      # the scene is part of the menu
        on = s.background == "video"
        for w in (self.interval, self.interval_lbl, self.crossfade, self.refresh_btn):
            w.setEnabled(on)
        self.dir_reset.setEnabled(bool(s.background_dir))
        if not self.video_dir.hasFocus() and not self.video_dir.hasError() and self.video_dir.text() != s.background_dir:
            self.video_dir.setText(s.background_dir)

    def _show_status(self, st) -> None:
        if st is not None:
            self.status.setText(st.text())
            self.status.setRole("warning" if (st.problems or st.reason) else "text2")

    # ---------------------------------------------------------------- appearance
    def _fallback(self) -> str:
        """The picture used without video. `background` itself names it while the video is off (also in older settings files)."""
        return self.s.background if self.s.background != "video" else self.s.background_fallback

    def _video_changed(self, on: bool):
        if on:
            self.s.background_fallback = self._fallback(); self.s.background = "video"
        else:
            self.s.background = self.s.background_fallback
        self.ctx.apply_settings()

    def _fallback_changed(self, kind: str):
        self.s.background_fallback = kind
        if self.s.background != "video":
            self.s.background = kind
        self.ctx.apply_settings()

    def _theme_changed(self, _):
        self._set("theme", self.theme.currentData())

    def _intensity_changed(self, v: int):
        self.s.glass_intensity = v; self.intensity_lbl.setText(f"{v} %"); self._save.start()

    def _interval_changed(self, v: int):
        self.s.background_interval_s = v; self.interval_lbl.setText(f"{v} s"); self._save.start()

    def _video_folder(self) -> Path:
        return Path(self.s.background_dir) if self.s.background_dir else BLACKHOLE_VIDEO_DIR

    def _browse_videos(self):
        d = QFileDialog.getExistingDirectory(self, "Folder with background videos", str(self._video_folder()))
        if d:
            self._use_folder(d)

    def _video_dir_changed(self):
        t = self.video_dir.text().strip().strip('"')
        if t != self.s.background_dir:
            self._use_folder(t)

    def _use_folder(self, d: str):
        if d and not Path(d).is_dir():
            self.video_dir.setError(True)
            self.notify("This folder does not exist", d, "warning"); return
        if d and Path(d) == BLACKHOLE_VIDEO_DIR:
            d = ""
        self.video_dir.setError(False); self.video_dir.setText(d)
        self._set("background_dir", d)

    @staticmethod
    def _open(folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    # ---------------------------------------------------------------- java
    def _detect_java(self):
        from ..java.detect import detect_all
        from ..minecraft.paths import GamePaths
        found = detect_all(extra_roots=[GamePaths(Path(self.s.game_dir)).runtime])
        try:
            self.javaFound.emit(found)
        except RuntimeError:                              # the window was closed meanwhile
            pass

    def _fill_java(self, installs: list):
        old = self.java_combo.blockSignals(True)
        self.java_combo.clear(); self.java_combo.addItem("Automatic (recommended)", "")
        for j in installs:
            self.java_combo.addItem(j.label(), str(j.path))
        if self.s.java_path and self.java_combo.findData(self.s.java_path) < 0:
            self.java_combo.addItem(f"Custom  {self.s.java_path}", self.s.java_path)
        self.java_combo.setCurrentIndex(max(0, self.java_combo.findData(self.s.java_path)))
        self.java_combo.blockSignals(old); self.java_combo.update()

    def _java_combo_changed(self, _):
        data = self.java_combo.currentData()
        if data is not None:
            self.s.java_path = data; self.java.setText(data); self.ctx.apply_settings()

    def _browse_java(self):
        f, _ = QFileDialog.getOpenFileName(self, "Java executable", self.s.java_path or str(Path.home()))
        if f:
            self.java.setText(f); self._java_changed()

    def _java_changed(self):
        self._set("java_path", self.java.text().strip())

    def _jvm_changed(self):
        self._set("jvm_args", self.jvm.text().strip())

    def _ram_changed(self, v: int):
        self.s.ram_mb = v; self.ram_lbl.setText(memory_text(v)); self._save.start()

    @staticmethod
    def _min_text(mb: int) -> str:
        return "Auto" if mb <= 0 else memory_text(mb)

    def _ram_min_changed(self, v: int):
        self.s.ram_min_mb = v; self.ram_min_lbl.setText(self._min_text(v)); self._save.start()

    # ---------------------------------------------------------------- general, downloads, mods
    def _browse_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Game directory", self.s.game_dir)
        if d:
            self.game_dir.setText(d); self._game_dir_changed()

    def _game_dir_changed(self):
        t = self.game_dir.text().strip()
        if t and t != self.s.game_dir:
            self.s.game_dir = t
            self.ctx.apply_settings(); self.ctx.reload_store()

    def _loglevel_changed(self, _):
        from ..utils.logging_setup import setup_logging
        self._set("log_level", self.loglevel.currentData())
        setup_logging(self.s.log_level, LOG_DIR)

    @staticmethod
    def _limit_text(kbps: int) -> str:
        return "Unlimited" if kbps <= 0 else (f"{kbps / 1024:.1f} MB/s" if kbps >= 1024 else f"{kbps} KB/s")

    def _limit_changed(self, v: int):
        self.s.download_limit_kbps = v; self.limit_lbl.setText(self._limit_text(v)); self._save.start()

    def _jobs_changed(self, v: int):
        self.s.download_max_jobs = v; self.jobs_lbl.setText(str(v)); self._save.start()

    def _cf_key_changed(self):
        t = self.cf_key.text().strip()
        if t:
            self.ctx.set_curseforge_key(t)
            self.cf_key.clear(); self.cf_key.setPlaceholderText("Key saved – paste a new one to replace it")

    def _cf_key_clear(self):
        self.ctx.set_curseforge_key("")
        self.cf_key.clear(); self.cf_key.setPlaceholderText("Paste your CurseForge API key")
