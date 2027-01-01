"""Read mod metadata from jars and detect incompatibilities (loader mismatch, duplicate ids, missing/incompatible
dependencies, declared breaks). Pure Python; reads only the small metadata entries, never executes anything."""
from __future__ import annotations
import io
import json
import logging
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)
try:
    import tomllib
except ModuleNotFoundError:          # Python < 3.11
    tomllib = None                   # type: ignore[assignment]

MAX_META = 1024 * 1024
BUILTIN_IDS = {"minecraft", "java", "fabricloader", "fabric-loader", "forge", "neoforge", "fml", "javafml", "lowcodefml",
               "mclanguage", "quilt_loader", "quilt-loader", "quilted_fabric_api", "mixinextras"}            # the last one is part of Fabric Loader


# ---------------------------------------------------------------- versions
def vtuple(v: str) -> Optional[tuple]:
    m = re.match(r"v?(\d+(?:\.\d+)*)", str(v).strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def _cmp(a: tuple, b: tuple) -> int:
    n = max(len(a), len(b))
    a, b = a + (0,) * (n - len(a)), b + (0,) * (n - len(b))
    return (a > b) - (a < b)


def fabric_matches(pred, version: str) -> bool:
    """Fabric/Quilt version predicates: '>=1.20', '~1.20.1', '^1.2', '1.20.x', '*', space = AND, list = OR."""
    if isinstance(pred, (list, tuple)):
        return any(fabric_matches(p, version) for p in pred) if pred else True
    v = vtuple(version)
    if v is None:
        return True                                           # unknown version scheme: do not raise false alarms
    for cond in str(pred).replace(",", " ").split():
        if cond in ("*", ""):
            continue
        m = re.match(r"(>=|<=|>|<|=|\^|~)?\s*(.+)", cond)
        op, rest = m.group(1) or "=", m.group(2)
        if re.search(r"[x*]", rest.lower()) and op == "=":
            pre = [p for p in rest.lower().replace("*", "x").split(".") if p != "x"]
            if not all(i < len(v) and str(v[i]) == p for i, p in enumerate(pre)):
                return False
            continue
        t = vtuple(rest)
        if t is None:
            continue
        c = _cmp(v, t)
        ok = {">=": c >= 0, "<=": c <= 0, ">": c > 0, "<": c < 0, "=": c == 0,
              "^": c >= 0 and _cmp(v, (t[0] + 1,)) < 0,
              "~": c >= 0 and _cmp(v, (t[0], (t[1] if len(t) > 1 else 0) + 1)) < 0}[op]
        if not ok:
            return False
    return True


def maven_matches(rng: str, version: str) -> bool:
    """Forge/NeoForge maven ranges: '[1.20,1.21)', '[47,)', '(,2.0]', '[1.0]'. A bare version is a soft minimum -> accepted."""
    v = vtuple(version)
    rng = (rng or "").strip()
    if v is None or not rng or rng[0] not in "[(":
        return True
    for part in re.findall(r"[\[(][^\])]*[\])]", rng) or [rng]:
        lo_inc, hi_inc = part[0] == "[", part[-1] == "]"
        body = part[1:-1]
        if "," not in body:
            t = vtuple(body)
            if t is not None and _cmp(v, t) == 0:
                return True
            continue
        lo, hi = [x.strip() for x in body.split(",", 1)]
        ok = True
        if lo and (t := vtuple(lo)) is not None:
            c = _cmp(v, t); ok &= c > 0 or (c == 0 and lo_inc)
        if hi and (t := vtuple(hi)) is not None:
            c = _cmp(v, t); ok &= c < 0 or (c == 0 and hi_inc)
        if ok:
            return True
    return False


# ---------------------------------------------------------------- metadata
@dataclass
class Dep:
    id: str
    range: object = "*"
    mandatory: bool = True


@dataclass
class ModMeta:
    file: Path
    mod_id: str
    name: str
    version: str
    loader: str                                  # fabric | quilt | forge | neoforge | unknown
    depends: list = field(default_factory=list)
    breaks: list = field(default_factory=list)   # list[Dep] (range = versions that are broken)
    provides: list = field(default_factory=list)
    enabled: bool = True
    jars: list = field(default_factory=list)     # other mods inside this file (Fabric, Quilt)


def _read(z: zipfile.ZipFile, name: str) -> Optional[bytes]:
    try:
        info = z.getinfo(name)
    except KeyError:
        return None
    return z.read(name) if info.file_size <= MAX_META else None


def _as_deps(obj) -> list:
    out = []
    if isinstance(obj, dict):
        out = [Dep(k, v) for k, v in obj.items()]
    return out


def _parse_toml(raw: bytes) -> dict:
    if tomllib is not None:
        return tomllib.loads(raw.decode("utf-8", "replace"))
    text = raw.decode("utf-8", "replace")                      # minimal fallback: ids/versions only
    ids = re.findall(r'modId\s*=\s*"([^"]+)"', text)
    return {"mods": [{"modId": i} for i in ids[:1]]}


def read_mod_meta(jar: Path) -> Optional[ModMeta]:
    jar = Path(jar)
    enabled = not jar.name.endswith(".disabled")
    try:
        with zipfile.ZipFile(jar) as z:
            raw = _read(z, "fabric.mod.json")
            if raw is not None and b"${version}" in raw and {"META-INF/neoforge.mods.toml", "META-INF/mods.toml"} & set(z.namelist()):
                raw = None                                         # the build for another loader: its Fabric part was never filled in
            if raw is not None:
                d = json.loads(raw.decode("utf-8-sig"))
                deps = _as_deps(d.get("depends"))
                prov = [p if isinstance(p, str) else p.get("id", "") for p in d.get("provides", [])]
                return ModMeta(jar, d["id"], d.get("name", d["id"]), str(d.get("version", "")), "fabric", deps,
                               _as_deps(d.get("breaks")), [p for p in prov if p], enabled, [str(j.get("file", "")) for j in d.get("jars", []) if isinstance(j, dict)])
            raw = _read(z, "quilt.mod.json")
            if raw is not None:
                d = json.loads(raw.decode("utf-8-sig")); q = d.get("quilt_loader", {})
                deps = []
                for x in q.get("depends", []):
                    deps.append(Dep(x, "*") if isinstance(x, str) else Dep(x.get("id", ""), x.get("versions", "*"), not x.get("optional", False)))
                brk = [Dep(x.get("id", ""), x.get("versions", "*")) for x in q.get("breaks", []) if isinstance(x, dict)]
                prov = [p if isinstance(p, str) else p.get("id", "") for p in q.get("provides", [])]
                return ModMeta(jar, q["id"], d.get("metadata", {}).get("name", q["id"]), str(q.get("version", "")), "quilt", deps, brk, prov, enabled)
            for path, loader in (("META-INF/neoforge.mods.toml", "neoforge"), ("META-INF/mods.toml", "forge")):
                raw = _read(z, path)
                if raw is None:
                    continue
                t = _parse_toml(raw)
                mods = t.get("mods") or [{}]
                m0 = mods[0]
                mid = m0.get("modId")
                if not mid:
                    continue
                ver = str(m0.get("version", ""))
                if ver.startswith("${"):                       # filled in by the build; fall back to the manifest
                    mf = _read(z, "META-INF/MANIFEST.MF") or b""
                    mm = re.search(rb"Implementation-Version:\s*(\S+)", mf)
                    ver = mm.group(1).decode() if mm else ""
                deps, brk = [], []
                for dd in (t.get("dependencies") or {}).get(mid, []):
                    kind = str(dd.get("type", "required" if dd.get("mandatory", True) else "optional")).lower()
                    dep = Dep(dd.get("modId", ""), dd.get("versionRange", ""), kind == "required")
                    (brk if kind == "incompatible" else deps).append(dep)
                return ModMeta(jar, mid, m0.get("displayName", mid), ver, loader, deps, brk, [], enabled)
            raw = _read(z, "mcmod.info")
            if raw is not None:
                d = json.loads(raw.decode("utf-8-sig", "replace"))
                d = d.get("modList", d) if isinstance(d, dict) else d
                if d and isinstance(d[0], dict) and d[0].get("modid"):
                    return ModMeta(jar, d[0]["modid"], d[0].get("name", d[0]["modid"]), str(d[0].get("version", "")), "forge", [], [], [], enabled)
    except (zipfile.BadZipFile, OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        log.debug("cannot read mod metadata from %s: %s", jar.name, e)
    return None


def bundled_ids(mods: list[ModMeta]) -> set[str]:
    """The ids of the mods that are packed inside these files. The loader takes them from there, so they need not be installed."""
    found: set[str] = set()

    def look(z: zipfile.ZipFile, names: list[str], depth: int) -> None:
        for name in names:
            try:
                if z.getinfo(name).file_size > 16 * MAX_META:
                    continue
                with zipfile.ZipFile(io.BytesIO(z.read(name))) as inner:
                    d = json.loads((_read(inner, "fabric.mod.json") or b"{}").decode("utf-8-sig"))
                    found.update(i for i in [d.get("id"), *(p if isinstance(p, str) else p.get("id") for p in d.get("provides", []))] if i)
                    if depth < 2:
                        look(inner, [j.get("file", "") for j in d.get("jars", [])], depth + 1)
            except (zipfile.BadZipFile, KeyError, OSError, ValueError, AttributeError) as e:
                log.debug("cannot read %s: %s", name, e)

    for m in mods:
        if m.jars:
            try:
                with zipfile.ZipFile(m.file) as z:
                    look(z, m.jars, 0)
            except (zipfile.BadZipFile, OSError) as e:
                log.debug("cannot read %s: %s", m.file.name, e)
    return found


# ---------------------------------------------------------------- analysis
@dataclass
class Issue:
    severity: str                  # "error" | "warning"
    kind: str                      # loader | duplicate | missing | version | breaks | unreadable
    file: str
    message: str


def wants(m: ModMeta, rng, version: str) -> bool:
    """Is this version in the range that the mod has written down, in the way its loader reads it?"""
    return fabric_matches(rng, version) if m.loader in ("fabric", "quilt") else maven_matches(str(rng), version)


def loader_reads(mod_loader: str, instance_loader: str) -> bool:
    il = instance_loader.lower()
    if mod_loader == "unknown" or il == "vanilla":                # Vanilla ignores all of them
        return True
    if il == "quilt":
        return mod_loader in ("quilt", "fabric")                # Quilt runs Fabric mods
    return mod_loader == il


def analyze(mods: list[ModMeta], mc_version: str, loader: str, unreadable: list[str] | None = None) -> list[Issue]:
    issues: list[Issue] = []
    active = [m for m in mods if m.enabled]
    by_id: dict[str, list[ModMeta]] = {}
    for m in active:
        by_id.setdefault(m.mod_id, []).append(m)
    provided: dict[str, ModMeta] = {}
    for m in active:
        provided.setdefault(m.mod_id, m)
        for p in m.provides:
            provided.setdefault(p, m)
    has_fabric_api = "fabric-api" in provided or "fabric" in provided
    inside: Optional[set] = None                                  # only read if something seems to be missing
    for name in unreadable or []:
        issues.append(Issue("warning", "unreadable", name, "Could not read this file's mod information (not a standard mod jar?)."))
    for m in active:
        if not loader_reads(m.loader, loader):
            issues.append(Issue("error", "loader", m.file.name, f"{m.name} is a {m.loader.capitalize()} mod but this instance uses {loader}."))
    for mid, lst in by_id.items():
        if len(lst) > 1:
            issues.append(Issue("error", "duplicate", lst[0].file.name, f"Mod “{mid}” is installed more than once: " + ", ".join(x.file.name for x in lst)))
    for m in active:
        for d in m.depends:
            if not d.mandatory or not d.id:
                continue
            if d.id == "minecraft":
                if not (fabric_matches(d.range, mc_version) if m.loader in ("fabric", "quilt") else maven_matches(str(d.range), mc_version)):
                    issues.append(Issue("error", "version", m.file.name, f"{m.name} needs Minecraft {d.range} but this instance is {mc_version}."))
                continue
            if d.id in BUILTIN_IDS:
                continue
            target = provided.get(d.id) or (provided.get("fabric-api") if has_fabric_api and d.id.startswith("fabric-") else None)
            if target is None and inside is None:
                inside = bundled_ids(active)
            if target is None and d.id in inside:
                continue
            if target is None:
                issues.append(Issue("error", "missing", m.file.name, f"{m.name} requires “{d.id}”, which is not installed (or is disabled)."))
            elif target.mod_id == d.id and target.version:
                ok = fabric_matches(d.range, target.version) if m.loader in ("fabric", "quilt") else maven_matches(str(d.range), target.version)
                if not ok:
                    issues.append(Issue("error", "version", m.file.name, f"{m.name} needs {d.id} {d.range} but {target.version} is installed."))
        for b in m.breaks:
            t = provided.get(b.id)
            if t is not None and t is not m and (not t.version or (fabric_matches(b.range, t.version) if m.loader in ("fabric", "quilt") else maven_matches(str(b.range), t.version))):
                issues.append(Issue("error", "breaks", m.file.name, f"{m.name} is incompatible with {t.name} ({t.file.name})."))
    return issues


def scan_folder(mods_dir: Path) -> tuple[list[ModMeta], list[str]]:
    metas, unreadable = [], []
    for p in sorted(Path(mods_dir).glob("*")):
        if p.is_file() and (p.name.endswith(".jar") or p.name.endswith(".jar.disabled")):
            m = read_mod_meta(p)
            (metas if m else unreadable).append(m or p.name)
    return metas, unreadable
