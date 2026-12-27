"""Local HTTP fixture server (Range support + failure injection) used instead of the real internet."""
from __future__ import annotations
import hashlib, io, json, re, threading, time, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def sha1(b: bytes) -> str: return hashlib.sha1(b).hexdigest()


def make_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, d in files.items():
            z.writestr(n, d)
    return buf.getvalue()


class FixtureServer:
    def __init__(self):
        self.routes: dict[str, bytes] = {}
        self.fail_first: dict[str, int] = {}     # path -> number of 500s before success
        self.slow: dict[str, float] = {}         # path -> seconds delay per 8KB chunk
        self.hits: dict[str, int] = {}
        self.range_hits: dict[str, list[str]] = {}
        self.ignore_range: set[str] = set()      # paths whose server never supports Range (always sends 200 + the whole file)
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def do_GET(self):
                path = self.path.split("?")[0]
                outer.hits[path] = outer.hits.get(path, 0) + 1
                if outer.fail_first.get(path, 0) > 0:
                    outer.fail_first[path] -= 1
                    self.send_response(500); self.end_headers(); return
                data = outer.routes.get(path)
                if data is None:
                    self.send_response(404); self.end_headers(); return
                rng = None if path in outer.ignore_range else self.headers.get("Range")
                start = 0
                if rng:
                    outer.range_hits.setdefault(path, []).append(rng)
                    m = re.match(r"bytes=(\d+)-", rng)
                    start = int(m.group(1)) if m else 0
                    if start >= len(data):
                        self.send_response(416); self.end_headers(); return
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{len(data)-1}/{len(data)}")
                else:
                    self.send_response(200)
                body = data[start:]
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                delay = outer.slow.get(path, 0)
                try:
                    for i in range(0, len(body), 8192):
                        self.wfile.write(body[i:i + 8192])
                        if delay: time.sleep(delay)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def add(self, path: str, data: bytes | dict | list): 
        self.routes[path] = data if isinstance(data, bytes) else json.dumps(data).encode()
        return self.base + path

    def __enter__(self): self.thread.start(); return self
    def __exit__(self, *a): self.httpd.shutdown(); self.httpd.server_close()


# ---------------------------------------------------------------- fake Mojang world
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from javaclass import main_class, crash_class
from suffer.minecraft.endpoints import Endpoints
from suffer.java.runtime import platform_key

VID = "1.99"
FAKE_JAVA_SCRIPT = "#!/bin/sh\nexec /usr/lib/jvm/java-21-openjdk-amd64/bin/java \"$@\"\n"


def endpoints_for(srv: FixtureServer) -> Endpoints:
    b = srv.base
    return Endpoints(version_manifest=b + "/mc/manifest.json", resources=b + "/objects", libraries=b + "/libs",
                     java_runtime_index=b + "/runtime/all.json", fabric_meta=b + "/fabric/v2", quilt_meta=b + "/quilt/v3",
                     forge_promotions=b + "/forge/promotions.json", forge_maven=b + "/forge", neoforge_maven=b + "/neo")


