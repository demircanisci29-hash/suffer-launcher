"""What goes to the cloud and what never does.

SYNCED   settings (a whitelist of preferences), instance metadata (name, version, loader, memory, JVM args),
         profiles (account name/uuid/type only).
NEVER    Microsoft/Xbox/Minecraft tokens, refresh tokens, passwords, API keys, the cloud token itself, game/Java paths,
         the Azure client id, mods/worlds/files (worlds go through explicit backups only)."""
from __future__ import annotations
import hashlib
import json
import re

from ..core.config import BACKGROUND_MODES
from ..core.instances import Instance, InstanceStore, LOADERS

SETTINGS_KEYS = ("background", "animations", "ram_mb", "ram_min_mb", "jvm_args", "download_limit_kbps", "download_workers",
                 "download_max_jobs", "log_level")
_INST_ID = re.compile(r"^[A-Za-z0-9]{4,32}$")                     # also the folder name -> must never contain path characters
_VERSION = re.compile(r"^[A-Za-z0-9._ +-]{1,40}$")
COLLECTIONS = ("settings", "instances", "profiles")


def canon(data) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def doc_hash(data) -> str:
    return hashlib.sha256(canon(data).encode("utf-8")).hexdigest()


def _int(v, lo, hi, default):
    try:
        v = int(v)
    except (TypeError, ValueError):
        return default
    return v if lo <= v <= hi else default


# ---------------------------------------------------------------- settings
def settings_doc(st) -> dict:
    return {k: getattr(st, k) for k in SETTINGS_KEYS}


def apply_settings_doc(st, d: dict) -> bool:
    before = settings_doc(st)
    if d.get("background") in BACKGROUND_MODES:
        st.background = d["background"]
    if isinstance(d.get("animations"), bool):
        st.animations = d["animations"]
    st.ram_mb = _int(d.get("ram_mb"), 512, 262144, st.ram_mb)
    st.ram_min_mb = _int(d.get("ram_min_mb"), 0, 262144, st.ram_min_mb)
    st.download_limit_kbps = _int(d.get("download_limit_kbps"), 0, 10_000_000, st.download_limit_kbps)
    st.download_workers = _int(d.get("download_workers"), 1, 32, st.download_workers)
    st.download_max_jobs = _int(d.get("download_max_jobs"), 1, 8, st.download_max_jobs)
    if isinstance(d.get("jvm_args"), str) and len(d["jvm_args"]) <= 1000:
        st.jvm_args = d["jvm_args"]
    if d.get("log_level") in ("ERROR", "WARNING", "INFO", "DEBUG"):
        st.log_level = d["log_level"]
    return settings_doc(st) != before


# ---------------------------------------------------------------- instances
def instance_doc(i: Instance) -> dict:
    return {"name": i.name, "mc_version": i.mc_version, "loader": i.loader, "loader_version": i.loader_version, "ram_mb": i.ram_mb,
            "ram_min_mb": i.ram_min_mb, "jvm_args": i.jvm_args, "created": i.created, "last_played": i.last_played}


def valid_instance_doc(iid: str, d: dict) -> str | None:
    """Returns a problem description, or None when the remote document is safe to apply."""
    if not _INST_ID.match(iid or ""):
        return "unsafe instance id"
    if not isinstance(d.get("name"), str) or not (1 <= len(d["name"].strip()) <= 64):
        return "invalid name"
    if not isinstance(d.get("mc_version"), str) or not _VERSION.match(d["mc_version"]):
        return "invalid version"
    if d.get("loader") not in LOADERS:
        return "unknown loader"
    return None


def apply_instance_doc(store: InstanceStore, iid: str, d: dict) -> tuple[str, str]:
    """-> (result, note) where result is created | updated | unchanged | skipped."""
    problem = valid_instance_doc(iid, d)
    if problem:
        return "skipped", f"ignored a cloud instance ({problem})"
    inst = store.get(iid)
    ints = {"ram_mb": _int(d.get("ram_mb"), 0, 262144, 0), "ram_min_mb": _int(d.get("ram_min_mb"), 0, 262144, 0)}
    jvm = d.get("jvm_args", "") if isinstance(d.get("jvm_args"), str) and len(d.get("jvm_args", "")) <= 1000 else ""
    if inst is None:
        new = Instance(name=d["name"].strip(), mc_version=d["mc_version"], loader=d["loader"], loader_version=str(d.get("loader_version", ""))[:64],
                       jvm_args=jvm, id=iid, created=str(d.get("created", ""))[:40], last_played=str(d.get("last_played", ""))[:40], **ints)
        store.add(new)
        return "created", f"“{new.name}” was added from the cloud (its files are not synced – restore a cloud backup to get worlds and config)"
    note = ""
    if (inst.mc_version, inst.loader, inst.loader_version) != (d["mc_version"], d["loader"], str(d.get("loader_version", ""))[:64]):
        from ..core.modsets import ModSetError
        try:
            store.change_version(iid, d["mc_version"], d["loader"], str(d.get("loader_version", ""))[:64])
        except ModSetError as e:
            return "skipped", f"could not switch “{inst.name}” to {d['mc_version']} ({e})"
    changed = (inst.name, inst.ram_mb, inst.ram_min_mb, inst.jvm_args) != (d["name"].strip(), ints["ram_mb"], ints["ram_min_mb"], jvm)
    inst.name, inst.ram_mb, inst.ram_min_mb, inst.jvm_args = d["name"].strip(), ints["ram_mb"], ints["ram_min_mb"], jvm
    if isinstance(d.get("last_played"), str) and d["last_played"] > inst.last_played:
        inst.last_played, changed = d["last_played"][:40], True
    store.save()
    return ("updated" if changed else "unchanged"), note


# ---------------------------------------------------------------- profiles
def profile_doc(acc) -> dict:
    return {"type": acc.type, "username": acc.username, "uuid": acc.uuid}


def apply_profile_doc(manager, pid: str, d: dict) -> tuple[str, str]:
    from ..accounts.store import Account
    if d.get("type") == "offline":
        try:
            if manager.store.get(f"offline:{str(d.get('username', '')).lower()}"):
                return "unchanged", ""
            manager.add_offline(str(d.get("username", "")))
            return "created", f"offline profile “{d['username']}” added"
        except Exception:  # noqa: BLE001 - invalid name from a hostile/old document
            return "skipped", "ignored an invalid offline profile"
    if d.get("type") == "microsoft" and isinstance(d.get("username"), str) and isinstance(d.get("uuid"), str) and re.match(r"^[0-9a-f-]{32,36}$", d["uuid"]):
        if manager.store.get(pid):
            return "unchanged", ""
        manager.store.upsert(Account(pid, "microsoft", d["username"][:16], d["uuid"], needs_login=True))      # no tokens: sign in on this device
        return "created", f"Microsoft account “{d['username']}” listed – sign in again on this device (tokens are never synced)"
    return "skipped", "ignored an unknown profile type"
