"""Find installed Java runtimes, read their real version, and choose one compatible with a Minecraft version."""
from __future__ import annotations
import glob
import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

log = logging.getLogger(__name__)
_EXE = "java.exe" if os.name == "nt" else "java"


@dataclass(frozen=True)
class JavaInstall:
    path: Path
    major: int
    version: str
    bits: int = 64
    source: str = ""

    def label(self) -> str:
        return f"Java {self.major}  ({self.version})  {self.path}"


def parse_java_version(output: str) -> Optional[tuple[int, str]]:
    """'1.8.0_392' -> (8, ..); '17.0.9' -> (17, ..); '21' -> (21, ..); 'openjdk version "21-ea"' -> (21, ..)."""
    m = re.search(r'version\s+"([^"]+)"', output)
    if not m:
        return None
    full = m.group(1)
    nums = re.match(r"(\d+)(?:\.(\d+))?", full)
    if not nums:
        return None
    major = int(nums.group(1))
    if major == 1 and nums.group(2):          # legacy scheme 1.x
        major = int(nums.group(2))
    return major, full


_probe_cache: dict[tuple[str, float], Optional[JavaInstall]] = {}


def probe(path: Path | str, source: str = "", timeout: float = 10.0) -> Optional[JavaInstall]:
    p = Path(path)
    try:
        key = (str(p), p.stat().st_mtime)
    except OSError:
        return None
    if key in _probe_cache:
        c = _probe_cache[key]
        return c if c is None else JavaInstall(c.path, c.major, c.version, c.bits, source or c.source)
    result = None
    try:
        out = subprocess.run([str(p), "-version"], capture_output=True, text=True, timeout=timeout,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
        text = (out.stderr or "") + (out.stdout or "")
        parsed = parse_java_version(text)
        if parsed:
            bits = 32 if re.search(r"\b(32-Bit|i386|x86\b)", text) and "64-Bit" not in text else 64
            result = JavaInstall(p, parsed[0], parsed[1], bits, source)
    except (OSError, subprocess.SubprocessError) as e:
        log.debug("java probe failed for %s: %s", p, e)
    _probe_cache[key] = result
    return result


def _expand(patterns: Iterable[str]) -> list[Path]:
    out: list[Path] = []
    for pat in patterns:
        out.extend(Path(g) for g in glob.glob(pat))
    return out


def candidate_paths(extra_roots: Iterable[Path] = ()) -> list[tuple[Path, str]]:
    c: list[tuple[Path, str]] = []
    jh = os.environ.get("JAVA_HOME")
    if jh:
        c.append((Path(jh) / "bin" / _EXE, "JAVA_HOME"))
    w = shutil.which("java")
    if w:
        c.append((Path(w), "PATH"))
    pats: list[str] = []
    if sys.platform == "win32":
        for env in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if base:
                for vendor in ("Java", "Eclipse Adoptium", "Microsoft", "Zulu", "BellSoft", "Amazon Corretto", "Semeru",
                               "AdoptOpenJDK", "Eclipse Foundation", "Programs/Eclipse Adoptium"):
                    pats.append(os.path.join(base, vendor, "*", "bin", "java.exe"))
        appdata = os.environ.get("APPDATA")
        if appdata:       # official Mojang launcher runtimes
            pats.append(os.path.join(appdata, ".minecraft", "runtime", "*", "*", "*", "bin", "java.exe"))
    elif sys.platform == "darwin":
        pats += ["/Library/Java/JavaVirtualMachines/*/Contents/Home/bin/java",
                 os.path.expanduser("~/Library/Java/JavaVirtualMachines/*/Contents/Home/bin/java")]
    else:
        pats += ["/usr/lib/jvm/*/bin/java", "/usr/java/*/bin/java", "/opt/*/bin/java", "/opt/java/*/bin/java"]
    home = os.path.expanduser("~")
    pats += [os.path.join(home, ".sdkman", "candidates", "java", "*", "bin", _EXE),
             os.path.join(home, ".jdks", "*", "bin", _EXE)]
    for p in _expand(pats):
        c.append((p, "system"))
    for root in extra_roots:                                  # launcher-managed runtimes
        for p in Path(root).glob(f"**/bin/{_EXE}"):
            c.append((p, "launcher"))
    return c


def detect_all(extra_roots: Iterable[Path] = ()) -> list[JavaInstall]:
    seen, out = set(), []
    for path, src in candidate_paths(extra_roots):
        try:
            real = path.resolve()
        except OSError:
            continue
        if real in seen or not real.is_file():
            continue
        seen.add(real)
        inst = probe(path, src)
        if inst:
            out.append(inst)
    out.sort(key=lambda j: (-j.major, str(j.path)))
    return out


def select_java(installs: list[JavaInstall], required_major: int) -> tuple[Optional[JavaInstall], bool]:
    """Best install for a required major. Returns (install, exact_match).
    Exact major preferred; otherwise the smallest newer one (never older - that cannot run the game).
    64-bit preferred. Java 8-era games prefer exactly 8 (older Forge/LWJGL2 are fragile on newer JVMs)."""
    ok = [j for j in installs if j.major >= required_major]
    if not ok:
        return None, False
    ok.sort(key=lambda j: (j.major != required_major, j.bits != 64, j.major))
    best = ok[0]
    return best, best.major == required_major
