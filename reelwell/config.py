"""Settings from environment variables (see server/.env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data: Path = Path("/data")
    port: int = 8880
    bind: str = "0.0.0.0"
    registration: str = "closed"
    max_upload_mb: int = 1024
    session_days: int = 30
    host_prefix: str = ""
    host_mount: Path = Path("/host-media")
    tz: str = "UTC"                                 # what `today` means in a time range
    notify_url: str = ""
    notify_key: str = ""

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            data=Path(e("REELWELL_DATA", "/data")),
            port=int(e("REELWELL_PORT", "8880")),
            bind=e("REELWELL_BIND", "0.0.0.0"),
            registration=(e("REELWELL_REGISTRATION") or "closed").lower(),
            max_upload_mb=int(e("REELWELL_MAX_UPLOAD_MB", "1024")),
            session_days=int(e("REELWELL_SESSION_DAYS", "30")),
            host_prefix=(e("REELWELL_HOST_PREFIX") or "").rstrip("/"),
            host_mount=Path(e("REELWELL_HOST_MOUNT", "/host-media")),
            tz=e("REELWELL_TZ") or "UTC",
            notify_url=e("NOTIFY_URL", ""),
            notify_key=e("NOTIFY_KEY", ""),
        )
