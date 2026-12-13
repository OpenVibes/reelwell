"""Full-stack FFmpeg non-destructive video editor engine.

Accepts an edit_spec:
{
  "clips": [
    {"take_id": "...", "start": 0.0, "end": 12.5, "speed": 1.0, "volume": 1.0, "mute": false}
  ],
  "overlays": [
    {"text": "v2 Cut", "start": 0.5, "end": 4.0, "x": 0.5, "y": 0.12, "size": 48, "color": "#FFFFFF"}
  ],
  "fade_in": 0.0,
  "fade_out": 0.5,
  "normalize_lufs": null
}
Renders a crisp H.264 + AAC (+faststart) MP4 ready to add as a new take in the project.
"""
from __future__ import annotations

import functools
import subprocess
from pathlib import Path
from typing import Any, Callable

from .db import Invalid


def _esc_text(s: str) -> str:
    return (
        s.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
        .replace("\n", " ")
    )


@functools.lru_cache(maxsize=1)
def has_drawtext() -> bool:
    """Text overlays need FFmpeg's drawtext filter, which some builds (e.g. Homebrew's) leave out."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-h", "filter=drawtext"], capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and "Unknown filter" not in (r.stdout + r.stderr)


def _has_audio(path: Path) -> bool:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return "audio" in (r.stdout or "")
    except Exception:
        return False


def _atempo_chain(speed: float) -> str:
    """Build valid FFmpeg atempo chain for any speed in [0.25, 4.0]."""
    parts: list[str] = []
    s = max(0.25, min(4.0, float(speed)))
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5")
        s *= 2.0
    parts.append(f"atempo={s:.4f}")
    return ",".join(parts)


def render_timeline(
    spec: dict[str, Any],
    resolve_take: Callable[[str], Path | None],
    output_path: Path,
) -> Path:
    clips = spec.get("clips") or []
    if not clips:
        raise Invalid("Add at least one clip to the timeline before rendering.")

    resolved: list[tuple[dict[str, Any], Path, bool]] = []
    for cl in clips:
        tid = str(cl.get("take_id") or "")
        p = resolve_take(tid)
        if not p or not p.is_file():
            raise Invalid(f"Take {tid} is not playable on this server (only PC or uploaded takes can be rendered).")
        start = max(0.0, float(cl.get("start") or 0.0))
        end = float(cl.get("end") or 0.0)
        if end > 0 and end <= start:
            raise Invalid("Each clip's end time must be greater than its start time.")
        resolved.append((cl, p, _has_audio(p)))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for _, p, _ in resolved:
        cmd.extend(["-i", str(p)])

    filters: list[str] = []
    concat_in: list[str] = []
    total_dur = 0.0

    for idx, (cl, _, has_aud) in enumerate(resolved):
        start = max(0.0, float(cl.get("start") or 0.0))
        end = float(cl.get("end") or 0.0)
        speed = max(0.25, min(4.0, float(cl.get("speed") or 1.0)))
        vol = 0.0 if cl.get("mute") else max(0.0, min(3.0, float(cl.get("volume", 1.0))))

        trim_args = f"start={start:.3f}" + (f":end={end:.3f}" if end > 0 else "")
        v_chain = (
            f"[{idx}:v]trim={trim_args},setpts=(PTS-STARTPTS)/{speed:.4f},"
            f"scale=1920:1080:force_original_aspect_ratio=decrease,"
            f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=#0E1113,setsar=1,format=yuv420p[v{idx}]"
        )
        filters.append(v_chain)

        if has_aud:
            a_chain = (
                f"[{idx}:a]atrim={trim_args},asetpts=PTS-STARTPTS,"
                f"{_atempo_chain(speed)},volume={vol:.3f},aresample=48000,aformat=channel_layouts=stereo[a{idx}]"
            )
        else:
            clip_dur = max(0.1, ((end - start) if end > start else 3.0) / speed)
            a_chain = f"anullsrc=r=48000:cl=stereo:d={clip_dur:.3f}[a{idx}]"
        filters.append(a_chain)
        concat_in.append(f"[v{idx}][a{idx}]")
        if end > start:
            total_dur += (end - start) / speed

    n = len(resolved)
    if n == 1:
        v_cur, a_cur = "v0", "a0"
    else:
        filters.append(f"{''.join(concat_in)}concat=n={n}:v=1:a=1[vc][ac]")
        v_cur, a_cur = "vc", "ac"

    # Text overlays
    overlays = spec.get("overlays") or []
    if any(str(ov.get("text") or "").strip() for ov in overlays) and not has_drawtext():
        raise Invalid(
            "Text overlays need an FFmpeg build with the drawtext filter, and this server's FFmpeg doesn't have it. "
            "The Docker image includes one; or render without overlays."
        )
    for oi, ov in enumerate(overlays):
        txt = _esc_text(str(ov.get("text") or "").strip())
        if not txt:
            continue
        os_t = max(0.0, float(ov.get("start") or 0.0))
        oe_t = max(os_t + 0.1, float(ov.get("end") or os_t + 3.0))
        size = max(14, min(140, int(ov.get("size") or 52)))
        color = str(ov.get("color") or "#FFFFFF").strip()
        if not color.startswith("#"):
            color = "#FFFFFF"
        x_frac = max(0.0, min(1.0, float(ov.get("x", 0.5))))
        y_frac = max(0.0, min(1.0, float(ov.get("y", 0.85))))
        nxt = f"vo{oi}"
        filters.append(
            f"[{v_cur}]drawtext=text='{txt}':fontsize={size}:fontcolor={color}:"
            f"x=(w-text_w)*{x_frac:.3f}:y=(h-text_h)*{y_frac:.3f}:"
            f"box=1:boxcolor=black@0.55:boxborderw=14:"
            f"enable='between(t,{os_t:.3f},{oe_t:.3f})'[{nxt}]"
        )
        v_cur = nxt

    # Video & audio fades
    fade_in = max(0.0, float(spec.get("fade_in") or 0.0))
    fade_out = max(0.0, float(spec.get("fade_out") or 0.0))
    if fade_in > 0:
        filters.append(f"[{v_cur}]fade=t=in:st=0:d={fade_in:.3f}[vfi]")
        filters.append(f"[{a_cur}]afade=t=in:st=0:d={fade_in:.3f}[afi]")
        v_cur, a_cur = "vfi", "afi"
    if fade_out > 0 and total_dur > fade_out:
        st = max(0.0, total_dur - fade_out)
        filters.append(f"[{v_cur}]fade=t=out:st={st:.3f}:d={fade_out:.3f}[vfo]")
        filters.append(f"[{a_cur}]afade=t=out:st={st:.3f}:d={fade_out:.3f}[afo]")
        v_cur, a_cur = "vfo", "afo"

    norm = spec.get("normalize_lufs")
    if norm is not None:
        target = max(-24.0, min(-8.0, float(norm)))
        filters.append(f"[{a_cur}]loudnorm=I={target:.1f}:TP=-1.5:LRA=11[anorm]")
        a_cur = "anorm"

    cmd.extend([
        "-filter_complex", ";".join(filters),
        "-map", f"[{v_cur}]",
        "-map", f"[{a_cur}]",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", "-movie_timescale", "1000",
        str(output_path),
    ])

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)
    if proc.returncode != 0 or not output_path.is_file():
        err = (proc.stderr or "").strip().splitlines()[-3:]
        raise Invalid("FFmpeg render failed: " + " ".join(err))
    return output_path
