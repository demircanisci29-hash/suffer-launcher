"""Local mod / resource-pack management (pure Python, no Qt)."""
from __future__ import annotations
import json, re
from dataclasses import dataclass
from pathlib import Path

DISABLED = ".disabled"


@dataclass
class ModFile:
    name: str          # display name (without .jar / .disabled)
    path: Path
    enabled: bool
    size: int


@dataclass
class PackFile:
    name: str
    path: Path
    enabled: bool
    kind: str          # "zip" | "folder"
    size: int


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


# ---------------------------------------------------------------- mods
def list_mods(instance_dir: Path) -> list[ModFile]:
    mods_dir = Path(instance_dir) / "mods"
    out: list[ModFile] = []
    if not mods_dir.is_dir():
        return out
    for p in sorted(mods_dir.iterdir(), key=lambda x: x.name.lower()):
        if not p.is_file():
            continue
        n = p.name
        if n.endswith(".jar"):
            out.append(ModFile(n[:-4], p, True, p.stat().st_size))
        elif n.endswith(".jar" + DISABLED):
            out.append(ModFile(n[: -len(".jar" + DISABLED)], p, False, p.stat().st_size))
    return out


def set_mod_enabled(path: Path, enabled: bool) -> Path:
    path = Path(path)
    if enabled and path.name.endswith(DISABLED):
        new = path.with_name(path.name[: -len(DISABLED)])
    elif not enabled and path.name.endswith(".jar"):
        new = path.with_name(path.name + DISABLED)
    else:
        return path
    path.rename(new)
    return new


# ------------------------------------------------------- resource packs
_RP_RE = re.compile(r"^resourcePacks:(.*)$")


def _read_options(opt: Path) -> list[str]:
    return opt.read_text(encoding="utf-8").splitlines() if opt.is_file() else []


def get_active_packs(instance_dir: Path) -> list[str]:
    """Return the resourcePacks list from options.txt, e.g. ["vanilla", "file/Foo.zip"]."""
    for line in _read_options(Path(instance_dir) / "options.txt"):
        m = _RP_RE.match(line.strip())
        if m:
            try:
                val = json.loads(m.group(1))
                return [str(x) for x in val] if isinstance(val, list) else []
            except ValueError:
                return []
    return []


def set_active_packs(instance_dir: Path, packs: list[str]) -> None:
    opt = Path(instance_dir) / "options.txt"
    lines = _read_options(opt)
    new_line = "resourcePacks:" + json.dumps(packs, separators=(",", ":"))
    for i, line in enumerate(lines):
        if _RP_RE.match(line.strip()):
            lines[i] = new_line
            break
    else:
        lines.append(new_line)
    opt.parent.mkdir(parents=True, exist_ok=True)
    opt.write_text("\n".join(lines) + "\n", encoding="utf-8")


def list_resourcepacks(instance_dir: Path) -> list[PackFile]:
    rp_dir = Path(instance_dir) / "resourcepacks"
    if not rp_dir.is_dir():
        return []
    active = set(get_active_packs(instance_dir))
    out: list[PackFile] = []
    for p in sorted(rp_dir.iterdir(), key=lambda x: x.name.lower()):
        if p.is_file() and p.suffix.lower() == ".zip":
            out.append(PackFile(p.stem, p, f"file/{p.name}" in active, "zip", p.stat().st_size))
        elif p.is_dir():
            size = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            out.append(PackFile(p.name, p, f"file/{p.name}" in active, "folder", size))
    return out


def set_pack_enabled(instance_dir: Path, pack: PackFile, enabled: bool) -> None:
    key = f"file/{pack.path.name}"
    active = [a for a in get_active_packs(instance_dir) if a != key]
    if enabled:
        active.append(key)          # later entries have higher priority in Minecraft
    if not active:
        active = []
    set_active_packs(instance_dir, active)
