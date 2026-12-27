"""Per-instance record of mods installed from stores (mods-registry.json) and an install history (mods-history.json)."""
from __future__ import annotations
import datetime as dt
import json
import os
import threading
from pathlib import Path

from ..core.modsets import norm

HISTORY_LIMIT = 500


class ModRegistry:
    def __init__(self, instance_dir: Path):
        self.reg_file = Path(instance_dir) / "mods-registry.json"
        self.hist_file = Path(instance_dir) / "mods-history.json"
        self._lock = threading.RLock()

    # ---- file helpers
    @staticmethod
    def _read(p: Path, default):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            return d if isinstance(d, type(default)) else default
        except (OSError, ValueError):
            return default

    @staticmethod
    def _write(p: Path, data):
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, p)

    # ---- registry
    def all(self) -> dict:
        with self._lock:
            return dict(self._read(self.reg_file, {}))

    def get(self, filename: str) -> dict | None:
        return self.all().get(norm(filename))

    def record(self, filename: str, **info) -> None:
        with self._lock:
            d = self._read(self.reg_file, {})
            d[norm(filename)] = {**info, "installed_at": dt.datetime.now().isoformat(timespec="seconds")}
            self._write(self.reg_file, d)

    def remove(self, filename: str) -> None:
        with self._lock:
            d = self._read(self.reg_file, {})
            d.pop(norm(filename), None)
            for v in d.values():                                     # forget it as a requirer too
                v["required_by"] = [x for x in v.get("required_by", []) if x != norm(filename)]
            self._write(self.reg_file, d)

    def add_required_by(self, filename: str, requirer: str) -> None:
        with self._lock:
            d = self._read(self.reg_file, {})
            e = d.get(norm(filename))
            if e is not None and norm(requirer) not in e.setdefault("required_by", []):
                e["required_by"].append(norm(requirer))
                self._write(self.reg_file, d)

    def prune(self, existing_names: set[str]) -> None:
        """Drop entries whose file the user deleted by hand."""
        with self._lock:
            have = {norm(n) for n in existing_names}
            d = self._read(self.reg_file, {})
            gone = [k for k in d if k not in have]
            if gone:
                for k in gone:
                    d.pop(k)
                self._write(self.reg_file, d)

    def orphans(self) -> list[str]:
        """Auto-installed dependencies that no remaining mod requires."""
        d = self.all()
        return sorted(k for k, v in d.items() if not v.get("explicit", True) and not [r for r in v.get("required_by", []) if r in d])

    def project_ids(self, source: str) -> dict[str, str]:
        return {v["project_id"]: k for k, v in self.all().items() if v.get("source") == source and v.get("project_id")}

    # ---- history
    def add_history(self, event: str, name: str, version: str = "", source: str = "", detail: str = "") -> None:
        with self._lock:
            h = self._read(self.hist_file, [])
            h.append({"time": dt.datetime.now().isoformat(timespec="seconds"), "event": event, "name": name, "version": version,
                      "source": source, "detail": detail})
            self._write(self.hist_file, h[-HISTORY_LIMIT:])

    def history(self, limit: int = 100) -> list[dict]:
        return list(reversed(self._read(self.hist_file, [])[-limit:]))
