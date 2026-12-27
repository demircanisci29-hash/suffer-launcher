"""Two-way document sync with conflict detection.

Model: every synced thing is a small JSON document (collection/id). The server keeps a version per document. This device remembers,
per document, the version it last saw and the hash of its content at that moment:
  * local unchanged + remote changed  -> apply remote            * local changed + remote unchanged -> push
  * both changed (different content)  -> CONFLICT, nothing is overwritten until the user chooses
Local changes are never lost while offline: pending work is recomputed from local state on every sync, so the 'offline queue'
is simply 'everything that differs from the last synced state' (including deletions, which are remembered in sync state)."""
from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from .client import CloudClient, CloudError, CloudOffline
from .mapping import (COLLECTIONS, apply_instance_doc, apply_profile_doc, apply_settings_doc, doc_hash, instance_doc,
                      profile_doc, settings_doc)
from .state import SyncState


@dataclass
class SyncResult:
    pulled: int = 0
    applied: int = 0
    pushed: int = 0
    new_conflicts: int = 0
    pending: int = 0
    offline: bool = False
    needs_login: bool = False
    notices: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (self.offline or self.errors or self.needs_login)


class LocalData:
    """Adapter between sync documents and the launcher's real data (kept separate so the engine is testable without Qt)."""

    def __init__(self, settings, store, account_manager, save_settings: Callable[[], None] = lambda: None):
        self.settings, self.store, self.manager, self.save_settings = settings, store, account_manager, save_settings

    def collect(self, enabled) -> dict:
        out = {}
        if "settings" in enabled:
            out["settings/main"] = settings_doc(self.settings)
        if "instances" in enabled:
            for i in self.store.items:
                out[f"instances/{i.id}"] = instance_doc(i)
        if "profiles" in enabled:
            for a in self.manager.store.accounts:
                out[f"profiles/{a.id}"] = profile_doc(a)
        return out

    def apply(self, col: str, did: str, data: dict) -> tuple[str, str]:
        if col == "settings":
            changed = apply_settings_doc(self.settings, data)
            if changed:
                self.save_settings()
            return ("updated" if changed else "unchanged"), ""
        if col == "instances":
            return apply_instance_doc(self.store, did, data)
        if col == "profiles":
            return apply_profile_doc(self.manager, did, data)
        return "skipped", f"unknown collection {col}"

    def is_pristine(self, col: str, did: str, data) -> bool:
        """True when a never-synced local document is still the untouched default (a new device should simply adopt the cloud copy)."""
        if col == "settings":
            from ..core.config import Settings
            return data == settings_doc(Settings())
        return False

    def delete(self, col: str, did: str) -> None:
        """Only metadata is ever removed locally - instance files / saves stay on disk."""
        if col == "instances":
            self.store.remove(did, delete_files=False)
        elif col == "profiles":
            self.manager.remove(did)

    @staticmethod
    def title(col: str, did: str, data: Optional[dict]) -> str:
        if col == "settings":
            return "Launcher settings"
        if data:
            return str(data.get("name") or data.get("username") or did)
        return did


