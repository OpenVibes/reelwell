"""End-to-end tests for Reelwell: auth, projects, PC/Mac references, Range streaming, and FFmpeg editor."""
from __future__ import annotations

import subprocess
from urllib.parse import quote
from pathlib import Path

from fastapi.testclient import TestClient

from reelwell.app import create_app
from reelwell.config import Settings
from reelwell.editor import has_drawtext


def _make_sample_mp4(path: Path, dur: float = 2.0) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"color=c=#0E1113:s=320x180:d={dur}:r=24",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(path),
        ],
        check=True,
    )
    return path


def test_full_flow_and_ffmpeg_editor(tmp_path: Path):
    host_dir = tmp_path / "host"
    host_dir.mkdir()
    sample = _make_sample_mp4(host_dir / "demo_v1.mp4", dur=2.0)

    st = Settings(
        data=tmp_path / "data",
        registration="closed",
        host_prefix=str(host_dir),
        host_mount=host_dir,
    )
    app = create_app(st)
    with TestClient(app) as c:
        assert c.get("/api/v1/health").json()["app"] == "reelwell"

        # First user becomes owner; second is rejected
        r = c.post("/api/v1/auth/register", json={"email": "owner@example.com", "password": "password123", "name": "Sam"})
        assert r.status_code == 200
        assert r.json()["user"]["role"] == "owner"
        r2 = c.post("/api/v1/auth/register", json={"email": "other@example.com", "password": "password123"})
        assert r2.status_code == 403

        # Register a PC video reference (playable via host_mount)
        t1 = c.post(
            "/api/v1/takes/register",
            json={"project": "AppYard Demo", "host": "pc", "path": str(sample), "label": "v1 PC", "source_tool": "remotion"},
        )
        assert t1.status_code == 200
        take1 = t1.json()["take"]
        assert take1["playable"] is True
        assert take1["availability"] == "playable"
        assert take1["duration"] > 1.5

        # Range stream works (206 Partial Content)
        sr = c.get(take1["stream_url"], headers={"Range": "bytes=0-1023"})
        assert sr.status_code == 206
        assert len(sr.content) == 1024

        # Register a Mac video reference in the SAME project (unavailable on remote/mobile)
        t2 = c.post(
            "/api/v1/takes/register",
            json={"project": "AppYard Demo", "host": "mac", "path": "~/Documents/Video Editor/Render/AppYard_demo.mp4", "label": "v2 Mac"},
        )
        assert t2.status_code == 200
        take2 = t2.json()["take"]
        assert take2["playable"] is False
        assert take2["availability"] == "mac_only"
        assert take2["version_num"] == 2

        # Project groups both versions together
        projs = c.get("/api/v1/projects").json()["projects"]
        assert len(projs) == 1
        assert projs[0]["take_count"] == 2
        # A project can be looked up by its title as well as its id or slug
        by_title = c.get("/api/v1/projects/" + quote(projs[0]["title"].upper()))
        assert by_title.status_code == 200 and by_title.json()["project"]["id"] == projs[0]["id"]
        proj_id = projs[0]["id"]

        # Full-stack FFmpeg editor renders a trimmed cut + text overlay as v3 in the same project.
        # FFmpeg builds without drawtext (Homebrew's) can't do overlays: they get a clear error instead.
        overlays = [{"text": "Reelwell Test", "start": 0.1, "end": 1.0, "x": 0.5, "y": 0.8, "size": 24, "color": "#FFFFFF"}]
        if not has_drawtext():
            bad = c.post(
                "/api/v1/editor/render",
                json={"project_id": proj_id, "spec": {"clips": [{"take_id": take1["id"], "start": 0.2, "end": 1.4}], "overlays": overlays}},
            )
            assert bad.status_code == 400 and "drawtext" in bad.text
            overlays = []
        rend = c.post(
            "/api/v1/editor/render",
            json={
                "project_id": proj_id,
                "label": "v3 Tight Cut",
                "spec": {
                    "clips": [{"take_id": take1["id"], "start": 0.2, "end": 1.4, "speed": 1.0, "volume": 1.0}],
                    "overlays": overlays,
                    "fade_in": 0.1,
                    "fade_out": 0.1,
                },
            },
        )
        assert rend.status_code == 200, rend.text
        take3 = rend.json()["take"]
        assert take3["playable"] is True
        assert take3["version_num"] == 3
        assert take3["source_tool"] == "reelwell-editor"
        assert 0.8 <= take3["duration"] <= 1.6

        # API key creation + MCP unauthorized check
        assert c.post("/mcp", json={}).status_code == 401
        k = c.post("/api/v1/keys", json={"name": "Agent"}).json()["key"]
        assert k.startswith("rwk_")