def build_world(srv: FixtureServer, main="Main", java_major=21, component="java-runtime-delta") -> dict:
    """Serves a complete tiny 'Minecraft' (client jar with a real runnable class, libs, natives, assets, runtime)."""
    client = make_zip({"Main.class": main_class(), "Crash.class": crash_class()})
    lib = make_zip({"marker.txt": b"lib"})
    native = make_zip({"libfoo.so": b"\x7fELF", "foo.dll": b"MZ", "libfoo.dylib": b"mach", "META-INF/skip.txt": b"no"})
    assets = {"icons/a.png": b"PNGDATA-A" * 20, "sounds/b.ogg": b"OGGDATA-B" * 30}
    objs = {k: {"hash": sha1(v), "size": len(v)} for k, v in assets.items()}
    for k, v in assets.items():
        srv.add(f"/objects/{sha1(v)[:2]}/{sha1(v)}", v)
    index = {"objects": objs}
    index_b = json.dumps(index).encode()
    srv.add("/mc/assets/idx.json", index_b)
    srv.add("/mc/client.jar", client)
    srv.add("/libs/org/example/foo/1.0/foo-1.0.jar", lib)
    srv.add("/libs/org/example/nat/1.0/nat-1.0-natives.jar", native)
    logcfg = b"<Configuration/>"
    srv.add("/mc/log4j.xml", logcfg)
    classifiers = {k: {"path": "org/example/nat/1.0/nat-1.0-natives.jar", "url": srv.base + "/libs/org/example/nat/1.0/nat-1.0-natives.jar",
                       "sha1": sha1(native), "size": len(native)} for k in ("natives-linux", "natives-windows", "natives-osx")}
    vjson = {
        "id": VID, "type": "release", "mainClass": main, "assets": "idx", "minimumLauncherVersion": 21,
        "javaVersion": {"component": component, "majorVersion": java_major},
        "assetIndex": {"id": "idx", "url": srv.base + "/mc/assets/idx.json", "sha1": sha1(index_b), "size": len(index_b)},
        "downloads": {"client": {"url": srv.base + "/mc/client.jar", "sha1": sha1(client), "size": len(client)}},
        "logging": {"client": {"argument": "-Dlog4j.configurationFile=${path}", "type": "log4j2-xml",
                               "file": {"id": "client-1.xml", "url": srv.base + "/mc/log4j.xml", "sha1": sha1(logcfg), "size": len(logcfg)}}},
        "libraries": [
            {"name": "org.example:foo:1.0", "downloads": {"artifact": {"path": "org/example/foo/1.0/foo-1.0.jar",
                      "url": srv.base + "/libs/org/example/foo/1.0/foo-1.0.jar", "sha1": sha1(lib), "size": len(lib)}}},
            {"name": "org.example:nat:1.0", "natives": {"linux": "natives-linux", "windows": "natives-windows", "osx": "natives-osx"},
             "extract": {"exclude": ["META-INF/"]}, "downloads": {"classifiers": classifiers}},
            {"name": "org.example:maconly:1.0", "rules": [{"action": "allow", "os": {"name": "osx"}}],
             "downloads": {"artifact": {"path": "org/example/maconly/1.0/maconly-1.0.jar", "url": srv.base + "/libs/NOPE", "sha1": "0" * 40, "size": 1}}},
        ],
        "arguments": {
            "jvm": ["-Djava.library.path=${natives_directory}", "-Dminecraft.launcher.brand=${launcher_name}", "-cp", "${classpath}",
                    {"rules": [{"action": "allow", "os": {"name": "osx"}}], "value": ["-XstartOnFirstThread"]}],
            "game": ["--username", "${auth_player_name}", "--version", "${version_name}", "--gameDir", "${game_directory}",
                     "--assetsDir", "${assets_root}", "--assetIndex", "${assets_index_name}", "--uuid", "${auth_uuid}",
                     "--accessToken", "${auth_access_token}", "--userType", "${user_type}",
                     {"rules": [{"action": "allow", "features": {"has_custom_resolution": True}}], "value": ["--width", "${resolution_width}", "--height", "${resolution_height}"]},
                     {"rules": [{"action": "allow", "features": {"is_demo_user": True}}], "value": "--demo"}]},
    }
    vb = json.dumps(vjson).encode()
    srv.add(f"/mc/versions/{VID}.json", vb)
    manifest = {"latest": {"release": VID, "snapshot": "99w01a"}, "versions": [
        {"id": VID, "type": "release", "url": srv.base + f"/mc/versions/{VID}.json", "sha1": sha1(vb), "releaseTime": "2026-01-01T00:00:00+00:00"},
        {"id": "99w01a", "type": "snapshot", "url": srv.base + "/mc/versions/99w01a.json", "sha1": "0" * 40, "releaseTime": "2026-02-01T00:00:00+00:00"},
        {"id": "b1.0", "type": "old_beta", "url": srv.base + "/x", "sha1": "0" * 40}]}
    srv.add("/mc/manifest.json", manifest)
    # Java runtime (linux layout): bin/java is a wrapper around the real JRE so it actually runs
    script = FAKE_JAVA_SCRIPT.encode()
    rt_manifest = {"files": {"bin": {"type": "directory"}, "bin/java": {"type": "file", "executable": True,
                    "downloads": {"raw": {"url": srv.base + "/runtime/java", "sha1": sha1(script), "size": len(script)}}}}}
    rtm = json.dumps(rt_manifest).encode()
    srv.add("/runtime/java", script); srv.add("/runtime/manifest.json", rtm)
    srv.add("/runtime/all.json", {platform_key(): {component: [{"manifest": {"url": srv.base + "/runtime/manifest.json", "sha1": sha1(rtm), "size": len(rtm)},
                                                                "version": {"name": "99"}}]}})
    return {"vjson": vjson, "client": client, "assets": assets, "native": native}
