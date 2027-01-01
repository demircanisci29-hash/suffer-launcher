"""Per-version mod sets.

instances/<id>/
    mods/                      live folder read by the game = contents of the ACTIVE set (mods + dependencies, flat)
    mod-sets/<mc>-<loader>/mods/          stored mods of an inactive set
    mod-sets/<mc>-<loader>/dependencies/  stored dependency/library jars of an inactive set
    .suffer_modsets.json       {"active": "<key>", "dependencies": ["lib.jar", ...]}  (names of live files that are dependencies)

Switching sets MOVES files (same volume -> instant rename). A file therefore lives in exactly one place, so
enabling/disabling/deleting/adding mods in the live folder is always reflected when the set is stored again.
Nothing is ever overwritten: identical duplicates are dropped, different files with a clashing name are kept as
`<name>.dupN.jar.disabled`. The operation is idempotent and safe to re-run after an interruption."""
from __future__ import annotations
import json
import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..downloads.engine import file_hash

log = logging.getLogger(__name__)
MANIFEST = ".suffer_modsets.json"


class ModSetError(Exception):
    pass


def modset_key(mc_version: str, loader: str) -> str:
    raw = f"{mc_version}-{loader}".lower()
    return re.sub(r"[^a-z0-9._-]+", "_", raw).strip("._") or "default"


def is_jar(name: str) -> bool:
    return name.endswith(".jar") or name.endswith(".jar.disabled")


def norm(name: str) -> str:
    """Name without the '.disabled' suffix, so enable/disable toggles do not change a file's identity."""
    return name[:-9] if name.endswith(".disabled") else name


@dataclass
class SetInfo:
    key: str
    mods: int
    deps: int
    active: bool


@dataclass
class ActivationResult:
    key: str
    stashed: int = 0
    restored: int = 0
    conflicts: list = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.stashed or self.restored)


