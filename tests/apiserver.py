"""Generic scripted HTTP API for provider tests: handler(method, path, query, body, headers) -> (status, json|bytes, headers)."""
import json, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class ApiServer:
    def __init__(self, handler):
        self.handler, self.requests, outer = handler, [], self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def _go(self):
                u = urllib.parse.urlparse(self.path); q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                n = int(self.headers.get("Content-Length") or 0); body = self.rfile.read(n) if n else b""
                outer.requests.append((self.command, u.path, q, body, dict(self.headers)))
                status, data, hdrs = outer._call(self.command, u.path, q, body, dict(self.headers))
                out = data if isinstance(data, bytes) else json.dumps(data).encode()
                self.send_response(status)
                for k, v in hdrs.items(): self.send_header(k, v)
                self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
            do_GET = do_POST = _go
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H); self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def _call(self, method, path, q, body, headers):
        res = self.handler(method, path, q, body, headers)
        return res if len(res) == 3 else (res[0], res[1], {})

    def close(self): self.httpd.shutdown(); self.httpd.server_close()
    def sent(self, prefix): return [r for r in self.requests if r[1].startswith(prefix)]
