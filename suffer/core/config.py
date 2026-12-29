from __future__ import annotations
import json
from dataclasses import dataclass, asdict, fields
from ..paths import USER_DIR

SETTINGS_FILE = USER_DIR / "settings.json"
# video = the black hole playlist, static = the still image, procedural = the painted dark gradient.
# The three values are older than the black hole theme and are also what Suffer Cloud syncs, so they must stay.
BACKGROUND_MODES = ("video", "procedural", "static")
BACKGROUND_FALLBACKS = ("static", "procedural")
THEME_IDS = ("liquid_blackhole", "blueshift", "redshift")
PERFORMANCE_MODES = ("quality", "balanced", "low")


def _int(v, lo: int, hi: int, default: int) -> int:
    try:
        return min(hi, max(lo, int(v)))
    except (TypeError, ValueError, OverflowError):
        return default


@dataclass
class Settings:
    game_dir: str = str(USER_DIR / "minecraft")
    java_path: str = ""            # empty = auto-detect
    ram_mb: int = 4096
    background: str = "video"      # video | procedural | static
    animations: bool = True
    last_instance: str = ""
    # --- 0.4.0 (all optional: 0.3.0 settings.json files load unchanged)
    ram_min_mb: int = 0            # 0 = JVM default
    jvm_args: str = ""
    download_limit_kbps: int = 0   # 0 = unlimited
    download_workers: int = 8
    download_max_jobs: int = 2     # simultaneous queued jobs in the Download Center
    log_level: str = "INFO"
    offline_username: str = "Player"   # legacy (0.4-dev): migrated into an offline account on first start
    cloud_url: str = ""                 # Suffer Cloud server (empty = cloud features off; env SUFFER_CLOUD_URL overrides)
    cloud_email: str = ""
    cloud_auto_sync: bool = False
    cloud_sync_minutes: int = 10
    cloud_sync_settings: bool = True
    cloud_sync_instances: bool = True
    cloud_sync_profiles: bool = True
    ms_client_id: str = ""             # Azure application (client) ID - public, not a secret; env SUFFER_MS_CLIENT_ID overrides
    # --- phase 9 appearance (`background` and `animations` above are part of it). Per device, so not synced to the cloud.
    theme: str = "liquid_blackhole"
    background_fallback: str = "static"   # what is shown while the video is off or cannot be played: static | procedural
    background_dir: str = ""              # folder with the background videos; empty = the built-in ones
    background_interval_s: int = 10       # seconds until the next video
    background_crossfade: bool = True
    mouse_glow: bool = True
    glass_intensity: int = 100            # percent
    performance_mode: str = "quality"     # quality | balanced | low
    ingame_menu: bool = True              # the black hole menu inside Minecraft (core/ingame.py)
    ingame_opening: bool = True           # and its opening scene in place of the loading screen: Steve kicks the black hole into the Mojang logo

    from_older_version = False             # see load()

    @classmethod
    def load(cls, path=SETTINGS_FILE) -> "Settings":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        known = {f.name for f in fields(cls)}
        s = cls(**{k: v for k, v in data.items() if k in known})
        if s.background not in BACKGROUND_MODES:
            s.background = "video"
        s.ram_mb = max(512, int(s.ram_mb))
        s._clean_appearance()
        s._path = path                     # save() writes back to the file the settings came from
        s.from_older_version = bool(data) and "theme" not in data      # written before phase 9 (not a field: never saved)
        return s

    def _clean_appearance(self) -> None:
        """A damaged or hand-edited file must never stop the launcher from starting."""
        d = Settings()
        for name, allowed in (("theme", THEME_IDS), ("background_fallback", BACKGROUND_FALLBACKS), ("performance_mode", PERFORMANCE_MODES)):
            if getattr(self, name) not in allowed:
                setattr(self, name, getattr(d, name))
        for name in ("background_crossfade", "mouse_glow", "animations", "ingame_menu", "ingame_opening"):
            if not isinstance(getattr(self, name), bool):
                setattr(self, name, getattr(d, name))
        if not isinstance(self.background_dir, str):
            self.background_dir = ""
        self.background_interval_s = _int(self.background_interval_s, 3, 600, d.background_interval_s)
        self.glass_intensity = _int(self.glass_intensity, 50, 150, d.glass_intensity)

    def save(self, path=None) -> None:
        path = path or getattr(self, "_path", SETTINGS_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        tmp.replace(path)
