"""Builds the real launch command, runs the game with captured/redacted logs, explains crashes."""
from __future__ import annotations
import collections
import logging
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from ..accounts.session import AuthSession
from ..utils.logging_setup import redact, redact_command, register_secret
from ..utils.safepath import safe_join
from .metadata import VersionMeta, build_arguments, current_arch, current_os
from .paths import GamePaths

log = logging.getLogger(__name__)


class LaunchError(Exception):
    pass


def split_args(s: str) -> list[str]:
    """Split a JVM-argument string on whitespace, honouring double quotes (Windows-path friendly)."""
    return [a[1:-1] if len(a) >= 2 and a[0] == '"' and a[-1] == '"' else a for a in re.findall(r'"[^"]*"|\S+', s or "")]


@dataclass
class LaunchSpec:
    meta: VersionMeta
    paths: GamePaths
    game_dir: Path
    java: Path
    auth: AuthSession
    ram_max_mb: int = 4096
    ram_min_mb: int = 0
    jvm_args: list = field(default_factory=list)
    extra_game_args: list = field(default_factory=list)
    width: int = 0
    height: int = 0
    launcher_name: str = "SufferLauncher"
    launcher_version: str = "0.4.0"
    logging_args: list = field(default_factory=list)
    assets_dir: str = ""


def classpath(spec: LaunchSpec, os_name: str, os_arch: str) -> list[Path]:
    cp: list[Path] = []
    for lib in spec.meta.libraries(os_name, os_arch):
        if lib.artifact:
            p = safe_join(spec.paths.libraries, lib.artifact.path)
            if not p.is_file():
                raise LaunchError(f"Library missing: {lib.artifact.path}")
            if p not in cp:
                cp.append(p)
    jar = spec.paths.version_jar(spec.meta.jar_id)
    if not jar.is_file():
        raise LaunchError(f"Game jar missing: {jar.name}")
    cp.append(jar)
    return cp


def build_command(spec: LaunchSpec, os_name: Optional[str] = None, os_arch: Optional[str] = None) -> list[str]:
    os_name, os_arch = os_name or current_os(), os_arch or current_arch()
    if spec.ram_min_mb and spec.ram_min_mb > spec.ram_max_mb:
        raise LaunchError("Minimum RAM cannot be larger than maximum RAM")
    sep = ";" if os_name == "windows" else ":"
    cp = sep.join(str(p) for p in classpath(spec, os_name, os_arch))
    a = spec.auth
    variables = {
        "auth_player_name": a.username, "auth_uuid": a.uuid, "auth_access_token": a.access_token,
        "auth_session": a.access_token, "auth_xuid": a.xuid, "clientid": a.client_id, "user_type": a.user_type,
        "user_properties": "{}", "version_name": spec.meta.id, "version_type": spec.meta.type,
        "game_directory": str(spec.game_dir), "assets_root": str(spec.paths.assets),
        "game_assets": spec.assets_dir or str(spec.paths.assets), "assets_index_name": spec.meta.asset_index_id,
        "natives_directory": str(spec.paths.natives_dir(spec.meta.id)), "library_directory": str(spec.paths.libraries),
        "classpath": cp, "classpath_separator": sep, "launcher_name": spec.launcher_name,
        "launcher_version": spec.launcher_version, "resolution_width": spec.width, "resolution_height": spec.height,
    }
    features = {"has_custom_resolution": bool(spec.width and spec.height), "is_demo_user": False}
    jvm, game = build_arguments(spec.meta, variables, features, os_name, os_arch)
    if a.access_token and not a.is_offline:
        register_secret(a.access_token)
    user = list(spec.jvm_args)
    mem = []
    if not any(x.startswith("-Xmx") for x in user):
        mem.append(f"-Xmx{int(spec.ram_max_mb)}M")
    if spec.ram_min_mb and not any(x.startswith("-Xms") for x in user):
        mem.append(f"-Xms{int(spec.ram_min_mb)}M")
    return [str(spec.java)] + mem + user + jvm + list(spec.logging_args) + [spec.meta.main_class] + game + list(spec.extra_game_args)