class SyncEngine:
    def __init__(self, client: CloudClient, state: SyncState, local: LocalData, now: Callable[[], float] = time.time):
        self.client, self.state, self.local, self.now = client, state, local, now

    # ------------------------------------------------------------ public
    def sync(self, enabled=COLLECTIONS) -> SyncResult:
        enabled, res, st = tuple(sorted(enabled)), SyncResult(), self.state
        sig = ",".join(enabled)
        if st.signature != sig:                       # the set of synced collections changed: re-read the whole feed (cheap, idempotent)
            st.cursor, st.signature = 0, sig
        try:
            self._pull(res, enabled)
            self._push(res, enabled)
            st.last_error = ""
        except CloudOffline as e:
            res.offline, st.last_error = True, str(e)
        except CloudError as e:
            res.errors.append(str(e)); res.needs_login = e.needs_login; st.last_error = str(e)
        finally:
            res.pending = len(self._plan_push(enabled)[0])
            if res.ok:
                st.last_sync = self.now()
            st.save()
        return res

    def pending_count(self, enabled=COLLECTIONS) -> int:
        return len(self._plan_push(tuple(sorted(enabled)))[0])

    def conflicts(self) -> list[dict]:
        return [{"key": k, **v} for k, v in sorted(self.state.conflicts.items(), key=lambda kv: kv[1].get("created", 0))]

    # ------------------------------------------------------------ pull
    def _conflict(self, res: SyncResult, key: str, kind: str, local, remote, version: int, deleted: bool):
        col, did = key.split("/", 1)
        old = self.state.conflicts.get(key)
        self.state.conflicts[key] = {"collection": col, "id": did, "kind": kind, "title": self.local.title(col, did, local or remote), "local": local,
                                     "remote": remote, "remote_version": version, "remote_deleted": deleted, "created": (old or {}).get("created", self.now())}
        if not old or old.get("remote_version") != version:
            res.new_conflicts += 1

    def _pull(self, res: SyncResult, enabled):
        st = self.state
        while True:
            r = self.client.changes(st.cursor)
            local_docs = self.local.collect(enabled)
            for d in r["docs"]:
                col, did = d["collection"], d["id"]
                if col not in enabled:
                    continue
                key, entry, local = f"{col}/{did}", st.docs.get(f"{col}/{did}"), local_docs.get(f"{col}/{did}")
                if entry and entry["v"] == d["version"]:
                    continue                                                  # already known
                res.pulled += 1
                lh = doc_hash(local) if local is not None else None
                eh = entry.get("h") if entry else None
                if d["deleted"]:
                    if local is None:
                        st.docs[key] = {"v": d["version"], "h": None, "gone": True}
                    elif entry is not None and lh == eh:
                        res.notices.append(f"“{self.local.title(col, did, local)}” was removed on another device. It stays on this computer and is uploaded again if you change it.")
                        st.docs[key] = {"v": d["version"], "h": eh, "gone": True}
                    else:
                        self._conflict(res, key, "remote_deleted", local, None, d["version"], True)
                    continue
                rh = doc_hash(d["data"])
                if local is None:
                    if entry is not None and not entry.get("gone"):             # we deleted it here, it changed there
                        self._conflict(res, key, "local_deleted", None, d["data"], d["version"], False)
                        continue
                    self._apply(res, key, col, did, d)
                elif lh == rh:
                    st.docs[key] = {"v": d["version"], "h": lh}
                elif entry is not None and lh == eh and not entry.get("gone"):
                    self._apply(res, key, col, did, d)
                elif entry is None and self.local.is_pristine(col, did, local):
                    self._apply(res, key, col, did, d)
                else:
                    self._conflict(res, key, "both_changed", local, d["data"], d["version"], False)
            st.cursor = r["cursor"]
            st.save()
            if not r.get("more"):
                break

    def _apply(self, res: SyncResult, key: str, col: str, did: str, d: dict):
        result, note = self.local.apply(col, did, d["data"])
        if note:
            res.notices.append(note)
        after = self.local.collect((col,)).get(key)
        self.state.docs[key] = {"v": d["version"], "h": doc_hash(after) if after is not None else None}
        if result in ("created", "updated"):
            res.applied += 1

    # ------------------------------------------------------------ push
    def _plan_push(self, enabled):
        st, ops, meta = self.state, [], []
        local_docs = self.local.collect(enabled)
        for key, data in local_docs.items():
            if key in st.conflicts:
                continue
            entry, h = st.docs.get(key), doc_hash(data)
            if entry is not None and entry.get("h") == h and not entry.get("gone"):
                continue
            if entry is not None and entry.get("gone") and entry.get("h") == h:
                continue                                                      # removed elsewhere, unchanged here: stay quiet
            col, did = key.split("/", 1)
            ops.append({"op": "put", "collection": col, "id": did, "base_version": entry["v"] if entry else 0, "data": data}); meta.append((key, h, False))
        for key, entry in st.docs.items():
            col, did = key.split("/", 1)
            if col in enabled and col != "settings" and key not in local_docs and not entry.get("gone") and key not in st.conflicts:
                ops.append({"op": "delete", "collection": col, "id": did, "base_version": entry["v"]}); meta.append((key, None, True))
        return ops, meta

    def _push(self, res: SyncResult, enabled):
        st = self.state
        ops, meta = self._plan_push(enabled)
        for i in range(0, len(ops), 100):
            batch, bmeta = ops[i:i + 100], meta[i:i + 100]
            for (key, h, is_del), r in zip(bmeta, self.client.push(batch)):
                col, did = key.split("/", 1)
                s = r.get("status")
                if s == "ok":
                    st.docs[key] = {"v": r["version"], "h": None, "gone": True} if is_del else {"v": r["version"], "h": h}
                    res.pushed += 1
                elif s == "conflict":
                    srv = r.get("server")
                    local = None if is_del else batch[bmeta.index((key, h, is_del))]["data"]
                    if srv is None:
                        st.docs.pop(key, None)                                # the server lost this document: it will be uploaded fresh next time
                    elif srv.get("deleted"):
                        self._conflict(res, key, "remote_deleted", local, None, srv["version"], True)
                    else:
                        self._conflict(res, key, "local_deleted" if is_del else "both_changed", local, srv["data"], srv["version"], False)
                else:
                    res.errors.append(f"{key}: {r.get('message', 'rejected by the server')}")
            st.save()

    # ------------------------------------------------------------ conflicts
    def resolve(self, key: str, choice: str) -> str:
        st = self.state
        c = st.conflicts.get(key)
        if c is None:
            raise CloudError("This conflict no longer exists.")
        col, did, rv = c["collection"], c["id"], c["remote_version"]
        if choice == "local":
            cur = self.local.collect((col,)).get(key)
            op = ({"op": "delete", "collection": col, "id": did, "base_version": rv} if cur is None else
                  {"op": "put", "collection": col, "id": did, "base_version": rv, "data": cur})
            r = self.client.push([op])[0]
            if r.get("status") == "conflict":
                srv = r.get("server") or {}
                if srv.get("version"):
                    st.conflicts[key].update(remote_version=srv["version"], remote=srv.get("data"), remote_deleted=bool(srv.get("deleted")))
                    st.save()
                raise CloudError("The cloud copy changed again. Review the conflict once more.")
            if r.get("status") != "ok":
                raise CloudError(r.get("message", "The server rejected the change."))
            st.docs[key] = {"v": r["version"], "h": None, "gone": True} if cur is None else {"v": r["version"], "h": doc_hash(cur)}
            msg = "Kept this device's version."
        elif choice == "remote":
            if c["remote_deleted"]:
                self.local.delete(col, did)
                st.docs[key] = {"v": rv, "h": None, "gone": True}
                msg = "Removed locally to match the cloud (files stay on disk)."
            else:
                result, note = self.local.apply(col, did, c["remote"])
                after = self.local.collect((col,)).get(key)
                st.docs[key] = {"v": rv, "h": doc_hash(after) if after is not None else None}
                msg = note or "Applied the cloud version."
        else:
            raise CloudError("Unknown choice.")
        st.conflicts.pop(key, None)
        st.save()
        return msg
