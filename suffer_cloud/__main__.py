"""Development server:  python -m suffer_cloud --port 8787 --data-dir ./cloud-data
For production use a real WSGI server behind a TLS proxy (docs/CLOUD_DEPLOY.md)."""
import argparse
import logging
import os
import socketserver
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from .config import ServerConfig
from .app import CloudApp


class ThreadedServer(socketserver.ThreadingMixIn, WSGIServer):
    daemon_threads = True


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *a):
        pass


def main() -> int:
    ap = argparse.ArgumentParser(description="Suffer Cloud development server")
    ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8787); ap.add_argument("--data-dir")
    a = ap.parse_args()
    cfg = ServerConfig.from_env()
    if a.data_dir:
        cfg.data_dir = type(cfg.data_dir)(a.data_dir)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = CloudApp(cfg)
    if a.host not in ("127.0.0.1", "localhost", "::1") and not cfg.require_https:
        print("WARNING: listening on a public address without SUFFER_CLOUD_REQUIRE_HTTPS=1. Put a TLS proxy in front (docs/CLOUD_DEPLOY.md).")
    print(f"Suffer Cloud dev server on http://{a.host}:{a.port}  data: {cfg.data_dir.resolve()}")
    with make_server(a.host, a.port, app, server_class=ThreadedServer, handler_class=QuietHandler) as srv:
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
