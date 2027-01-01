from __future__ import annotations
import collections
import time
from pathlib import Path
from typing import Optional
from PySide6.QtCore import QObject, Signal
from .core import ingame
from .core.config import Settings
from .core.instances import InstanceStore, Instance
from .services.launch import LaunchService
from .accounts.microsoft import AuthError, MicrosoftAuth
from .accounts.secrets import default_secret_store
from .accounts.store import AccountManager, AccountStore, ensure_default_account
from .paths import USER_DIR
import os
from .services.accounts import AccountService
from .services.tasks import TaskRunner
from .services.downloads import DownloadService
from .services.cloud import CloudService
from .services.thumbs import ThumbnailService
from .cloud.manager import CloudManager
from .cloud.sync import LocalData
from .downloads.center import DownloadCenter
from .services.images import ImageCache
from .downloads.engine import Downloader
from .mods.curseforge import CurseForge
from .mods.manager import ModManager
from .mods.modrinth import Modrinth
from .services.engine import LaunchConfig
from .ui.anim import Motion
from . import __version__

PAGE_HOME, PAGE_INSTANCES, PAGE_MODS, PAGE_STORE, PAGE_WORLDS, PAGE_SCREENSHOTS, PAGE_DOWNLOADS, PAGE_CLOUD, PAGE_PACKS, PAGE_ACCOUNTS, PAGE_SETTINGS = range(11)
DOUBLE_CLICK_S = .7


