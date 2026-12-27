"""Suffer Cloud WSGI application. REST + JSON under /v1; blobs are raw bytes."""
from __future__ import annotations
import hashlib
import json
import logging
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import closing
from http import HTTPStatus
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs

from . import __version__
from .auth import (SlidingLimiter, burn_time, hash_password, new_token, password_problem, token_hash, valid_email,
                   verify_password)
from .config import ServerConfig
from .db import Database
from .storage import BlobStore, LocalBlobStore, SHA_RE

log = logging.getLogger("suffer_cloud")
COLLECTIONS = ("settings", "instances", "profiles")
ID_RE = re.compile(r"^[A-Za-z0-9_.:@-]{1,64}$")
BACKUP_KINDS = ("config", "world", "full")
CHUNK = 1 << 20


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str = "", headers: dict | None = None):
        super().__init__(message or code)
        self.status, self.code, self.message, self.headers = status, code, message or code, headers or {}


def _canon(data) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _depth_ok(v, depth=0) -> bool:
    if depth > 6:
        return False
    if isinstance(v, dict):
        return all(isinstance(k, str) and _depth_ok(x, depth + 1) for k, x in v.items())
    if isinstance(v, list):
        return len(v) <= 2000 and all(_depth_ok(x, depth + 1) for x in v)
    return v is None or isinstance(v, (str, int, float, bool))


class Request:
    def __init__(self, environ, cfg: ServerConfig):
        self.environ, self.cfg = environ, cfg
        self.method = environ["REQUEST_METHOD"].upper()
        self.path = environ.get("PATH_INFO", "/")
        self.query = {k: v[0] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}
        self.params: tuple = ()
        self.user: dict | None = None
        self.token_hash = ""
        xff = environ.get("HTTP_X_FORWARDED_FOR", "")
        self.ip = (xff.split(",")[0].strip() if (cfg.trust_proxy and xff) else environ.get("REMOTE_ADDR", "?")) or "?"

    @property
    def scheme(self) -> str:
        if self.cfg.trust_proxy and self.environ.get("HTTP_X_FORWARDED_PROTO"):
            return self.environ["HTTP_X_FORWARDED_PROTO"].split(",")[0].strip().lower()
        return self.environ.get("wsgi.url_scheme", "http")

    def content_length(self) -> int | None:
        v = self.environ.get("CONTENT_LENGTH")
        try:
            return int(v) if v not in (None, "") else None
        except ValueError:
            raise ApiError(400, "bad_request", "Invalid Content-Length.")

    def json(self) -> dict:
        n = self.content_length()
        if n is None:
            raise ApiError(411, "length_required", "Content-Length is required.")
        if n > self.cfg.max_json_bytes:
            raise ApiError(413, "too_large", "The request body is too large.")
        raw = self.environ["wsgi.input"].read(n) if n else b""
        try:
            d = json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            raise ApiError(400, "bad_json", "The request body is not valid JSON.")
        if not isinstance(d, dict):
            raise ApiError(400, "bad_json", "A JSON object was expected.")
        return d


