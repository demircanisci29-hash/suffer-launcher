"""Version JSON handling: rules, libraries, inheritance (Fabric/Forge profiles), launch arguments."""
from __future__ import annotations
import copy
import platform
import re
import sys
from dataclasses import dataclass, field
from typing import Optional


def current_os() -> str:
    return {"win32": "windows", "darwin": "osx"}.get(sys.platform, "linux")


def current_arch() -> str:
    m = platform.machine().lower()
    if m in ("x86_64", "amd64"):
        return "x86_64"
    if m in ("i386", "i686", "x86"):
        return "x86"
    if m in ("arm64", "aarch64"):
        return "arm64"
    return m


# ---------------------------------------------------------------- rules
def _rule_matches(rule: dict, features: dict, os_name: str, os_arch: str) -> bool:
    cond = rule.get("os")
    if cond:
        if "name" in cond and cond["name"] != os_name:
            return False
        if "arch" in cond and cond["arch"] != os_arch:
            return False
        if "version" in cond:
            ver = platform.release() if os_name == current_os() else ""
            if not re.search(cond["version"], ver):
                return False
    feats = rule.get("features")
    if feats:
        for k, v in feats.items():
            if bool(features.get(k, False)) != bool(v):
                return False
    return True


def rules_allow(rules, features: Optional[dict] = None, os_name: Optional[str] = None,
                os_arch: Optional[str] = None) -> bool:
    """Mojang semantics: no rules -> allowed; otherwise start denied and the last matching rule decides."""
    if not rules:
        return True
    features = features or {}
    os_name = os_name or current_os()
    os_arch = os_arch or current_arch()
    allowed = False
    for r in rules:
        if _rule_matches(r, features, os_name, os_arch):
            allowed = r.get("action") == "allow"
    return allowed


# ---------------------------------------------------------------- libraries
def maven_path(name: str) -> str:
    """group:artifact:version[:classifier][@ext] -> relative repository path."""
    ext = "jar"
    if "@" in name:
        name, ext = name.split("@", 1)
    parts = name.split(":")
    if len(parts) < 3:
        raise ValueError(f"Bad maven coordinate: {name}")
    group, art, ver = parts[0], parts[1], parts[2]
    classifier = parts[3] if len(parts) > 3 else ""
    fn = f"{art}-{ver}" + (f"-{classifier}" if classifier else "") + f".{ext}"
    return f"{group.replace('.', '/')}/{art}/{ver}/{fn}"


def lib_key(name: str) -> str:
    """group:artifact[:classifier] -- identifies a library regardless of version (for de-duplication)."""
    p = name.split("@")[0].split(":")
    return ":".join([p[0], p[1]] + p[3:4])


@dataclass
class Artifact:
    name: str
    path: str
    url: str
    sha1: Optional[str] = None
    size: Optional[int] = None


@dataclass
class Library:
    name: str
    artifact: Optional[Artifact] = None
    native: Optional[Artifact] = None
    extract_exclude: list = field(default_factory=list)


def resolve_libraries(libs: list, os_name: Optional[str] = None, os_arch: Optional[str] = None,
                      features: Optional[dict] = None, default_repo: str = "https://libraries.minecraft.net") -> list[Library]:
    os_name = os_name or current_os()
    os_arch = os_arch or current_arch()
    bits = "32" if os_arch == "x86" else "64"
    out: list[Library] = []
    for lib in libs:
        if not rules_allow(lib.get("rules"), features, os_name, os_arch):
            continue
        name = lib["name"]
        dl = lib.get("downloads")
        art = native = None
        if dl and "artifact" in dl:
            a = dl["artifact"]
            art = Artifact(name, a.get("path") or maven_path(name), a.get("url", ""), a.get("sha1"), a.get("size"))
        elif not dl:
            base = (lib.get("url") or default_repo).rstrip("/")
            path = maven_path(name)
            art = Artifact(name, path, f"{base}/{path}", lib.get("sha1"), lib.get("size"))
        natives = lib.get("natives")
        if natives and dl and "classifiers" in dl:
            key = natives.get(os_name)
            if key:
                key = key.replace("${arch}", bits)
                c = dl["classifiers"].get(key)
                if c:
                    native = Artifact(f"{name}:{key}", c["path"], c.get("url", ""), c.get("sha1"), c.get("size"))
        excl = (lib.get("extract") or {}).get("exclude", ["META-INF/"])
        out.append(Library(name, art, native, list(excl)))
    return out