class ModSetManager:
    def __init__(self, instance_dir: Path | str):
        self.base = Path(instance_dir)
        self.live = self.base / "mods"
        self.root = self.base / "mod-sets"
        self.manifest = self.base / MANIFEST

    # ------------------------------------------------------------ state
    def _load(self) -> dict:
        try:
            data = json.loads(self.manifest.read_text(encoding="utf-8"))
            active = data.get("active")
            deps = data.get("dependencies", [])
            if (active is None or isinstance(active, str)) and isinstance(deps, list):
                return {"active": active, "dependencies": [str(d) for d in deps]}
        except (OSError, ValueError, AttributeError):
            pass
        return {"active": None, "dependencies": []}      # missing/corrupt -> treat live files as belonging to the target set

    def _save(self, state: dict) -> None:
        self.base.mkdir(parents=True, exist_ok=True)
        tmp = self.manifest.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
        os.replace(tmp, self.manifest)

    def set_dirs(self, key: str) -> tuple[Path, Path]:
        d = self.root / key
        return d / "mods", d / "dependencies"

    def active_key(self) -> str | None:
        return self._load()["active"]

    def dependencies(self) -> set[str]:
        return {norm(n) for n in self._load()["dependencies"]}

    def set_dependency(self, filename: str, is_dep: bool) -> None:
        st = self._load()
        deps = {norm(n) for n in st["dependencies"]}
        (deps.add if is_dep else deps.discard)(norm(filename))
        st["dependencies"] = sorted(deps)
        self._save(st)

    # ------------------------------------------------------------ moving
    @staticmethod
    def _move_unique(src: Path, dst_dir: Path, conflicts: list) -> Path | None:
        """Move src into dst_dir without ever overwriting. Returns the final path (None if src was an exact duplicate)."""
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / src.name
        if not dst.exists():
            os.replace(src, dst)
            return dst
        if dst.stat().st_size == src.stat().st_size and file_hash(dst) == file_hash(src):
            src.unlink()                                     # identical content: safe to drop the duplicate
            return None
        base = norm(src.name)[:-4]
        n = 1
        while (dst_dir / f"{base}.dup{n}.jar.disabled").exists():
            n += 1
        final = dst_dir / f"{base}.dup{n}.jar.disabled"
        os.replace(src, final)
        conflicts.append(f"{src.name} → {final.name}")
        return final

    def stash(self, conflicts: list | None = None) -> int:
        """Move live jars into the stored folders of the active set."""
        conflicts = conflicts if conflicts is not None else []
        st = self._load()
        active = st["active"]
        if active is None or not self.live.is_dir():
            return 0
        deps = {norm(n) for n in st["dependencies"]}
        mods_dir, deps_dir = self.set_dirs(active)
        n = 0
        for p in sorted(self.live.iterdir()):
            if p.is_file() and is_jar(p.name):
                self._move_unique(p, deps_dir if norm(p.name) in deps else mods_dir, conflicts)
                n += 1
        return n

    def activate(self, key: str) -> ActivationResult:
        """Make `key` the live set. Idempotent; safe to call before every launch."""
        res = ActivationResult(key)
        try:
            self.live.mkdir(parents=True, exist_ok=True)
            st = self._load()
            if st["active"] is None:                         # first use / legacy 0.3.0 data: live jars belong to this set
                st = {"active": key, "dependencies": []}
                self._save(st)
            elif st["active"] != key:
                res.stashed = self.stash(res.conflicts)
                st = {"active": key, "dependencies": []}
                self._save(st)                               # from here on live == set `key` (even if we get interrupted)
            deps = {norm(n) for n in st["dependencies"]}
            mods_dir, deps_dir = self.set_dirs(key)
            for src_dir, is_dep in ((mods_dir, False), (deps_dir, True)):
                if not src_dir.is_dir():
                    continue
                for p in sorted(src_dir.iterdir()):
                    if p.is_file() and is_jar(p.name):
                        dst = self._move_unique(p, self.live, res.conflicts)
                        res.restored += 1
                        if is_dep:
                            deps.add(norm((dst or p).name))
            st["dependencies"] = sorted(deps)
            self._save(st)
        except OSError as e:
            raise ModSetError(f"Could not switch mod set ({e}). Close Minecraft and try again; no files were deleted.") from e
        if res.changed or res.conflicts:
            log.info("mod set %s activated: stashed %d, restored %d, conflicts %d", key, res.stashed, res.restored, len(res.conflicts))
        return res

    def bring(self, files: list[Path], deps: set[str]) -> int:
        """Move stored files of another set into the live folder (the active set). `deps` are the names of those that are dependencies."""
        conflicts: list = []
        try:
            self.live.mkdir(parents=True, exist_ok=True)
            st = self._load()
            known = {norm(n) for n in st["dependencies"]}
            for p in files:
                dst = self._move_unique(p, self.live, conflicts)
                if norm(p.name) in deps:
                    known.add(norm((dst or p).name))
            st["dependencies"] = sorted(known)
            self._save(st)
        except OSError as e:
            raise ModSetError(f"Could not move the mods ({e}). Close Minecraft and try again; no files were deleted.") from e
        return len(files)

    # ------------------------------------------------------------ info
    def list_sets(self) -> list[SetInfo]:
        st = self._load()
        active = st["active"]
        out: dict[str, SetInfo] = {}

        def count(d: Path) -> int:
            return sum(1 for p in d.iterdir() if p.is_file() and is_jar(p.name)) if d.is_dir() else 0

        if self.root.is_dir():
            for d in sorted(self.root.iterdir()):
                if d.is_dir():
                    m, dp = self.set_dirs(d.name)
                    out[d.name] = SetInfo(d.name, count(m), count(dp), d.name == active)
        if active:
            deps = {norm(n) for n in st["dependencies"]}
            live = [p for p in self.live.iterdir() if p.is_file() and is_jar(p.name)] if self.live.is_dir() else []
            nd = sum(1 for p in live if norm(p.name) in deps)
            prev = out.get(active, SetInfo(active, 0, 0, True))
            out[active] = SetInfo(active, prev.mods + len(live) - nd, prev.deps + nd, True)
        return sorted(out.values(), key=lambda s: (not s.active, s.key))
