import hashlib, json, socket, sys, tempfile, threading
from dataclasses import replace
from pathlib import Path
from wsgiref.simple_server import make_server
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import requests
from suffer_cloud.app import CloudApp
from suffer_cloud.config import ServerConfig
from suffer_cloud.__main__ import ThreadedServer, QuietHandler

PW = "correct horse battery"


class CloudServer:
    """Real HTTP server on a random port running the real WSGI app."""
    def __init__(self, data_dir=None, clock=None, **cfg):
        self.data_dir = Path(data_dir or tempfile.mkdtemp())
        self.cfg = ServerConfig(data_dir=self.data_dir, **cfg)
        self.app = CloudApp(self.cfg, clock=clock) if clock else CloudApp(self.cfg)
        self.httpd = make_server("127.0.0.1", 0, self.app, server_class=ThreadedServer, handler_class=QuietHandler)
        self.port = self.httpd.server_address[1]; self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self): self.httpd.shutdown(); self.httpd.server_close()
    def __enter__(self): return self
    def __exit__(self, *a): self.close()

    def call(self, method, path, token=None, json_body=None, data=None, headers=None):
        h = dict(headers or {})
        if token: h["Authorization"] = f"Bearer {token}"
        return requests.request(method, self.url + path, json=json_body, data=data, headers=h, timeout=15)

    def register(self, email="a@example.com", pw=PW, device="dev1"):
        r = self.call("POST", "/v1/auth/register", json_body={"email": email, "password": pw, "device_id": device}); assert r.status_code == 201, r.text
        return r.json()["token"]

    def push(self, token, ops, device="dev1"):
        r = self.call("POST", "/v1/sync/push", token, {"device_id": device, "ops": ops}); assert r.status_code == 200, r.text
        return r.json()["results"]

    def put_blob(self, token, data: bytes):
        sha = hashlib.sha256(data).hexdigest(); return sha, self.call("PUT", f"/v1/blobs/{sha}", token, data=data)

    def raw(self, method, path, token, body: bytes, claimed_length: int):
        """Send fewer bytes than announced, then close (a broken upload)."""
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        s.sendall((f"{method} {path} HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer {token}\r\nContent-Length: {claimed_length}\r\n\r\n").encode() + body)
        s.shutdown(socket.SHUT_WR)
        try: out = s.recv(4096)
        except OSError: out = b""
        s.close(); return out


def put_op(col, did, data, base=0): return {"op": "put", "collection": col, "id": did, "base_version": base, "data": data}
def del_op(col, did, base): return {"op": "delete", "collection": col, "id": did, "base_version": base}
