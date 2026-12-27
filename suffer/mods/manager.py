"""Install / update / remove mods for one instance. Everything downloaded is verified; nothing is installed from a host that
is not the provider's own CDN; a failed install leaves no partial files behind and changes none of the installed files."""
from __future__ import annotations
import contextlib
import logging
import os
import re
import threading
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlparse

from ..core.instances import LOADERS
from ..core.modsets import ModSetManager, is_jar, norm
from ..downloads.engine import DownloadError, DownloadItem, Downloader, Progress, file_hash, verify_file
from ..utils.files import patiently
from ..utils.safepath import UnsafePathError, safe_join
from .jarmeta import read_mod_meta
from .models import Dependency, ModFile, ProviderError, loader_filter, pick_best
from .registry import ModRegistry

log = logging.getLogger(__name__)
_NAME_RE = re.compile(r"^[A-Za-z0-9 ._+()\[\]'~-]{1,150}\.jar$")
MAX_DEPTH = 6
OFF = ".disabled"
_LOADERS = {x.lower(): x for x in LOADERS if x != "Vanilla"}


def fits(f: ModFile, loader: str) -> bool:
    """Can this version be used with the loader? Unknown on either side counts as yes."""
    want = loader_filter(loader) if loader else []
    return not want or not f.loaders or bool(set(want) & set(f.loaders))


def loader_names(f: ModFile) -> list[str]:
    return [_LOADERS[x] for x in f.loaders if x in _LOADERS]


def sanitize_filename(name: str) -> str:
    if not name or name != Path(name).name or "\\" in name or "/" in name or name.startswith(".") or not _NAME_RE.match(name):
        raise ProviderError(f"Refusing to install a file with an unsafe name: {name!r}")
    return name


@dataclass
class UrlPolicy:
    hosts: dict = field(default_factory=lambda: {"modrinth": ("cdn.modrinth.com",), "curseforge": ("edge.forgecdn.net", "mediafilez.forgecdn.net", "media.forgecdn.net")})
    require_https: bool = True

    def check(self, source: str, url: str) -> None:
        u = urlparse(url or "")
        host = (u.hostname or "").lower()
        allowed = self.hosts.get(source, ())
        if (self.require_https and u.scheme != "https") or u.scheme not in ("http", "https") or host not in allowed:
            raise ProviderError(f"Refusing to download from an untrusted address ({host or 'invalid url'}).")


@dataclass
class PlanItem:
    file: ModFile
    role: str                     # mod | dependency | update
    title: str = ""
    replaces: str = ""            # file name replaced by an update
    required_by: str = ""


@dataclass
class InstallPlan:
    items: list = field(default_factory=list)
    optional: list = field(default_factory=list)           # list[Dependency] the user may add
    warnings: list = field(default_factory=list)
    blocked: list = field(default_factory=list)            # (title, reason, website_url)
    links: list = field(default_factory=list)              # (installed dependency file, file that requires it)
    loader: str = ""                                       # the loader the dependencies must be for

    @property
    def can_install(self) -> bool:
        return bool(self.items) and not self.blocked


@dataclass
class UpdateInfo:
    filename: str
    title: str
    current_version: str
    new_file: ModFile
    source: str
    loader: str = ""              # the loader the mod is for


@dataclass
class _Step:
    """One file of a plan on its way into the mods folder."""
    item: PlanItem
    dest: Path                    # where the store wants it
    target: Path                  # where it is downloaded to: `dest`, or a name next to it if something is in the way
    final: Path                   # where it ends up: `dest`, or its disabled name if it replaces a disabled mod
    old: Optional[Path]           # the previous version, unless the new file takes its place