# ------------------------------------------------------------------ running
class GameProcess:
    def __init__(self, command: list[str], cwd: Path, on_line: Optional[Callable[[str], None]] = None, tail: int = 500):
        self.command, self.cwd = command, Path(cwd)
        self.on_line = on_line or (lambda s: None)
        self.tail: collections.deque[str] = collections.deque(maxlen=tail)
        self.started_at = 0.0
        self.proc: Optional[subprocess.Popen] = None
        self._reader: Optional[threading.Thread] = None

    def start(self):
        self.cwd.mkdir(parents=True, exist_ok=True)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        log.info("starting game: %s", " ".join(redact_command(self.command)))
        self.started_at = time.time()
        try:
            self.proc = subprocess.Popen(self.command, cwd=self.cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                                         bufsize=1, creationflags=flags)
        except OSError as e:
            raise LaunchError(f"Could not start Java ({self.command[0]}): {e}") from e
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self):
        assert self.proc and self.proc.stdout
        for line in self.proc.stdout:
            line = redact(line.rstrip("\r\n"))
            self.tail.append(line)
            try:
                self.on_line(line)
            except Exception:  # noqa: BLE001 - a UI callback must never kill the reader
                log.exception("log callback failed")

    def wait(self) -> int:
        assert self.proc
        code = self.proc.wait()
        if self._reader:
            self._reader.join(timeout=5)
        if self.proc.stdout:
            self.proc.stdout.close()
        return code

    def terminate(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    @property
    def running(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)


# ------------------------------------------------------------------ crashes
@dataclass
class CrashReport:
    exit_code: int
    summary: str
    hints: list = field(default_factory=list)
    report_file: Optional[Path] = None
    log_tail: list = field(default_factory=list)

    def text(self) -> str:
        parts = [f"Minecraft exited with code {self.exit_code}.", self.summary]
        parts += [f"• {h}" for h in self.hints]
        if self.report_file:
            parts.append(f"Crash report: {self.report_file}")
        return "\n".join(p for p in parts if p)


_PATTERNS = [
    (r"UnsupportedClassVersionError", "The Java version is too old for this game/mod. Pick a newer Java in Settings (or let the launcher choose)."),
    (r"java\.lang\.OutOfMemoryError", "Minecraft ran out of memory. Increase the RAM limit for this instance."),
    (r"Could not reserve enough space|Invalid maximum heap size|Too small initial heap",
     "The memory setting is invalid for this system. Lower the RAM limit (32-bit Java cannot use much RAM)."),
    (r"Unrecognized VM option|Unrecognized option|Error: Could not create the Java Virtual Machine",
     "A JVM argument is not supported by this Java version. Check the custom JVM arguments."),
    (r"Mixin apply failed|InvalidInjectionException|NoSuchMethodError|NoClassDefFoundError|ClassNotFoundException|Missing or unsupported mandatory dependencies|Incompatible mod set",
     "A mod looks incompatible or is missing a dependency. Disable recently added mods or check their required versions/loader."),
    (r"GLFW error|Failed to create the GLFW|OpenGL|pixel format not accelerated",
     "Graphics/OpenGL problem. Update your GPU drivers."),
    (r"(?:at |//)suffer\.menu\.", "The black hole menu was involved. You can switch it off under Settings → Appearance and start the game again."),
    (r"Failed to download|UnknownHostException|Connection (timed out|refused)", "A network error occurred while the game was starting."),
]


def analyze_exit(game_dir: Path, exit_code: int, tail: list[str], started_at: float) -> Optional[CrashReport]:
    if exit_code == 0:
        return None
    game_dir = Path(game_dir)
    report_file, report_text = None, ""
    crash_dir = game_dir / "crash-reports"
    if crash_dir.is_dir():
        fresh = [p for p in crash_dir.glob("crash-*.txt") if p.stat().st_mtime >= started_at - 2]
        if fresh:
            report_file = max(fresh, key=lambda p: p.stat().st_mtime)
            report_text = report_file.read_text(encoding="utf-8", errors="replace")[:20000]
    hs = [p for p in game_dir.glob("hs_err_pid*.log") if p.stat().st_mtime >= started_at - 2]
    if hs and not report_file:
        report_file = max(hs, key=lambda p: p.stat().st_mtime)
        report_text = report_file.read_text(encoding="utf-8", errors="replace")[:20000]
    haystack = "\n".join(tail) + "\n" + report_text
    hints = [msg for pat, msg in _PATTERNS if re.search(pat, haystack)]
    if exit_code in (137, -9, 143, -15) and not hints:
        hints.append("The game process was killed (by you, the system or an out-of-memory killer).")
    desc = re.search(r"^Description:\s*(.+)$", report_text, re.M)
    if desc:
        summary = f"Crash: {desc.group(1).strip()}"
    elif hs:
        summary = "The Java VM crashed (hs_err report found)."
    else:
        summary = "The game stopped unexpectedly."
    return CrashReport(exit_code, summary, hints, report_file, list(tail)[-60:])
