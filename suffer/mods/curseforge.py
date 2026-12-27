"""CurseForge Core API client. Needs the USER'S OWN API key (keys are personal and non-transferable - none is embedded here).
Files whose author disabled third-party distribution have no download URL; this client never works around that: they are
reported as not downloadable together with the project's website link."""
from __future__ import annotations
import logging
from typing import Optional

import requests

from ..utils.logging_setup import register_secret
from .models import Dependency, ModFile, ModProject, ProviderError, SearchResult, loader_filter

log = logging.getLogger(__name__)
GAME_ID, MODS_CLASS = 432, 6
LOADER_TYPE = {"forge": 1, "fabric": 4, "quilt": 5, "neoforge": 6}
REL = {1: "embedded", 2: "optional", 3: "required", 4: "optional", 5: "incompatible", 6: "embedded"}
CHANNEL = {1: "release", 2: "beta", 3: "alpha"}


class CurseForge:
    name = "curseforge"

    def __init__(self, api_key: str, session: Optional[requests.Session] = None, base: str = "https://api.curseforge.com/v1",
                 timeout: float = 20.0):
        self.key, self.base, self.timeout = (api_key or "").strip(), base.rstrip("/"), timeout
        self.s = session or requests.Session()
        if self.key:
            register_secret(self.key)

    def _get(self, path: str, params: dict | None = None):
        if not self.key:
            raise ProviderError("CurseForge needs your own API key (Settings → Mods). Get one at console.curseforge.com.")
        try:
            r = self.s.get(self.base + path, params=params, headers={"x-api-key": self.key, "Accept": "application/json"}, timeout=self.timeout)
        except requests.RequestException as e:
            raise ProviderError(f"Could not reach CurseForge ({type(e).__name__}). Check your connection.") from e
        if r.status_code in (401, 403):
            raise ProviderError("CurseForge rejected the API key. Check it in Settings.")
        if r.status_code == 404:
            raise ProviderError("Not found on CurseForge.")
        if r.status_code >= 400:
            raise ProviderError(f"CurseForge answered with an error ({r.status_code}).")
        try:
            return r.json()
        except ValueError:
            raise ProviderError("CurseForge returned an unreadable answer.") from None

    @staticmethod
    def _project(m: dict) -> ModProject:
        logo = m.get("logo") or {}
        authors = m.get("authors") or [{}]
        return ModProject("curseforge", str(m.get("id", "")), m.get("slug", ""), m.get("name", ""), m.get("summary", ""),
                          authors[0].get("name", ""), logo.get("thumbnailUrl") or logo.get("url") or "", int(m.get("downloadCount", 0)),
                          [c.get("name", "") for c in m.get("categories", [])], (m.get("links") or {}).get("websiteUrl", ""))

    def search(self, query: str, mc_version: str = "", loader: str = "", offset: int = 0, limit: int = 20, sort: str = "relevance") -> SearchResult:
        p = {"gameId": GAME_ID, "classId": MODS_CLASS, "searchFilter": query, "pageSize": min(50, max(1, limit)), "index": offset,
             "sortField": {"downloads": 6, "newest": 11, "updated": 3, "relevance": 2}.get(sort, 2), "sortOrder": "desc"}
        if mc_version:
            p["gameVersion"] = mc_version
        lt = LOADER_TYPE.get(loader.lower()) if loader else None
        if lt:
            p["modLoaderType"] = lt
        d = self._get("/mods/search", p)
        return SearchResult([self._project(m) for m in d.get("data", [])], int((d.get("pagination") or {}).get("totalCount", 0)), offset)

    def get_project(self, project_id: str) -> ModProject:
        return self._project(self._get(f"/mods/{project_id}").get("data", {}))

    def get_files(self, project_id: str, mc_version: str = "", loader: str = "", website_url: str = "") -> list[ModFile]:
        p = {"pageSize": 50}
        if mc_version:
            p["gameVersion"] = mc_version
        lt = LOADER_TYPE.get(loader.lower()) if loader else None
        if lt:
            p["modLoaderType"] = lt
        if not website_url:
            try:
                website_url = self.get_project(project_id).url
            except ProviderError:
                website_url = ""
        out = []
        for f in self._get(f"/mods/{project_id}/files", p).get("data", []):
            name = f.get("fileName", "")
            if not name.lower().endswith(".jar"):
                continue
            hashes = {h.get("algo"): h.get("value", "") for h in f.get("hashes", [])}
            gv = [g for g in f.get("gameVersions", [])]
            deps = [Dependency(str(d.get("modId")), "", REL.get(d.get("relationType"), "optional")) for d in f.get("dependencies", [])]
            out.append(ModFile("curseforge", str(f.get("modId", project_id)), str(f.get("id")), f.get("displayName", name), name,
                               f.get("downloadUrl") or None, hashes.get(1, ""), "", int(f.get("fileLength", 0)),
                               [g for g in gv if g[:1].isdigit()], [g.lower() for g in gv if g.lower() in LOADER_TYPE],
                               deps, CHANNEL.get(f.get("releaseType"), "release"), f.get("fileDate", ""), website_url))
        return sorted(out, key=lambda x: x.published, reverse=True)