class ModManager:
    def __init__(self, providers: dict, downloader: Downloader, instance_dir: Path, mc_version: str, loader: str, set_key: str,
                 policy: Optional[UrlPolicy] = None, tracker_factory=None):
        self.tracker_factory = tracker_factory
        self.providers, self.dl = providers, downloader
        self.dir, self.mc, self.loader, self.set_key = Path(instance_dir), mc_version, loader, set_key
        self.mods_dir = self.dir / "mods"
        self.registry = ModRegistry(self.dir)
        self.policy = policy or UrlPolicy()
        self._identified: dict[str, list] = {}             # source -> [(ModFile, file name)] of the mods that were added by hand

    # ------------------------------------------------------------ the mods that are there
    def _jars(self) -> list[Path]:
        return sorted(p for p in self.mods_dir.glob("*") if p.is_file() and is_jar(p.name)) if self.mods_dir.is_dir() else []

    def _installed(self, name: str) -> Optional[Path]:
        """The file of a mod as it is now; it may have been switched on or off since `name` was read."""
        on = self.mods_dir / norm(name)
        off = on.with_name(on.name + OFF)
        return next((p for p in ((off, on) if name.endswith(OFF) else (on, off)) if p.is_file()), None)

    def _added_by_hand(self, source: str, loader: str) -> dict[str, str]:
        """{project id: file name} of the mods that were copied into the folder. The registry does not know them, but Modrinth recognises
        them by their hash. Otherwise a dependency is installed next to the copy that is already there, and with two versions of a mod
        the game does not start."""
        if source not in self._identified:
            self._identified[source] = []
            identify = getattr(self._provider(source), "identify", None)
            known = self.registry.all()
            jars = {file_hash(p, "sha1"): p.name for p in self._jars() if not p.name.endswith(OFF) and p.name not in known} if identify else {}
            try:
                self._identified[source] = [(f, jars[h]) for h, f in (identify(list(jars)) if jars else {}).items() if h in jars]
            except ProviderError as e:                     # not essential: without an answer everything works as if they were not there
                log.warning("could not identify the mods that were added by hand: %s", e)
        return {f.project_id: name for f, name in self._identified[source] if fits(f, loader) and (self.mods_dir / name).is_file()}

    # ------------------------------------------------------------ loaders
    @property
    def _vanilla(self) -> bool:
        return self.loader.lower() == "vanilla"

    def _loader_of(self, jar: Path) -> str:
        """The loader a new version of this mod must be for. That is the loader of the instance - but Vanilla has none, and a store asked
        without a loader answers with the newest file of any: a Fabric mod was "updated" to its NeoForge build. So there the mod itself
        decides ('' = its file does not say)."""
        if not self._vanilla:
            return self.loader
        meta = read_mod_meta(jar)
        return _LOADERS.get(meta.loader, "") if meta else ""

    def folder_loader(self) -> str:
        """The loader new mods should be for: the instance's own one, in a Vanilla instance the one most of the installed mods are for."""
        if not self._vanilla:
            return self.loader
        found = Counter(x for x in map(self._loader_of, self._jars()) if x)
        return found.most_common(1)[0][0] if found else ""

    @staticmethod
    def _loader_for(f: ModFile, preferred: str = "") -> str:
        """One loader this version supports."""
        names = loader_names(f)
        return preferred if preferred in names or not names else names[0]

    # ------------------------------------------------------------ planning
    def _provider(self, source: str):
        p = self.providers.get(source)
        if p is None:
            raise ProviderError(f"The {source} source is not available.")
        return p

    def _files(self, source: str, pid: str, loader: str = ""):
        return self._provider(source).get_files(pid, self.mc, loader or self.loader)

    def _resolve(self, source: str, pid: str, plan: InstallPlan, visited: set, depth: int, requirer: str, pinned: Optional[ModFile] = None):
        if (source, pid) in visited:
            return
        visited.add((source, pid))
        have = self.registry.project_ids(source).get(pid) or self._added_by_hand(source, plan.loader).get(pid)
        if have:
            plan.links.append((have, requirer))                          # already installed - but remember who needs it
            return
        if depth > MAX_DEPTH:
            plan.warnings.append("A dependency chain was too deep and was cut short.")
            return
        best = pinned or pick_best(self._files(source, pid, plan.loader))
        if best is None:
            plan.blocked.append((pid, f"No version of this required mod exists for Minecraft {self.mc} ({plan.loader or self.loader}).", ""))
            return
        title = best.name or best.filename
        if not best.downloadable:
            plan.blocked.append((title, "The author does not allow downloads outside CurseForge. Download it there and add the file manually.", best.website_url))
            return
        plan.items.append(PlanItem(best, "dependency", title, required_by=requirer))
        self._deps(best, plan, visited, depth + 1, best.filename)

    def _deps(self, f: ModFile, plan: InstallPlan, visited: set, depth: int, requirer: str):
        prov = self._provider(f.source)
        installed = self.registry.project_ids(f.source)
        for d in f.dependencies:
            if d.kind == "required":
                pinned, pid = None, d.project_id
                if d.version_id and hasattr(prov, "get_version"):
                    try:
                        c = prov.get_version(d.version_id)
                        pid = pid or (c.project_id if c else "")
                        pinned = c if c and (not self.mc or self.mc in c.game_versions) and fits(c, plan.loader) else None
                    except ProviderError:
                        pinned = None
                if pid:
                    self._resolve(f.source, pid, plan, visited, depth, requirer, pinned)
            elif d.kind == "optional":
                plan.optional.append(d)
            elif d.kind == "incompatible" and d.project_id in installed:
                plan.warnings.append(f"This mod is declared incompatible with an installed mod ({installed[d.project_id]}).")

    def plan_install(self, source: str, project_id: str, file: Optional[ModFile] = None, title: str = "",
                     allow_prerelease: bool = False) -> InstallPlan:
        plan, visited = InstallPlan(loader=self.folder_loader()), {(source, project_id)}
        f = file or pick_best(self._files(source, project_id, plan.loader), allow_prerelease)
        if f is None and self._vanilla and plan.loader:
            f = pick_best(self._files(source, project_id), allow_prerelease)
        if f is None:
            plan.blocked.append((title or project_id, f"No version exists for Minecraft {self.mc} ({self.loader}).", ""))
            return plan
        title = title or f.name or f.filename
        if not f.downloadable:
            plan.blocked.append((title, "The author does not allow downloads outside CurseForge. Download it there and add the file manually.", f.website_url))
            return plan
        if f.channel != "release":
            plan.warnings.append(f"Only a {f.channel} version is available for {self.mc}.")
        if not (f.sha1 or f.sha512):
            plan.warnings.append("This file has no checksum from the provider and cannot be verified.")
        existing = self.registry.project_ids(source).get(project_id) or self._added_by_hand(source, plan.loader).get(project_id)
        if existing and self._installed(existing):
            plan.warnings.append(f"Already installed ({existing}). Use the update check instead.")
            return plan
        if (self.mods_dir / f.filename).exists():
            plan.blocked.append((title, f"A file named {f.filename} already exists in the mods folder.", ""))
            return plan
        if self._vanilla:
            plan.loader = self._loader_for(f, plan.loader)
            hint = f"This file is for {plan.loader}: use it in a {plan.loader} instance." if plan.loader else "Use an instance with Fabric, Forge, NeoForge or Quilt."
            plan.warnings.append(f"This instance uses Vanilla, and Minecraft loads mods only with a mod loader. {hint}")
        plan.items.append(PlanItem(f, "mod", title))
        self._deps(f, plan, visited, 1, f.filename)
        return plan

    # ------------------------------------------------------------ executing
    def execute(self, plan: InstallPlan, progress: Optional[Callable[[Progress], None]] = None,
                cancel: Optional[threading.Event] = None) -> list[str]:
        if not plan.can_install:
            raise ProviderError("This plan cannot be installed (see the blocked items).")
        try:
            ModSetManager(self.dir).activate(self.set_key)                 # live folder must be THIS version's set
        except Exception as e:  # noqa: BLE001 - ModSetError
            raise ProviderError(str(e)) from e
        self.mods_dir.mkdir(parents=True, exist_ok=True)
        steps = [self._step(it) for it in plan.items]
        created = {p for s in steps for p in (s.dest, s.final) if not p.exists()} | {s.target for s in steps if s.target != s.dest}
        titles = ', '.join((s.item.title or s.dest.name) for s in steps[:3]) + ('…' if len(steps) > 3 else '')
        try:
            with (self.tracker_factory(f"Mods: {titles}", "mod") if self.tracker_factory else contextlib.nullcontext(None)) as job:
                self.dl.tracker = job
                try:
                    self.dl.download_all([DownloadItem(s.item.file.url, s.target, sha1=s.item.file.sha1 or None, size=s.item.file.size or None, name=s.dest.name)
                                          for s in steps], progress, cancel)
                finally:
                    self.dl.tracker = None
            self._put_in_place(steps)                                      # everything has arrived: only now touch what is installed
        except BaseException:
            for p in created:                                              # no half-installed sets
                p.unlink(missing_ok=True)
                p.with_name(p.name + ".part").unlink(missing_ok=True)
            raise
        done = []
        mgr = ModSetManager(self.dir)
        for s in steps:
            it, f, fn = s.item, s.item.file, s.dest.name
            old_base = norm(it.replaces) if it.role == "update" and it.replaces else ""
            old_entry = (self.registry.get(old_base) or {}) if old_base else {}
            was_dep = bool(old_base) and old_base in mgr.dependencies()
            requirers = [k for k, v in self.registry.all().items() if old_base and old_base in v.get("required_by", [])]
            self.registry.record(fn, source=f.source, project_id=f.project_id, version_id=f.version_id, version_number=f.version_number,
                                 title=it.title, sha1=f.sha1, published=f.published,
                                 explicit=(old_entry.get("explicit", True) if old_base else it.role != "dependency"),
                                 required_by=list(old_entry.get("required_by", [])) if old_base else [])
            if it.role == "dependency" or was_dep:
                mgr.set_dependency(fn, True)
            if it.role == "dependency" and it.required_by:
                self.registry.add_required_by(fn, it.required_by)
            if old_base and old_base != fn:
                self.registry.remove(old_base)
                mgr.set_dependency(old_base, False)
                for k in requirers:                                          # whoever required the old file now requires the new one
                    self.registry.add_required_by(k, fn)
            self.registry.add_history("update" if it.role == "update" else "install", it.title or fn, f.version_number, f.source,
                                      "dependency" if it.role == "dependency" else "")
            done.append(fn)
        for dep_file, requirer in plan.links:                                # already-installed dependencies keep track of new requirers
            self.registry.add_required_by(dep_file, requirer)
        return done

    def _step(self, it: PlanItem) -> _Step:
        f = it.file
        self.policy.check(f.source, f.url or "")
        try:
            name = sanitize_filename(f.filename)
            safe_join(self.mods_dir, name)
        except UnsafePathError as e:
            raise ProviderError(str(e)) from e
        dest = self.mods_dir.resolve() / name
        there = dest.exists()
        old = self._installed(it.replaces) if it.role == "update" and it.replaces else None
        # a disabled mod stays disabled, unless the new version is already there and enabled
        final = dest.with_name(name + OFF) if old is not None and old.name.endswith(OFF) and not there else dest
        if old is not None and final.exists() and os.path.samefile(old, final):
            old = None                                                     # the file name did not change: the new file replaces the old one
        direct = final == dest and (not there or bool(f.sha1) and verify_file(dest, f.sha1))
        return _Step(it, dest, dest if direct else dest.with_name(name + ".new"), final, old)

    @staticmethod
    def _put_in_place(steps: list[_Step]) -> None:
        """Previous versions are deleted last, when nothing else can fail any more: a problem must never cost a mod."""
        moves = [(s.final, lambda s=s: os.replace(s.target, s.final)) for s in steps if s.target != s.final]
        removals = [(s.old, lambda s=s: s.old.unlink(missing_ok=True)) for s in steps if s.old is not None]
        for path, action in moves + removals:
            try:
                patiently(action)
            except PermissionError as e:
                raise ProviderError(f"{path.name} is in use. Close Minecraft and try again.") from e

    # ------------------------------------------------------------ removing
    def uninstall(self, filename: str) -> list[str]:
        """Delete a mod; returns auto-installed dependencies that nothing needs any more."""
        for cand in (self.mods_dir / norm(filename), self.mods_dir / (norm(filename) + ".disabled")):
            cand.unlink(missing_ok=True)
        info = self.registry.get(filename) or {}
        self.registry.remove(filename)
        ModSetManager(self.dir).set_dependency(filename, False)
        self.registry.add_history("remove", info.get("title") or norm(filename), info.get("version_number", ""), info.get("source", ""))
        return self.registry.orphans()

    def remove_orphans(self) -> list[str]:
        gone = self.registry.orphans()
        for fn in gone:
            self.uninstall(fn)
        return gone

    # ------------------------------------------------------------ updates
    def check_updates(self, allow_prerelease: bool = False) -> list[UpdateInfo]:
        jars = self._jars()
        self.registry.prune({p.name for p in jars})
        out: list[UpdateInfo] = []
        mr = self.providers.get("modrinth")
        if mr is not None and jars:
            by_hash = {file_hash(p, "sha1"): p for p in jars}
            loader = {h: self._loader_of(p) for h, p in by_hash.items()}
            if self._vanilla:                                              # the store knows it better than the jar, if they disagree
                loader.update({h: self._loader_for(f, loader.get(h, "")) for h, f in mr.identify(list(by_hash)).items()})
            latest = {}
            for x in sorted(set(loader.values()) - {""}):
                latest.update(mr.latest_for_hashes([h for h in by_hash if loader[h] == x], self.mc, x))
            current = mr.identify(list(latest)) if latest else {}
            for h, new in latest.items():
                if not new.sha1 or new.sha1 == h or not new.downloadable or (new.channel != "release" and not allow_prerelease):
                    continue
                cur = current.get(h)
                if cur and cur.published and new.published and new.published <= cur.published:
                    continue
                p = by_hash[h]
                out.append(UpdateInfo(p.name, (self.registry.get(p.name) or {}).get("title") or (cur.name if cur else norm(p.name)),
                                      cur.version_number if cur else "?", new, "modrinth", loader[h]))
        cf = self.providers.get("curseforge")
        if cf is not None:
            for fn, e in self.registry.all().items():
                if e.get("source") != "curseforge" or any(u.filename == fn for u in out):
                    continue
                jar = self._installed(fn)
                its = self._loader_of(jar) if jar else ""
                if not its:
                    continue
                best = pick_best(self._files("curseforge", e["project_id"], its), allow_prerelease)
                if best and best.version_id != e.get("version_id") and best.downloadable and best.published > e.get("published", ""):
                    out.append(UpdateInfo(fn, e.get("title", fn), e.get("version_number", "?"), best, "curseforge", its))
        return out

    def plan_update(self, info: UpdateInfo) -> InstallPlan:
        loader = info.loader or (self._loader_for(info.new_file) if self._vanilla else self.loader)
        plan, visited = InstallPlan(loader=loader), {(info.source, info.new_file.project_id)}
        if not info.new_file.downloadable:
            plan.blocked.append((info.title, "The author does not allow downloads outside CurseForge.", info.new_file.website_url))
            return plan
        if not (info.new_file.sha1 or info.new_file.sha512):
            plan.warnings.append("This file has no checksum from the provider and cannot be verified.")
        plan.items.append(PlanItem(info.new_file, "update", info.title, replaces=info.filename))
        self._deps(info.new_file, plan, visited, 1, info.new_file.filename)
        return plan