class AppContext(QObject):
    instancesChanged = Signal()
    settingsChanged = Signal()
    selectedChanged = Signal(str)
    navigate = Signal(int)
    launchProgress = Signal(str, int, str)
    launchDone = Signal(str, bool, str)
    gameLog = Signal(str, str)
    gameCrashed = Signal(str, str, str)
    accountsChanged = Signal()
    modsChanged = Signal()
    notice = Signal(str, str, str)               # title, text, tone (info | success | warning | error) -> shown as a notification
    backgroundStatus = Signal(object)            # what the background shows now (ui.liquid.background.BackgroundStatus)
    backgroundRefresh = Signal()                 # read the folder with the background videos again

    def __init__(self, user_dir: Path | None = None):
        super().__init__()
        user_dir = Path(user_dir or USER_DIR)
        self.settings = Settings.load(user_dir / "settings.json")
        self._started = self._stopped = 0.0
        self._own_menu_said: set[str] = set()
        self._without_mods: set[str] = set()         # profiles that shall start although their mods are still in the Vanilla set
        self._waiting: dict[tuple, int] = {}
        self.ask_mods = None                         # set by the window: ask_mods(instance, number of mods) asks the player and then launches
        Motion.configure(self.settings.animations, self.settings.performance_mode)
        self.store = InstanceStore(Path(self.settings.game_dir))
        self.launcher = LaunchService(self)
        self.launcher.progress.connect(self.launchProgress)
        self.launcher.finished.connect(self._on_finished)
        self.launcher.log.connect(self._on_log)
        self.launcher.crashed.connect(self.gameCrashed)
        # ---- accounts (tokens live in the secret store; accounts.json holds no secrets)
        self.secret_store = default_secret_store(user_dir)
        self.account_store = AccountStore(user_dir / "accounts.json")
        self.account_manager = AccountManager(self.account_store, self.secret_store, self._auth_factory,
                                              skin_dir=user_dir / "cache" / "skins")
        self.account_service = AccountService(self.account_manager, self)
        self.account_service.finished.connect(lambda *_: self.accountsChanged.emit())
        ensure_default_account(self.account_manager, self.settings.offline_username)
        self.downloads = DownloadCenter(user_dir / "downloads-history.json", self.settings.download_max_jobs, self.settings.download_limit_kbps * 1024)
        self.download_service = DownloadService(self.downloads, self)
        self.tasks = TaskRunner(self)
        self.thumbs = ThumbnailService(self)
        self.images = ImageCache(user_dir / "cache" / "images", self)
        self._providers = None
        self.cloud = CloudManager(self.settings, self.secret_store, user_dir / "cloud-state.json",
                                  LocalData(self.settings, self.store, self.account_manager, save_settings=self.settings.save))
        self.cloud_service = CloudService(self, self)
        self.background_status = None
        self.logs: collections.deque = collections.deque(maxlen=4000)   # last run's console, for the log window
        self.selected_id = self.settings.last_instance if self.store.get(self.settings.last_instance) else \
            (self.store.items[0].id if self.store.items else "")

    # -- selection
    def selected(self) -> Optional[Instance]:
        return self.store.get(self.selected_id)

    def select(self, iid: str):
        if iid != self.selected_id:
            self.selected_id = iid
            self.settings.last_instance = iid
            self.settings.save()
            self.selectedChanged.emit(iid)

    def instance_dir(self, inst: Instance) -> Path:
        return self.store.path_for(inst)

    # -- instance mutations
    def add_instance(self, inst: Instance):
        self.store.add(inst)
        if not self.selected_id:
            self.select(inst.id)
        self.instancesChanged.emit()

    def remove_instance(self, iid: str):
        self.store.remove(iid)
        if self.selected_id == iid:
            self.selected_id = self.store.items[0].id if self.store.items else ""
            self.selectedChanged.emit(self.selected_id)
        self.instancesChanged.emit()

    def change_version(self, iid: str, mc_version: str, loader: str):
        """Raises ModSetError if the game is running or files are locked (nothing is changed in that case)."""
        from .core.modsets import ModSetError
        if self.launcher.busy and self.launcher.running_id == iid:
            raise ModSetError("Close Minecraft first - the mod folders cannot be switched while the game is running.")
        self.store.change_version(iid, mc_version, loader)
        self._without_mods.discard(iid)
        self.instancesChanged.emit()

    # -- mods that were added while a profile was Vanilla
    def mods_waiting(self, inst) -> int:
        """Mods of the Vanilla set that this profile could use; 0 as soon as it has mods of its own. All files are read once, then the answer is remembered."""
        from .mods.adopt import stored, waiting
        d = self.instance_dir(inst)
        names = stored(d, inst.mc_version, inst.loader)
        if not names:
            return 0
        key = (inst.id, inst.modset_key, names)
        if key not in self._waiting:
            self._waiting[key] = waiting(d, inst.mc_version, inst.loader)
        return self._waiting[key]

    def mods_adopted(self, inst, res) -> None:
        """Say what has become of them (after mods.adopt.adopt)."""
        self.modsChanged.emit(); self.instancesChanged.emit()
        text = []
        if res.off:
            text.append("Switched off, because the game would not start with them: " + ", ".join(n for n, _ in res.off[:4]) + (f" and {len(res.off) - 4} more" if len(res.off) > 4 else "") + ".")
        if res.left:
            text.append(f"{res.left} file{'s' if res.left > 1 else ''} for other loaders stayed where {'they were' if res.left > 1 else 'it was'}.")
        if res.needs_api:
            text.append("Fabric API is missing: get it in the Mod Store.")
        self.notice.emit(f"{res.used} mod{'s' if res.used != 1 else ''} for {inst.loader}", " ".join(text), "warning" if res.needs_api else "success")

    def rename_instance(self, iid: str, name: str):
        inst = self.store.get(iid)
        if inst and name.strip():
            inst.name = name.strip(); self.store.save(); self.instancesChanged.emit()

    # -- settings
    def apply_settings(self):
        Motion.configure(self.settings.animations, self.settings.performance_mode)
        self.downloads.set_limit_bps(self.settings.download_limit_kbps * 1024)
        self.downloads.set_max_jobs(self.settings.download_max_jobs)
        self.settings.save()
        self.settingsChanged.emit()

    def set_active_account(self, aid: str):
        self.account_store.set_active(aid)
        self.accountsChanged.emit()

    def reload_store(self):
        self.store = InstanceStore(Path(self.settings.game_dir))
        self.cloud.local.store = self.store
        if not self.store.get(self.selected_id):
            self.selected_id = self.store.items[0].id if self.store.items else ""
            self.selectedChanged.emit(self.selected_id)
        self.instancesChanged.emit()

    # -- launching (real engine; see services/engine.py)
    def launch_config(self, inst) -> LaunchConfig:
        st = self.settings
        jvm = inst.jvm_args or st.jvm_args
        menu = ingame.menu_for(inst.mc_version, inst.loader)
        if menu and st.ingame_menu:
            jvm = ingame.start_arguments(menu, st.theme, self.instance_dir(inst) / "mods", jvm, st.ingame_opening)
        return LaunchConfig(root=Path(st.game_dir), java_path=st.java_path, ram_max_mb=inst.ram_mb or st.ram_mb,
                            ram_min_mb=inst.ram_min_mb or st.ram_min_mb, jvm_args=jvm,
                            limit_kbps=st.download_limit_kbps, workers=max(1, st.download_workers),
                            launcher_version=__version__, limiter=self.downloads.limiter, tracker_factory=self.downloads.tracked)

    # ---- mods
    def curseforge_key(self) -> str:
        return (os.environ.get("SUFFER_CURSEFORGE_API_KEY") or self.secret_store.get("curseforge_api_key") or "").strip()

    def set_curseforge_key(self, key: str):
        key = key.strip()
        if key:
            self.secret_store.set("curseforge_api_key", key)
        else:
            self.secret_store.delete("curseforge_api_key")
        self._providers = None
        self.accountsChanged.emit()

    def providers(self) -> dict:
        if self._providers is None:
            d = {"modrinth": Modrinth()}
            if self.curseforge_key():
                d["curseforge"] = CurseForge(self.curseforge_key())
            self._providers = d
        return self._providers

    def mod_manager(self, inst) -> ModManager:
        st = self.settings
        dl = Downloader(workers=max(1, st.download_workers), limiter=self.downloads.limiter)
        return ModManager(self.providers(), dl, self.instance_dir(inst), inst.mc_version, inst.loader, inst.modset_key,
                          tracker_factory=self.downloads.tracked)

    def ms_client_id(self) -> str:
        return (os.environ.get("SUFFER_MS_CLIENT_ID") or self.settings.ms_client_id or "").strip()

    def _auth_factory(self) -> MicrosoftAuth:
        return MicrosoftAuth(self.ms_client_id())              # raises AuthError("No ... client ID") when not configured

    def launch_selected(self):
        inst = self.selected()
        if not inst or self.launcher.busy:
            return
        acc = self.account_store.active()
        if acc is None:
            self.launchDone.emit(inst.id, False, "No account selected. Add or choose one on the Accounts page.")
            self.navigate.emit(PAGE_ACCOUNTS)
            return
        if self.ask_mods is not None and inst.id not in self._without_mods and (n := self.mods_waiting(inst)):
            self.ask_mods(inst, n)                                   # otherwise it would look like Vanilla
            return
        aid = acc.id
        self.logs.clear()
        if self.settings.ingame_menu and not ingame.menu_for(inst.mc_version, inst.loader):
            self._on_log(inst.id, f"[launcher] This instance keeps Minecraft's own menu. The black hole menu needs {ingame.needs()}.")
            if inst.id not in self._own_menu_said:                    # once, so that nobody waits for a menu that cannot come
                self._own_menu_said.add(inst.id)
                self.notice.emit(f"“{inst.name}” opens with Minecraft's own menu", f"The black hole menu needs {ingame.needs()}.", "info")
        self.launcher.launch(inst, self.launch_config(inst), lambda: self.account_manager.session_for(aid), self.instance_dir(inst))

    def launch_without_mods(self):
        self._without_mods.add(self.selected_id)
        self.launch_selected()

    def cancel_launch(self):
        self.launcher.cancel()

    def toggle_launch(self):
        """The Launch buttons: start the selected instance, or stop it while it is being prepared or running. The button changes its
        meaning at the first click, so the second one of a double click must not undo what the first one did."""
        now = time.monotonic()
        if self.launcher.busy:
            if now - self._started > DOUBLE_CLICK_S:
                self._stopped = now
                self.cancel_launch()
        elif now - self._stopped > DOUBLE_CLICK_S:
            self._started = now
            self.launch_selected()

    def _on_log(self, iid: str, line: str):
        self.logs.append(line)
        self.gameLog.emit(iid, line)

    def _on_finished(self, iid: str, ok: bool, msg: str):
        self.launcher.reset()
        self.accountsChanged.emit()                              # last_used / refreshed-token flags may have changed
        if ok:
            self.store.touch_played(iid)
            self.instancesChanged.emit()
        if msg == "Cancelled":
            self.notice.emit("Launch cancelled", "Minecraft was not started.", "info")
        self.launchDone.emit(iid, ok, msg)
