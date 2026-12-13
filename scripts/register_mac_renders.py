#!/usr/bin/env python3
"""Register all rendered product-demo videos in ~/Documents/Video Editor/Render/ into Reelwell.

Usage:
  REELWELL_URL=http://<server>:8880 REELWELL_KEY=rwk_... python3 scripts/register_mac_renders.py
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

RENDER_DIR = Path.home() / "Documents" / "Video Editor" / "Render"


def probe(path: Path) -> dict:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=10, check=False,
        )
        info = json.loads(r.stdout or "{}")
        dur = float((info.get("format") or {}).get("duration") or 0)
        w = h = 0
        fps = 0.0
        for s in info.get("streams") or []:
            if s.get("codec_type") == "video":
                w, h = int(s.get("width") or 0), int(s.get("height") or 0)
                rfr = str(s.get("avg_frame_rate") or "0/1")
                if "/" in rfr and float(rfr.split("/")[1]) > 0:
                    fps = round(float(rfr.split("/")[0]) / float(rfr.split("/")[1]), 2)
                break
        return {"duration": dur, "width": w, "height": h, "fps": fps, "size": path.stat().st_size}
    except Exception:
        return {"duration": 0, "width": 0, "height": 0, "fps": 0, "size": path.stat().st_size}


def project_name(stem: str) -> tuple[str, str]:
    # Group e.g. Idlebeat_demo and Idlebeat_v0.6_demo into the same "Idlebeat" project!
    parts = stem.replace("_demo", "").replace("_edit", "").split("_")
    base = parts[0]
    label = stem.replace("_", " ")
    return base, label


def main() -> int:
    base_url = (os.environ.get("REELWELL_URL") or "").rstrip("/")
    key = (os.environ.get("REELWELL_KEY") or "").strip()
    if not base_url or not key:
        print("Set REELWELL_URL and REELWELL_KEY first.", file=sys.stderr)
        return 1

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for mp4 in sorted(RENDER_DIR.glob("*.mp4")):
        proj, label = project_name(mp4.stem)
        meta = probe(mp4)
        poster_path = mp4.with_name(mp4.stem + "_poster.jpg")
        poster_b64 = base64.b64encode(poster_path.read_bytes()).decode("ascii") if poster_path.is_file() else None
        payload = {
            "project": proj,
            "host": "mac",
            "path": f"~/Documents/Video Editor/Render/{mp4.name}",
            "label": label,
            "source_tool": "remotion",
            "poster_base64": poster_b64,
            **meta,
        }
        req = urllib.request.Request(
            f"{base_url}/api/v1/takes/register",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req, timeout=15) as resp:
            tk = json.loads(resp.read())["take"]
            print(f"Registered {proj} / {tk['label']} (v{tk['version_num']}) -> {tk['availability']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
