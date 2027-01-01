"""Mods that were put into a profile while it was Vanilla.

Vanilla ignores mods, and every version + loader has a mod set of its own. So when such a profile gets a loader, its mods would stay behind in the
Vanilla set, and the game would start without them and look like Vanilla. This moves the mods the loader can read into its own set.

A loader does not start at all if mods clash. So of several versions of a mod only the newest stays on, and a mod that another one declares
incompatible, or that lacks something it needs, is switched off (renamed to .jar.disabled, like on the Mods page). Nothing is deleted."""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from pathlib import Path

from ..core.modsets import ModSetManager, is_jar, modset_key, norm
from ..core.packs import set_mod_enabled
from .jarmeta import BUILTIN_IDS, ModMeta, bundled_ids, loader_reads, read_mod_meta, scan_folder, vtuple, wants

log = logging.getLogger(__name__)
FABRIC_API = "fabric-api"


@dataclass
class Adopted:
    used: int = 0                                     # mods that are switched on now
    off: list = field(default_factory=list)           # (name and version, why) of those that had to be switched off
    left: int = 0                                     # files that stay in the Vanilla set: for another loader, or no mods at all
    needs_api: bool = False                           # Fabric API is missing


def _stored(folder: Path, mc: str) -> list[tuple[Path, bool]]:
    """The files of the Vanilla set of this Minecraft version, and whether each is a dependency."""
    mods, deps = ModSetManager(folder).set_dirs(modset_key(mc, "Vanilla"))
    return [(p, d is deps) for d in (mods, deps) if d.is_dir() for p in sorted(d.iterdir()) if p.is_file() and is_jar(p.name)]


def stored(folder: Path, mc: str, loader: str) -> tuple:
    """The names of the files in the Vanilla set if the loader's own set is empty. Quick: it does not open them."""
    folder = Path(folder)
    sets = ModSetManager(folder)
    if loader == "Vanilla" or any(is_jar(p.name) for p in (folder / "mods").glob("*")) and sets.active_key() == modset_key(mc, loader):
        return ()
    if any(is_jar(p.name) for d in sets.set_dirs(modset_key(mc, loader)) if d.is_dir() for p in d.iterdir()):
        return ()
    return tuple(p.name for p, _ in _stored(folder, mc))


def waiting(folder: Path, mc: str, loader: str) -> int:
    """How many mods of the Vanilla set could be used with this loader, if its own set is still empty."""
    return sum(1 for p, _ in _stored(Path(folder), mc) if (m := read_mod_meta(p)) and loader_reads(m.loader, loader)) if stored(folder, mc, loader) else 0


def adopt(folder: Path, mc: str, loader: str) -> Adopted:
    """Raises ModSetError if the files cannot be moved (a game that is running)."""
    folder = Path(folder)
    sets = ModSetManager(folder)
    sets.activate(modset_key(mc, loader))
    take = [(p, dep) for p, dep in _stored(folder, mc) if (m := read_mod_meta(p)) and loader_reads(m.loader, loader)]
    sets.bring([p for p, _ in take], {norm(p.name) for p, dep in take if dep})
    res = Adopted(left=len(_stored(folder, mc)))
    res.off, res.needs_api = settle(folder / "mods", mc, loader)
    res.used = sum(1 for p in (folder / "mods").glob("*.jar"))
    log.info("adopted the mods of the Vanilla set for %s %s: %d on, %d off, %d left", loader, mc, res.used, len(res.off), res.left)
    return res


def settle(mods: Path, mc: str, loader: str) -> tuple[list, bool]:
    """Switch off what would keep the loader from starting."""
    metas, off, api = [m for m in scan_folder(mods)[0] if loader_reads(m.loader, loader)], [], False

    def switch(m: ModMeta, why: str) -> None:
        m.file, m.enabled = set_mod_enabled(m.file, False), False
        off.append((f"{m.name} {m.version}".strip(), why))

    for _ in range(len(metas) + 1):
        on = [m for m in metas if m.enabled]
        have: dict[str, ModMeta] = {}
        for m in sorted(on, key=lambda m: (vtuple(m.version) or (), m.version), reverse=True):
            if m.mod_id in have:
                switch(m, f"{have[m.mod_id].version} of the same mod is there too" if have[m.mod_id].version != m.version else "the same file is there twice")
            have.setdefault(m.mod_id, m)
        on = [m for m in on if m.enabled]
        for m in on:
            for p in m.provides:
                have.setdefault(p, m)
        needed = {d.id for m in on for d in m.depends if d.mandatory}
        before = len(off)
        for m in on:
            for b in m.breaks:
                t = have.get(b.id)
                if t is None or t is m or not t.enabled or not m.enabled or not wants(m, b.range, t.version):
                    continue
                keep, go = (t, m) if t.mod_id in needed and m.mod_id not in needed else (m, t)           # rather lose the one that nothing else needs
                switch(go, f"it does not work together with {keep.name}")
        if len(off) > before:
            continue
        inside = None
        for m in on:
            for d in m.depends:
                if not d.mandatory or not d.id or d.id in BUILTIN_IDS:
                    continue
                if d.id == "minecraft" or d.id.startswith("fabric-") and FABRIC_API in have:
                    continue
                t = have.get(d.id)
                if t is not None and (t.mod_id != d.id or not t.version or wants(m, d.range, t.version)):
                    continue
                if d.id in (FABRIC_API, "fabric"):
                    api = True                                          # half of all mods need it: better say so than switch them all off
                    continue
                if t is None:
                    inside = bundled_ids(on) if inside is None else inside
                    if d.id in inside:
                        continue
                switch(m, f"it needs {d.id} {d.range}" if t else f"it needs {d.id}, which is not there")
                break
        if len(off) == before:
            break
    return off, api