class CloudApp:
    def __init__(self, cfg: ServerConfig, store: BlobStore | None = None, clock: Callable[[], float] = time.time):
        self.cfg, self.clock = cfg, clock
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        self.db = Database(cfg.data_dir / "cloud.sqlite3")
        self.store = store or LocalBlobStore(cfg.data_dir / "blobs")
        self.tmp = cfg.data_dir / "tmp"
        self.tmp.mkdir(exist_ok=True)
        for f in self.tmp.glob("*"):                                   # leftovers of interrupted uploads
            f.unlink(missing_ok=True)
        self.login_limiter = SlidingLimiter(cfg.login_max_failures, cfg.login_window_s)
        self.login_ip_limiter = SlidingLimiter(cfg.login_max_failures * 6, cfg.login_window_s)
        self.register_limiter = SlidingLimiter(cfg.register_max_per_hour, 3600)
        R = self._route
        self.routes = [
            R("GET", r"/v1/health", self.health, auth=False),
            R("POST", r"/v1/auth/register", self.register, auth=False),
            R("POST", r"/v1/auth/login", self.login, auth=False),
            R("POST", r"/v1/auth/logout", self.logout),
            R("GET", r"/v1/account", self.account),
            R("DELETE", r"/v1/account", self.account_delete),
            R("GET", r"/v1/sync/changes", self.sync_changes),
            R("POST", r"/v1/sync/push", self.sync_push),
            R("PUT", r"/v1/blobs/([0-9a-f]{64})", self.blob_put),
            R("GET", r"/v1/blobs/([0-9a-f]{64})", self.blob_get),
            R("HEAD", r"/v1/blobs/([0-9a-f]{64})", self.blob_head),
            R("POST", r"/v1/backups", self.backup_create),
            R("GET", r"/v1/backups", self.backup_list),
            R("DELETE", r"/v1/backups/([0-9a-f]{32})", self.backup_delete),
        ]

    @staticmethod
    def _route(method, pattern, fn, auth=True):
        return (method, re.compile("^" + pattern + "$"), fn, auth)

    # ================================================================== WSGI
    def __call__(self, environ, start_response):
        status, body, headers, uid = 500, {"error": "server_error", "message": "Internal error."}, {}, None
        try:
            req = Request(environ, self.cfg)
            if self.cfg.require_https and req.scheme != "https":
                raise ApiError(403, "https_required", "This server only accepts HTTPS connections.")
            fn, auth = self._match(req)
            if auth:
                self._authenticate(req)
                uid = req.user["id"]
            status, body, headers = fn(req)
        except ApiError as e:
            status, body, headers = e.status, {"error": e.code, "message": e.message}, e.headers
        except Exception:  # noqa: BLE001
            log.exception("unhandled error")
        log.info("%s %s -> %s user=%s", environ.get("REQUEST_METHOD"), environ.get("PATH_INFO"), status, uid)
        return self._respond(start_response, status, body, headers)

    def _match(self, req: Request):
        allowed = []
        for method, rx, fn, auth in self.routes:
            m = rx.match(req.path)
            if m:
                allowed.append(method)
                if method == req.method:
                    req.params = m.groups()
                    return fn, auth
        if allowed:
            raise ApiError(405, "method_not_allowed", "Method not allowed.", {"Allow": ", ".join(sorted(set(allowed)))})
        raise ApiError(404, "not_found", "Not found.")

    def _respond(self, start_response, status, body, headers):
        h = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", **headers}
        if isinstance(body, (dict, list)):
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            h.setdefault("Content-Type", "application/json; charset=utf-8"); h["Content-Length"] = str(len(data)); it = [data]
        elif isinstance(body, bytes):
            h.setdefault("Content-Length", str(len(body))); it = [body]     # HEAD answers keep the length of the entity they describe
        else:
            it = body                                              # streaming iterator (blob download)
        start_response(f"{status} {HTTPStatus(status).phrase}", list(h.items()))
        return it if not isinstance(it, list) else it

    def _authenticate(self, req: Request):
        auth = req.environ.get("HTTP_AUTHORIZATION", "")
        if not auth.startswith("Bearer ") or len(auth) > 300:
            raise ApiError(401, "unauthorized", "Sign in first.")
        th = token_hash(auth[7:].strip())
        with closing(self.db.connect()) as c:
            row = c.execute("SELECT u.id, u.email, t.token_hash FROM tokens t JOIN users u ON u.id=t.user_id "
                            "WHERE t.token_hash=? AND t.revoked=0 AND t.expires>?", (th, self.clock())).fetchone()
        if not row:
            raise ApiError(401, "unauthorized", "Your session expired. Sign in again.")
        req.user, req.token_hash = {"id": row["id"], "email": row["email"]}, row["token_hash"]

    # ================================================================== public
    def health(self, req):
        return 200, {"ok": True, "service": "suffer-cloud", "version": __version__, "registration": self.cfg.allow_registration,
                     "https": req.scheme == "https"}, {}

    def _issue_token(self, c, user_id: int, device_id: str):
        tok, now = new_token(), self.clock()
        exp = now + self.cfg.token_days * 86400
        c.execute("INSERT INTO tokens(token_hash,user_id,device_id,created,expires) VALUES(?,?,?,?,?)", (token_hash(tok), user_id, device_id[:64], now, exp))
        return {"token": tok, "expires": exp}

    def register(self, req):
        if not self.cfg.allow_registration:
            raise ApiError(403, "registration_closed", "Registration is disabled on this server.")
        if self.register_limiter.blocked(req.ip):
            raise ApiError(429, "rate_limited", "Too many sign-ups from this address. Try again later.")
        self.register_limiter.hit(req.ip)
        b = req.json()
        email, pw = str(b.get("email", "")).strip().lower(), b.get("password")
        if not valid_email(email):
            raise ApiError(400, "invalid_email", "Enter a valid e-mail address.")
        problem = password_problem(pw)
        if problem:
            raise ApiError(400, "weak_password", problem)
        salt, h = hash_password(pw)
        with closing(self.db.connect()) as c:
            try:
                cur = c.execute("INSERT INTO users(email,pw_salt,pw_hash,created) VALUES(?,?,?,?)", (email, salt, h, self.clock()))
            except sqlite3.IntegrityError:
                raise ApiError(409, "email_taken", "This e-mail is already registered.")
            uid = cur.lastrowid
            c.execute("INSERT INTO seqs(user_id,seq) VALUES(?,0)", (uid,))
            out = self._issue_token(c, uid, str(b.get("device_id", "")))
        return 201, {**out, "email": email}, {}

    def login(self, req):
        b = req.json()
        email, pw = str(b.get("email", "")).strip().lower(), b.get("password")
        key = f"{req.ip}|{email}"
        wait = max(self.login_limiter.blocked(key), self.login_ip_limiter.blocked(req.ip))
        if wait:
            raise ApiError(429, "rate_limited", "Too many failed sign-in attempts. Try again later.", {"Retry-After": str(int(wait) + 1)})
        with closing(self.db.connect()) as c:
            row = c.execute("SELECT id, pw_salt, pw_hash FROM users WHERE email=?", (email,)).fetchone() if isinstance(pw, str) else None
            ok = False
            if row:
                ok = verify_password(pw, row["pw_salt"], row["pw_hash"])
            elif isinstance(pw, str):
                burn_time(pw)
            if not ok:
                self.login_limiter.hit(key); self.login_ip_limiter.hit(req.ip)
                raise ApiError(401, "invalid_credentials", "Wrong e-mail or password.")
            self.login_limiter.reset(key)
            c.execute("DELETE FROM tokens WHERE expires<? OR revoked=1", (self.clock(),))
            out = self._issue_token(c, row["id"], str(b.get("device_id", "")))
        return 200, {**out, "email": email}, {}

    # ================================================================== account
    def logout(self, req):
        with closing(self.db.connect()) as c:
            c.execute("UPDATE tokens SET revoked=1 WHERE token_hash=?", (req.token_hash,))
        return 200, {"ok": True}, {}

    def _usage(self, c, uid: int) -> int:
        return c.execute("SELECT COALESCE(SUM(size),0) FROM blobs WHERE user_id=?", (uid,)).fetchone()[0]

    def account(self, req):
        uid = req.user["id"]
        with closing(self.db.connect()) as c:
            created = c.execute("SELECT created FROM users WHERE id=?", (uid,)).fetchone()[0]
            return 200, {"email": req.user["email"], "created": created, "quota_bytes": self.cfg.quota_bytes, "used_bytes": self._usage(c, uid),
                         "documents": c.execute("SELECT COUNT(*) FROM docs WHERE user_id=? AND deleted=0", (uid,)).fetchone()[0],
                         "backups": c.execute("SELECT COUNT(*) FROM backups WHERE user_id=?", (uid,)).fetchone()[0]}, {}

    def account_delete(self, req):
        pw = req.json().get("password")
        uid = req.user["id"]
        with closing(self.db.connect()) as c:
            row = c.execute("SELECT pw_salt, pw_hash FROM users WHERE id=?", (uid,)).fetchone()
            if not isinstance(pw, str) or not verify_password(pw, row["pw_salt"], row["pw_hash"]):
                raise ApiError(403, "invalid_credentials", "Wrong password.")
            c.execute("DELETE FROM users WHERE id=?", (uid,))              # cascades to tokens/docs/blobs/backups rows
        self.store.delete_user(uid)
        return 200, {"ok": True}, {}

    # ================================================================== sync
    @staticmethod
    def _doc_json(r) -> dict:
        return {"collection": r["collection"], "id": r["doc_id"], "version": r["version"], "seq": r["seq"], "deleted": bool(r["deleted"]),
                "data": json.loads(r["data"]), "updated": r["updated"], "device_id": r["device_id"]}

    def sync_changes(self, req):
        try:
            since, limit = max(0, int(req.query.get("since", 0))), min(1000, max(1, int(req.query.get("limit", 500))))
        except ValueError:
            raise ApiError(400, "bad_request", "since/limit must be integers.")
        with closing(self.db.connect()) as c:
            rows = c.execute("SELECT * FROM docs WHERE user_id=? AND seq>? ORDER BY seq LIMIT ?", (req.user["id"], since, limit)).fetchall()
        docs = [self._doc_json(r) for r in rows]
        return 200, {"docs": docs, "cursor": docs[-1]["seq"] if docs else since, "more": len(docs) == limit}, {}

    def sync_push(self, req):
        b = req.json()
        ops, device = b.get("ops"), str(b.get("device_id", ""))[:64]
        if not isinstance(ops, list) or len(ops) > 200:
            raise ApiError(400, "bad_request", "ops must be a list of at most 200 operations.")
        uid, results = req.user["id"], []
        with closing(self.db.connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                for op in ops:
                    results.append(self._apply_op(c, uid, device, op))
                c.execute("COMMIT")
            except BaseException:
                c.execute("ROLLBACK")
                raise
        return 200, {"results": results}, {}

    def _apply_op(self, c, uid: int, device: str, op) -> dict:
        try:
            kind, col, did, base = op["op"], op["collection"], op["id"], int(op.get("base_version", 0))
        except (KeyError, TypeError, ValueError):
            return {"status": "error", "message": "Malformed operation."}
        res = {"collection": col, "id": did}
        if kind not in ("put", "delete") or col not in COLLECTIONS or not isinstance(did, str) or not ID_RE.match(did) or base < 0:
            return {**res, "status": "error", "message": "Invalid operation, collection or id."}
        data = op.get("data", {}) if kind == "put" else {}
        if kind == "put":
            if not isinstance(data, dict) or not _depth_ok(data) or len(_canon(data).encode()) > self.cfg.max_doc_bytes:
                return {**res, "status": "error", "message": "Invalid or too large document."}
        row = c.execute("SELECT * FROM docs WHERE user_id=? AND collection=? AND doc_id=?", (uid, col, did)).fetchone()
        now = self.clock()

        def conflict():
            return {**res, "status": "conflict", "server": self._doc_json(row) if row else None}

        def bump(deleted: int, payload: dict):
            c.execute("UPDATE seqs SET seq=seq+1 WHERE user_id=?", (uid,))
            seq = c.execute("SELECT seq FROM seqs WHERE user_id=?", (uid,)).fetchone()[0]
            version = (row["version"] + 1) if row else 1
            c.execute("INSERT INTO docs(user_id,collection,doc_id,version,seq,data,deleted,updated,device_id) VALUES(?,?,?,?,?,?,?,?,?) "
                      "ON CONFLICT(user_id,collection,doc_id) DO UPDATE SET version=excluded.version, seq=excluded.seq, data=excluded.data, "
                      "deleted=excluded.deleted, updated=excluded.updated, device_id=excluded.device_id",
                      (uid, col, did, version, seq, _canon(payload), deleted, now, device))
            return {**res, "status": "ok", "version": version, "seq": seq}

        if kind == "put":
            if row is None:
                if base != 0:
                    return conflict()
                if c.execute("SELECT COUNT(*) FROM docs WHERE user_id=?", (uid,)).fetchone()[0] >= self.cfg.max_docs_per_user:
                    return {**res, "status": "error", "message": "Document limit reached."}
                return bump(0, data)
            if base == row["version"]:
                return bump(0, data)
            if not row["deleted"] and row["data"] == _canon(data):         # replay of an operation that already succeeded
                return {**res, "status": "ok", "version": row["version"], "seq": row["seq"]}
            return conflict()
        # delete
        if row is None or row["deleted"]:
            return {**res, "status": "ok", "version": row["version"] if row else 0, "seq": row["seq"] if row else 0}
        return bump(1, {}) if base == row["version"] else conflict()

    # ================================================================== blobs
    def blob_put(self, req):
        sha = req.params[0]
        n = req.content_length()
        uid = req.user["id"]
        if n is None:
            raise ApiError(411, "length_required", "Content-Length is required.")
        if n > self.cfg.max_blob_bytes:
            raise ApiError(413, "too_large", f"Files larger than {self.cfg.max_blob_bytes // 1024 ** 2} MB are not accepted.")
        with closing(self.db.connect()) as c:
            have = c.execute("SELECT size FROM blobs WHERE user_id=? AND sha256=?", (uid, sha)).fetchone()
            if have is None and self._usage(c, uid) + n > self.cfg.quota_bytes:
                raise ApiError(413, "quota_exceeded", "Your cloud storage is full.")
        tmp = self.tmp / secrets.token_hex(16)
        h, got, stream = hashlib.sha256(), 0, req.environ["wsgi.input"]
        try:
            with open(tmp, "wb") as f:
                while got < n:
                    chunk = stream.read(min(CHUNK, n - got))
                    if not chunk:
                        break
                    h.update(chunk); f.write(chunk); got += len(chunk)
            if got != n:
                raise ApiError(400, "incomplete", "The upload ended early.")
            if h.hexdigest() != sha:
                raise ApiError(400, "hash_mismatch", "The uploaded data does not match its SHA-256.")
            with closing(self.db.connect()) as c:
                c.execute("BEGIN IMMEDIATE")
                try:
                    if c.execute("SELECT 1 FROM blobs WHERE user_id=? AND sha256=?", (uid, sha)).fetchone():
                        c.execute("COMMIT")
                        return 200, {"sha256": sha, "size": n, "existed": True}, {}
                    if self._usage(c, uid) + n > self.cfg.quota_bytes:
                        raise ApiError(413, "quota_exceeded", "Your cloud storage is full.")
                    self.store.put_file(uid, sha, tmp)
                    c.execute("INSERT INTO blobs(user_id,sha256,size,created) VALUES(?,?,?,?)", (uid, sha, n, self.clock()))
                    c.execute("COMMIT")
                except BaseException:
                    c.execute("ROLLBACK")
                    raise
            return 201, {"sha256": sha, "size": n, "existed": False}, {}
        finally:
            tmp.unlink(missing_ok=True)

    def _blob_size(self, uid: int, sha: str) -> int:
        with closing(self.db.connect()) as c:
            r = c.execute("SELECT size FROM blobs WHERE user_id=? AND sha256=?", (uid, sha)).fetchone()
        if not r or not self.store.exists(uid, sha):
            raise ApiError(404, "not_found", "Not found.")
        return r["size"]

    def blob_head(self, req):
        return 200, b"", {"Content-Length": str(self._blob_size(req.user["id"], req.params[0])), "Content-Type": "application/octet-stream"}

    def blob_get(self, req):
        uid, sha = req.user["id"], req.params[0]
        size = self._blob_size(uid, sha)
        f = self.store.open(uid, sha)

        def it():
            try:
                while True:
                    chunk = f.read(CHUNK)
                    if not chunk:
                        break
                    yield chunk
            finally:
                f.close()
        return 200, it(), {"Content-Length": str(size), "Content-Type": "application/octet-stream"}

    # ================================================================== backups (catalogue of blobs)
    @staticmethod
    def _clean(s, n: int) -> str:
        return "".join(ch for ch in str(s) if ch.isprintable())[:n].strip()

    def backup_create(self, req):
        b, uid = req.json(), req.user["id"]
        name, inst, kind, sha, meta = self._clean(b.get("name", ""), 100), str(b.get("instance_id", ""))[:64], b.get("kind"), b.get("blob_sha256", ""), b.get("meta", {})
        if not name or kind not in BACKUP_KINDS or not SHA_RE.match(str(sha)) or not isinstance(meta, dict) or not _depth_ok(meta) or len(_canon(meta)) > 4096:
            raise ApiError(400, "bad_request", "name, kind, blob_sha256 and meta are required and must be valid.")
        with closing(self.db.connect()) as c:
            blob = c.execute("SELECT size FROM blobs WHERE user_id=? AND sha256=?", (uid, sha)).fetchone()
            if not blob:
                raise ApiError(400, "unknown_blob", "Upload the file first.")
            if c.execute("SELECT COUNT(*) FROM backups WHERE user_id=?", (uid,)).fetchone()[0] >= self.cfg.max_backups_per_user:
                raise ApiError(413, "too_many_backups", "Backup limit reached. Delete old backups first.")
            bid = uuid.uuid4().hex
            c.execute("INSERT INTO backups(id,user_id,name,instance_id,kind,blob_sha256,size,meta,created) VALUES(?,?,?,?,?,?,?,?,?)",
                      (bid, uid, name, inst, kind, sha, blob["size"], _canon(meta), self.clock()))
        return 201, {"id": bid}, {}

    def backup_list(self, req):
        with closing(self.db.connect()) as c:
            rows = c.execute("SELECT * FROM backups WHERE user_id=? ORDER BY created DESC", (req.user["id"],)).fetchall()
        return 200, {"backups": [{"id": r["id"], "name": r["name"], "instance_id": r["instance_id"], "kind": r["kind"], "blob_sha256": r["blob_sha256"],
                                  "size": r["size"], "meta": json.loads(r["meta"]), "created": r["created"]} for r in rows]}, {}

    def backup_delete(self, req):
        uid, bid = req.user["id"], req.params[0]
        with closing(self.db.connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT blob_sha256 FROM backups WHERE id=? AND user_id=?", (bid, uid)).fetchone()
            if not row:
                c.execute("ROLLBACK")
                raise ApiError(404, "not_found", "Backup not found.")
            c.execute("DELETE FROM backups WHERE id=?", (bid,))
            sha = row["blob_sha256"]
            orphan = not c.execute("SELECT 1 FROM backups WHERE user_id=? AND blob_sha256=?", (uid, sha)).fetchone()
            if orphan:
                c.execute("DELETE FROM blobs WHERE user_id=? AND sha256=?", (uid, sha))     # free the quota
            c.execute("COMMIT")
        if orphan:
            self.store.delete(uid, sha)
        return 200, {"ok": True}, {}


def create_app(env=None) -> CloudApp:
    import os
    return CloudApp(ServerConfig.from_env(env or os.environ))
