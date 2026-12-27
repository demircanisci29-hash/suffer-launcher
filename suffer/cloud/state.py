from __future__ import annotations
import json
import os
import time
import uuid
from pathlib import Path


class SyncState:
    """Local bookkeeping for sync (cloud-state.json): device id, server cursor, what was last synced, open conflicts. No secrets."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.device_id, self.cursor, self.signature = uuid.uuid4().hex, 0, ""
        self.docs: dict[str, dict] = {}
        self.conflicts: dict[str, dict] = {}
        self.last_sync, self.last_error = 0.0, ""
        self.load()

    def load(self):
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(d, dict):
            return
        self.device_id = d.get("device_id") if isinstance(d.get("device_id"), str) and d["device_id"] else self.device_id
        self.cursor = int(d.get("cursor", 0)) if str(d.get("cursor", 0)).isdigit() else 0
        self.signature = str(d.get("signature", ""))
        self.docs = d.get("docs") if isinstance(d.get("docs"), dict) else {}
        self.conflicts = d.get("conflicts") if isinstance(d.get("conflicts"), dict) else {}
        self.last_sync, self.last_error = float(d.get("last_sync", 0) or 0), str(d.get("last_error", ""))

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"device_id": self.device_id, "cursor": self.cursor, "signature": self.signature, "docs": self.docs,
                                   "conflicts": self.conflicts, "last_sync": self.last_sync, "last_error": self.last_error}, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    def reset_account(self):
        """Signed out / different account: forget what was synced (the device id stays)."""
        self.cursor, self.signature, self.docs, self.conflicts, self.last_sync, self.last_error = 0, "", {}, {}, 0.0, ""
        self.save()
