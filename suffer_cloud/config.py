from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path


def _flag(v, default=False) -> bool:
    return default if v is None else str(v).strip().lower() in ("1", "true", "yes", "on")


@dataclass
class ServerConfig:
    data_dir: Path
    quota_bytes: int = 2 * 1024 ** 3
    max_blob_bytes: int = 512 * 1024 ** 2
    max_doc_bytes: int = 64 * 1024
    max_json_bytes: int = 1024 * 1024
    max_docs_per_user: int = 5000
    max_backups_per_user: int = 500
    allow_registration: bool = True
    require_https: bool = False         # set to 1 in production (behind a TLS-terminating proxy: also SUFFER_CLOUD_TRUST_PROXY=1)
    trust_proxy: bool = False
    token_days: int = 30
    login_max_failures: int = 5
    login_window_s: int = 600
    register_max_per_hour: int = 10

    @classmethod
    def from_env(cls, env=os.environ) -> "ServerConfig":
        g = env.get
        return cls(
            data_dir=Path(g("SUFFER_CLOUD_DATA_DIR", "./cloud-data")),
            quota_bytes=int(float(g("SUFFER_CLOUD_QUOTA_MB", 2048)) * 1024 ** 2),
            max_blob_bytes=int(float(g("SUFFER_CLOUD_MAX_BLOB_MB", 512)) * 1024 ** 2),
            allow_registration=_flag(g("SUFFER_CLOUD_ALLOW_REGISTRATION"), True),
            require_https=_flag(g("SUFFER_CLOUD_REQUIRE_HTTPS"), False),
            trust_proxy=_flag(g("SUFFER_CLOUD_TRUST_PROXY"), False),
            token_days=int(g("SUFFER_CLOUD_TOKEN_DAYS", 30)),
        )