# ---------------------------------------------------------------- inheritance
def merge_inherited(child: dict, parent: dict) -> dict:
    """Overlay a loader profile (child) on its vanilla parent. Child libraries win on duplicates."""
    res = copy.deepcopy(parent)
    for k, v in child.items():
        if k in ("libraries", "arguments", "inheritsFrom", "minecraftArguments"):
            continue
        res[k] = copy.deepcopy(v)
    seen, libs = set(), []
    for lib in list(child.get("libraries", [])) + list(parent.get("libraries", [])):
        key = lib_key(lib["name"])
        if key in seen:
            continue
        seen.add(key); libs.append(copy.deepcopy(lib))
    res["libraries"] = libs
    ca, pa = child.get("arguments"), parent.get("arguments")
    if ca or pa:
        res["arguments"] = {k: list((pa or {}).get(k, [])) + list((ca or {}).get(k, [])) for k in ("jvm", "game")}
    if "minecraftArguments" in child:
        res["minecraftArguments"] = child["minecraftArguments"]
        if not ca:
            res.pop("arguments", None)
    res["id"] = child["id"]
    res["_jar_id"] = child.get("jar") or child.get("inheritsFrom") or child["id"]
    res.pop("inheritsFrom", None)
    return res


class VersionMeta:
    def __init__(self, data: dict):
        self.data = data
        self.data.setdefault("_jar_id", data.get("jar") or data["id"])

    id = property(lambda s: s.data["id"])
    type = property(lambda s: s.data.get("type", "release"))
    main_class = property(lambda s: s.data["mainClass"])
    jar_id = property(lambda s: s.data["_jar_id"])
    asset_index_id = property(lambda s: s.data.get("assets") or (s.data.get("assetIndex") or {}).get("id", "legacy"))
    asset_index = property(lambda s: s.data.get("assetIndex"))
    client_download = property(lambda s: (s.data.get("downloads") or {}).get("client"))
    java_major = property(lambda s: int((s.data.get("javaVersion") or {}).get("majorVersion", 8)))
    java_component = property(lambda s: (s.data.get("javaVersion") or {}).get("component", "jre-legacy"))
    logging_client = property(lambda s: ((s.data.get("logging") or {}).get("client")))

    def libraries(self, os_name=None, os_arch=None, features=None, default_repo="https://libraries.minecraft.net"):
        return resolve_libraries(self.data.get("libraries", []), os_name, os_arch, features, default_repo)


# ---------------------------------------------------------------- arguments
_VAR = re.compile(r"\$\{(\w+)\}")


def substitute(s: str, variables: dict) -> str:
    return _VAR.sub(lambda m: str(variables.get(m.group(1), "")), s)


def expand_args(entries: list, features: dict, os_name: str, os_arch: str) -> list[str]:
    out: list[str] = []
    for a in entries or []:
        if isinstance(a, str):
            out.append(a)
        elif isinstance(a, dict) and rules_allow(a.get("rules"), features, os_name, os_arch):
            v = a.get("value", [])
            out.extend([v] if isinstance(v, str) else list(v))
    return out


def build_arguments(meta: VersionMeta, variables: dict, features: dict, os_name: str, os_arch: str):
    """Returns (jvm_args, game_args) with ${placeholders} substituted. Handles modern and legacy formats."""
    d = meta.data
    if "arguments" in d:
        jvm = expand_args(d["arguments"].get("jvm", []), features, os_name, os_arch)
        game = expand_args(d["arguments"].get("game", []), features, os_name, os_arch)
    else:                                              # legacy (<= 1.12): single string, no jvm section
        jvm = ["-Djava.library.path=${natives_directory}", "-Dminecraft.launcher.brand=${launcher_name}",
               "-Dminecraft.launcher.version=${launcher_version}", "-cp", "${classpath}"]
        game = d.get("minecraftArguments", "").split()
    if "-cp" not in jvm and "-classpath" not in jvm:
        jvm += ["-cp", "${classpath}"]
    return [substitute(x, variables) for x in jvm], [substitute(x, variables) for x in game]
