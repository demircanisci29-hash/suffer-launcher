from __future__ import annotations
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    pw_salt BLOB NOT NULL, pw_hash BLOB NOT NULL,
    created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tokens(
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    device_id TEXT NOT NULL DEFAULT '', created REAL NOT NULL, expires REAL NOT NULL, revoked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS seqs(user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, seq INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS docs(
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    collection TEXT NOT NULL, doc_id TEXT NOT NULL,
    version INTEGER NOT NULL, seq INTEGER NOT NULL, data TEXT NOT NULL, deleted INTEGER NOT NULL DEFAULT 0,
    updated REAL NOT NULL, device_id TEXT NOT NULL DEFAULT '',
    PRIMARY KEY(user_id, collection, doc_id));
CREATE INDEX IF NOT EXISTS docs_seq ON docs(user_id, seq);
CREATE TABLE IF NOT EXISTS blobs(
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    sha256 TEXT NOT NULL, size INTEGER NOT NULL, created REAL NOT NULL, PRIMARY KEY(user_id, sha256));
CREATE TABLE IF NOT EXISTS backups(
    id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL, instance_id TEXT NOT NULL, kind TEXT NOT NULL, blob_sha256 TEXT NOT NULL, size INTEGER NOT NULL,
    meta TEXT NOT NULL DEFAULT '{}', created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS backups_user ON backups(user_id, created);
"""


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as c:
            c.executescript(SCHEMA)

    def connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=15, isolation_level=None)       # we manage transactions explicitly
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA journal_mode=WAL")
        return c
