from __future__ import annotations
import json, shutil, uuid, datetime as dt
from dataclasses import dataclass, asdict, field, fields
from pathlib import Path
from typing import Optional

LOADERS = ("Vanilla", "Fabric", "Forge", "NeoForge", "Quilt")
DEFAULT_VERSIONS = ("26.3", "1.21.11", "1.21.4", "1.20.4", "1.20.1", "1.19.4", "1.18.2", "1.16.5", "1.12.2", "1.8.9")
# loader -> Cloud UI asset used as the instance icon
LOADER_ICON = {"Vanilla": "grass-block-app-icon", "Fabric": "crafting-table-app-icon",
               "Forge": "anvil-icon", "NeoForge": "furnace-icon", "Quilt": "enchanting-table-icon"}


@dataclass
class Instance:
    name: str
    mc_version: str = "1.21.11"
    loader: str = "Vanilla"
    ram_mb: int = 0                      # 0 = use launcher default
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    created: str = field(default_factory=lambda: dt.datetime.now().isoformat(timespec="seconds"))
    last_played: str = ""
    # --- 0.4.0 (defaults keep 0.3.0 instances valid)
    java_path: str = ""                  # empty = launcher setting / automatic
    jvm_args: str = ""                   # empty = launcher setting
    ram_min_mb: int = 0
    loader_version: str = ""             # empty = newest stable
    custom_icon: str = ""                # file name (inside the instance folder) of user artwork; empty = loader icon
    schema_version: int = 2

    @property
    def modset_key(self) -> str:
        from .modsets import modset_key
        return modset_key(self.mc_version, self.loader)

    @property
    def icon(self) -> str:
        return LOADER_ICON.get(self.loader, "grass-block-app-icon")

    @property
    def meta(self) -> str:
        return self.mc_version if self.loader == "Vanilla" else f"{self.mc_version} · {self.loader}"

    def last_played_text(self) -> str:
        if not self.last_played:
            return "Never played"
        try:
            d = dt.datetime.fromisoformat(self.last_played)
        except ValueError:
            return "Never played"
        delta = dt.datetime.now() - d
        if delta.days >= 1:
            return f"{delta.days} day{'s' if delta.days != 1 else ''} ago"
        if delta.seconds >= 3600:
            return f"{delta.seconds // 3600} h ago"
        return "Just now" if delta.seconds < 120 else f"{delta.seconds // 60} min ago"


class InstanceStore:
    def __init__(self, game_dir: Path):
        self.game_dir = Path(game_dir)
        self.file = self.game_dir / "suffer_instances.json"
        self.items: list[Instance] = []
        self.load()

    # -- persistence
    def load(self) -> None:
        self.items = []
        try:
            raw = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        known = {f.name for f in fields(Instance)}
        for d in raw if isinstance(raw, list) else []:
            try:
                self.items.append(Instance(**{k: v for k, v in d.items() if k in known}))
            except TypeError:
                continue

    def save(self) -> None:
        self.game_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps([asdict(i) for i in self.items], indent=2), encoding="utf-8")
        tmp.replace(self.file)

    # -- queries
    def get(self, iid: str) -> Optional[Instance]:
        return next((i for i in self.items if i.id == iid), None)

    def path_for(self, inst: Instance) -> Path:
        return self.game_dir / "instances" / inst.id

    @property
    def backups_dir(self) -> Path:
        return self.game_dir / "backups"

    def icon_path(self, inst: Instance) -> Path | None:
        p = self.path_for(inst) / inst.custom_icon if inst.custom_icon else None
        return p if p and p.is_file() else None

    # -- mutations
    def add(self, inst: Instance) -> Instance:
        self.items.append(inst)
        base = self.path_for(inst)
        for sub in ("mods", "resourcepacks", "saves"):
            (base / sub).mkdir(parents=True, exist_ok=True)
        self.save()
        return inst

    def remove(self, iid: str, delete_files: bool = True) -> None:
        inst = self.get(iid)
        if not inst:
            return
        self.items.remove(inst)
        if delete_files:
            shutil.rmtree(self.path_for(inst), ignore_errors=True)
        self.save()

    def change_version(self, iid: str, mc_version: str, loader: str, loader_version: str = "") -> Instance:
        """Change version/loader. Mods are kept per (version, loader): the old set is stored away and the new
        set (if it exists) is restored. Raises ModSetError (nothing changed) if files cannot be moved."""
        from .modsets import ModSetManager
        inst = self.get(iid)
        if inst is None:
            raise KeyError(iid)
        old = (inst.mc_version, inst.loader, inst.loader_version)
        mgr = ModSetManager(self.path_for(inst))
        mgr.activate(inst.modset_key)               # legacy data: make sure current live files are filed under the OLD set
        inst.mc_version, inst.loader, inst.loader_version = mc_version, loader, loader_version
        try:
            mgr.activate(inst.modset_key)
        except Exception:
            inst.mc_version, inst.loader, inst.loader_version = old
            raise
        self.save()
        return inst

    def touch_played(self, iid: str) -> None:
        inst = self.get(iid)
        if inst:
            inst.last_played = dt.datetime.now().isoformat(timespec="seconds")
            self.save()
