"""Blob storage abstraction. Implement BlobStore for S3/Azure/etc.; LocalBlobStore keeps files on disk
(content-addressed, per user; keys are validated so no path can escape the root)."""
from __future__ import annotations
import os
import re
import shutil
from abc import ABC, abstractmethod
from pathlib import Path
from typing import BinaryIO

SHA_RE = re.compile(r"^[0-9a-f]{64}$")


class BlobStore(ABC):
    @abstractmethod
    def put_file(self, user_id: int, sha256: str, tmp_path: Path) -> None: ...
    @abstractmethod
    def open(self, user_id: int, sha256: str) -> BinaryIO: ...
    @abstractmethod
    def exists(self, user_id: int, sha256: str) -> bool: ...
    @abstractmethod
    def delete(self, user_id: int, sha256: str) -> None: ...
    @abstractmethod
    def delete_user(self, user_id: int) -> None: ...


class LocalBlobStore(BlobStore):
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, user_id: int, sha256: str) -> Path:
        if not SHA_RE.match(sha256) or not isinstance(user_id, int):
            raise ValueError("bad blob key")
        return self.root / str(user_id) / sha256[:2] / sha256

    def put_file(self, user_id, sha256, tmp_path):
        p = self._path(user_id, sha256)
        p.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp_path, p)

    def open(self, user_id, sha256):
        return open(self._path(user_id, sha256), "rb")

    def exists(self, user_id, sha256):
        return self._path(user_id, sha256).is_file()

    def delete(self, user_id, sha256):
        self._path(user_id, sha256).unlink(missing_ok=True)

    def delete_user(self, user_id):
        shutil.rmtree(self.root / str(int(user_id)), ignore_errors=True)
