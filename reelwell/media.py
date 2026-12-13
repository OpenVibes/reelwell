"""Safe media path resolution (PC host mount + stored files), ffprobe, posters, and Range streaming."""
from __future__ import annotations

import json
import mimetypes
import subprocess
from pathlib import Path
from typing import Any, Iterator

from fastapi import Request
from fastapi.responses import StreamingResponse

from .db import NotFound


def resolve_playable_path(take: dict[str, Any], data_dir: Path, host_prefix: str, host_mount: Path) -> Path | None:
    """Return a readable local Path on this server if the take can be served, else None (e.g. Mac-only)."""
    stored = take.get("stored_file") or ""
    if stored:
        p = (data_dir / stored).resolve()
        if data_dir.resolve() in p.parents and p.is_file():
            return p

    host = (take.get("host") or "").lower()
    raw_path = (take.get("path") or "").strip()
    if host == "pc" and raw_path:
        # 1. Direct path (when running natively on PC or exact container path)
        direct = Path(raw_path)
        if direct.is_file():
            return direct
        # 2. Mapped through host_mount (when running in Docker with REELWELL_HOST_MOUNT)
        if host_mount.exists():
            rel = raw_path
            if host_prefix and rel.startswith(host_prefix):
                rel = rel[len(host_prefix):]
            elif rel.startswith("~/"):
                rel = rel[2:]
            rel = rel.lstrip("/")
            if rel:
                cand = (host_mount / rel).resolve()
                if (host_mount.resolve() == cand or host_mount.resolve() in cand.parents) and cand.is_file():
                    return cand
    return None


def probe_video(path: Path) -> dict[str, Any]:
    """Extract duration, width, height, fps, codec, size via ffprobe (best-effort)."""
    out: dict[str, Any] = {
        "duration": 0.0,
        "width": 0,
        "height": 0,
        "fps": 0.0,
        "codec": "",
        "size": path.stat().st_size if path.is_file() else 0,
    }
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0:
            return out
        info = json.loads(proc.stdout or "{}")
        fmt = info.get("format") or {}
        if fmt.get("duration"):
            out["duration"] = round(float(fmt["duration"]), 3)
        for st in info.get("streams") or []:
            if st.get("codec_type") == "video":
                out["width"] = int(st.get("width") or 0)
                out["height"] = int(st.get("height") or 0)
                out["codec"] = str(st.get("codec_name") or "")
                rfr = str(st.get("avg_frame_rate") or st.get("r_frame_rate") or "0/1")
                if "/" in rfr:
                    num, den = rfr.split("/", 1)
                    if float(den) > 0:
                        out["fps"] = round(float(num) / float(den), 2)
                break
    except Exception:
        pass
    return out


def make_poster(video_path: Path, poster_path: Path, at_sec: float | None = None) -> bool:
    """Grab a representative JPEG poster frame with ffmpeg."""
    poster_path.parent.mkdir(parents=True, exist_ok=True)
    seek = at_sec if at_sec is not None else 1.5
    try:
        r = subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{max(0.0, seek):.2f}",
                "-i", str(video_path),
                "-frames:v", "1",
                "-vf", "scale='min(960,iw)':-2",
                "-q:v", "4",
                str(poster_path),
            ],
            capture_output=True,
            timeout=20,
            check=False,
        )
        if r.returncode == 0 and poster_path.is_file() and poster_path.stat().st_size > 0:
            return True
        # Fallback to frame 0 for very short clips
        r2 = subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_path), "-frames:v", "1", "-vf", "scale='min(960,iw)':-2", "-q:v", "4", str(poster_path)],
            capture_output=True,
            timeout=20,
            check=False,
        )
        return r2.returncode == 0 and poster_path.is_file() and poster_path.stat().st_size > 0
    except Exception:
        return False


def range_stream(path: Path, request: Request) -> StreamingResponse:
    """HTTP 200 / 206 Partial Content video stream for smooth browser seeking."""
    if not path.is_file():
        raise NotFound("Video file not found on this server.")
    size = path.stat().st_size
    ctype = mimetypes.guess_type(path.name)[0] or "video/mp4"
    rng = request.headers.get("range")
    start, end = 0, size - 1
    status = 200
    if rng and rng.startswith("bytes="):
        part = rng[6:].split(",")[0].strip()
        a, _, b = part.partition("-")
        if a:
            start = int(a)
        if b:
            end = min(int(b), size - 1)
        elif a:
            end = size - 1
        if start >= size or start > end:
            start, end = 0, size - 1
        else:
            status = 206

    length = end - start + 1

    def gen() -> Iterator[bytes]:
        with path.open("rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                chunk = f.read(min(1 << 18, left))
                if not chunk:
                    break
                left -= len(chunk)
                yield chunk

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
        "Cache-Control": "private, max-age=3600",
    }
    if status == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return StreamingResponse(gen(), status_code=status, media_type=ctype, headers=headers)