def test_upload_respects_size_limit(tmp_path: Path):
    sample = _make_sample_mp4(tmp_path / "clip.mp4", dur=1.0)
    st = Settings(data=tmp_path / "data", registration="closed", max_upload_mb=1)
    with TestClient(create_app(st)) as c:
        c.post("/api/v1/auth/register", json={"email": "owner@example.com", "password": "password123"})
        ok = c.post("/api/v1/takes/upload", data={"project": "Uploads", "label": "small"},
                    files={"file": ("clip.mp4", sample.read_bytes(), "video/mp4")})
        assert ok.status_code == 200, ok.text
        assert ok.json()["take"]["playable"] is True
        big = c.post("/api/v1/takes/upload", data={"project": "Uploads"},
                     files={"file": ("big.mp4", b"\0" * (1024 * 1024 + 10), "video/mp4")})
        assert big.status_code == 413 and "upload limit" in big.text


def test_collections(tmp_path: Path):
    st = Settings(data=tmp_path / "data", registration="closed")
    with TestClient(create_app(st)) as c:
        c.post("/api/v1/auth/register", json={"email": "owner@example.com", "password": "password123"})
        reg = lambda project, **kw: c.post(  # noqa: E731
            "/api/v1/takes/register", json={"project": project, "host": "mac", "path": f"/r/{project}.mp4", **kw}
        )
        assert reg("Pingset Launch").status_code == 200
        assert reg("Printify Launch").status_code == 200
        assert reg("Robot Arm", collection="Blender").status_code == 200  # creates the collection
        assert reg("Beach Day").status_code == 200

        cols = c.get("/api/v1/collections").json()["collections"]
        assert [x["title"] for x in cols] == ["Blender"] and cols[0]["project_count"] == 1

        r = c.post("/api/v1/collections", json={"title": "Server Project", "projects": ["Pingset Launch", "printify-launch"]})
        assert r.status_code == 200, r.text
        sp = r.json()["collection"]
        assert sp["slug"] == "server-project" and sp["project_count"] == 2
        assert c.post("/api/v1/collections", json={"title": "server project"}).status_code == 409

        # Filter the projects list by collection; each project lists its collections
        only = c.get("/api/v1/projects?collection=server-project").json()["projects"]
        assert sorted(p["title"] for p in only) == ["Pingset Launch", "Printify Launch"]
        assert c.get("/api/v1/projects/pingset-launch").json()["project"]["collections"][0]["title"] == "Server Project"
        # Search also matches a collection's name
        assert [p["title"] for p in c.get("/api/v1/projects?q=blender").json()["projects"]] == ["Robot Arm"]

        # A project can be in several collections; PATCH replaces a project's set
        beach = c.get("/api/v1/projects/beach-day").json()["project"]
        fam = c.post("/api/v1/collections", json={"title": "Family"}).json()["collection"]
        r = c.patch(f"/api/v1/projects/{beach['id']}", json={"collections": [fam["id"], "Blender"]})
        assert sorted(x["title"] for x in r.json()["project"]["collections"]) == ["Blender", "Family"]
        r = c.patch(f"/api/v1/projects/{beach['id']}", json={"collections": ["family"]})
        assert [x["title"] for x in r.json()["project"]["collections"]] == ["Family"]

        # Add / remove one, replace the whole set, rename
        r = c.post(f"/api/v1/collections/{sp['id']}/projects", json={"projects": ["Beach Day"]})
        assert r.json()["collection"]["project_count"] == 3
        r = c.delete(f"/api/v1/collections/{sp['id']}/projects/beach-day")
        assert r.json()["collection"]["project_count"] == 2
        r = c.patch("/api/v1/collections/server-project", json={"projects": ["Pingset Launch"], "title": "Launch films"})
        got = r.json()["collection"]
        assert got["title"] == "Launch films" and [p["title"] for p in got["projects"]] == ["Pingset Launch"]
        assert c.get("/api/v1/collections/launch%20films").status_code == 200
        assert c.post(f"/api/v1/collections/{sp['id']}/projects", json={"projects": ["Nope"]}).status_code == 404

        # Deleting a collection keeps its projects; deleting a project leaves the collection
        assert c.delete("/api/v1/collections/family").status_code == 200
        assert c.get("/api/v1/projects/beach-day").json()["project"]["collections"] == []
        robot = c.get("/api/v1/projects/robot-arm").json()["project"]
        assert c.delete(f"/api/v1/projects/{robot['id']}").status_code == 200
        assert c.get("/api/v1/collections/blender").json()["collection"]["project_count"] == 0
        assert len(c.get("/api/v1/projects").json()["projects"]) == 3
