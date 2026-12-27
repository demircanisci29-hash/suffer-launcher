"""Modrinth API v2 client (no key needed). Sends a unique User-Agent as required and stays under the 300 requests/min limit."""
from __future__ import annotations
import json
import logging
import threading
import time
from collections import deque
from typing import Optional

import requests

from .. import __version__
from .models import Dependency, ModFile, ModProject, ProviderError, SearchResult, loader_filter

log = logging.getLogger(__name__)
USER_AGENT = f"SufferLauncher/{__version__} (Minecraft launcher; github.com/suffer-launcher)"


class Modrinth:
    name = "modrinth"

    def __init__(self, session: Optional[requests.Session] = None, base: str = "https://api.modrinth.com/v2",
                 timeout: float = 20.0, user_agent: str = USER_AGENT, per_minute: int = 250):
        self.base, self.timeout, self.per_minute = base.rstrip("/"), timeout, per_minute
        self.s = session or requests.Session()
        self.s.headers["User-Agent"] = user_agent
        self._hits: deque[float] = deque()
        self._lock = threading.Lock()

    # ------------------------------------------------------------ http
    def _throttle(self):
        with self._lock:
            now = time.monotonic()
            while self._hits and now - self._hits[0] > 60:
                self._hits.popleft()
            wait = (self._hits[0] + 60 - now) if len(self._hits) >= self.per_minute else 0
        if wait > 0:
            time.sleep(min(wait, 30))
        with self._lock:
            self._hits.append(time.monotonic())

    def _call(self, method: str, path: str, **kw):
        for attempt in range(2):
            self._throttle()
            try:
                r = self.s.request(method, self.base + path, timeout=self.timeout, **kw)
            except requests.RequestException as e:
                raise ProviderError(f"Could not reach Modrinth ({type(e).__name__}). Check your connection.") from e
            if r.status_code == 429 and attempt == 0:
                time.sleep(min(float(r.headers.get("Retry-After", "2") or 2), 30))
                continue
            break
        if r.status_code == 404:
            raise ProviderError("Not found on Modrinth.")
        if r.status_code >= 400:
            raise ProviderError(f"Modrinth answered with an error ({r.status_code}).")
        try:
            return r.json()
        except ValueError:
            raise ProviderError("Modrinth returned an unreadable answer.") from None

    # ------------------------------------------------------------ mapping
    @staticmethod
    def _project_from_hit(h: dict) -> ModProject:
        slug = h.get("slug", "")
        return ModProject("modrinth", h.get("project_id") or h.get("id", ""), slug, h.get("title", ""), h.get("description", ""),
                          h.get("author", ""), h.get("icon_url") or "", int(h.get("downloads", 0)),
                          list(h.get("display_categories") or h.get("categories") or []), f"https://modrinth.com/mod/{slug}")

    @staticmethod
    def _file_from_version(v: dict) -> Optional[ModFile]:
        files = [f for f in v.get("files", []) if str(f.get("filename", "")).lower().endswith(".jar")]
        if not files:
            return None
        f = next((x for x in files if x.get("primary")), files[0])
        deps = [Dependency(d.get("project_id") or "", d.get("version_id") or "", d.get("dependency_type", "required"))
                for d in v.get("dependencies", []) if d.get("project_id") or d.get("version_id")]
        h = f.get("hashes", {})
        return ModFile("modrinth", v.get("project_id", ""), v.get("id", ""), v.get("version_number", ""), f["filename"], f.get("url"),
                       h.get("sha1", ""), h.get("sha512", ""), int(f.get("size", 0)), list(v.get("game_versions", [])),
                       list(v.get("loaders", [])), deps, v.get("version_type", "release"), v.get("date_published", ""),
                       name=v.get("name", ""))

    # ------------------------------------------------------------ api
    def search(self, query: str, mc_version: str = "", loader: str = "", offset: int = 0, limit: int = 20,
               sort: str = "relevance") -> SearchResult:
        facets = [["project_type:mod"]]
        if mc_version:
            facets.append([f"versions:{mc_version}"])
        ld = loader_filter(loader) if loader else []
        if ld:
            facets.append([f"categories:{x}" for x in ld])              # inner list = OR
        d = self._call("GET", "/search", params={"query": query, "facets": json.dumps(facets), "index": sort,
                                                 "offset": offset, "limit": min(100, max(1, limit))})
        return SearchResult([self._project_from_hit(h) for h in d.get("hits", [])], int(d.get("total_hits", 0)), offset)

    def get_project(self, project_id: str) -> ModProject:
        d = self._call("GET", f"/project/{project_id}")
        slug = d.get("slug", "")
        return ModProject("modrinth", d.get("id", project_id), slug, d.get("title", ""), d.get("description", ""), "",
                          d.get("icon_url") or "", int(d.get("downloads", 0)), list(d.get("categories", [])),
                          f"https://modrinth.com/mod/{slug}", d.get("body", ""))

    def get_files(self, project_id: str, mc_version: str = "", loader: str = "") -> list[ModFile]:
        params = {}
        if mc_version:
            params["game_versions"] = json.dumps([mc_version])
        ld = loader_filter(loader) if loader else []
        if ld:
            params["loaders"] = json.dumps(ld)
        vs = self._call("GET", f"/project/{project_id}/version", params=params)
        out = [f for f in (self._file_from_version(v) for v in vs) if f]
        return sorted(out, key=lambda f: f.published, reverse=True)

    def get_version(self, version_id: str) -> Optional[ModFile]:
        return self._file_from_version(self._call("GET", f"/version/{version_id}"))

    def latest_for_hashes(self, sha1s: list[str], mc_version: str, loader: str) -> dict[str, ModFile]:
        """For jars we already have: the newest compatible version (Modrinth matches by file hash, so manually added mods work too)."""
        if not sha1s:
            return {}
        body = {"hashes": sha1s, "algorithm": "sha1", "game_versions": [mc_version] if mc_version else [], "loaders": loader_filter(loader) if loader else []}
        d = self._call("POST", "/version_files/update", json=body)
        return {h: f for h, v in d.items() if (f := self._file_from_version(v))}

    def identify(self, sha1s: list[str]) -> dict[str, ModFile]:
        if not sha1s:
            return {}
        d = self._call("POST", "/version_files", json={"hashes": sha1s, "algorithm": "sha1"})
        return {h: f for h, v in d.items() if (f := self._file_from_version(v))}
