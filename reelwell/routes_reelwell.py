"""Gallery, multi-version project, reference registration, Range streaming, and FFmpeg editor routes."""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import media
from .db import NotFound, TooLarge
from .deps import require_user, require_writer

router = APIRouter(prefix="/api/v1")


class ProjectIn(BaseModel):
    title: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)


class ProjectPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    pinned: bool | None = None


class RegisterTakeIn(BaseModel):
    project: str
    host: str = "pc"
    path: str
    label: str = ""
    notes: str = ""
    source_tool: str = ""
    duration: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    size: int = 0
    codec: str = ""
    poster_base64: str | None = None


class TakePatch(BaseModel):
    label: str | None = None
    notes: str | None = None
    starred: bool | None = None
    project_id: str | None = None


class RenderIn(BaseModel):
    project_id: str
    label: str = ""
    notes: str = ""
    spec: dict[str, Any]


@router.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "app": "reelwell", "version": "0.1.0"}


@router.get("/projects")
def list_projects(
    request: Request,
    q: str = "",
    host: str = "",
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    return {"projects": request.app.state.store.list_projects(user["id"], q=q, host=host)}


@router.post("/projects")
def create_project(
    body: ProjectIn,
    request: Request,
    writer: tuple[dict[str, Any], str] = Depends(require_writer),
) -> dict[str, Any]:
    user, via = writer
    return {"project": request.app.state.store.create_project(user["id"], body.title, body.description, body.tags, via=via)}


@router.get("/projects/{project_ref}")
def get_project(project_ref: str, request: Request, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return {"project": request.app.state.store.get_project(user["id"], project_ref)}


@router.patch("/projects/{project_id}")
def patch_project(
    project_id: str,
    body: ProjectPatch,
    request: Request,
    writer: tuple[dict[str, Any], str] = Depends(require_writer),
) -> dict[str, Any]:
    user, via = writer
    p = request.app.state.store.update_project(
        user["id"],
        project_id,
        title=body.title,
        description=body.description,
        tags=body.tags,
        pinned=body.pinned,
        via=via,
    )
    return {"project": p}


@router.delete("/projects/{project_id}")
def delete_project(
    project_id: str,
    request: Request,
    writer: tuple[dict[str, Any], str] = Depends(require_writer),
) -> dict[str, Any]:
    user, via = writer
    request.app.state.store.delete_project(user["id"], project_id, via=via)
    return {"ok": True}


@router.post("/takes/register")
def register_take(
    body: RegisterTakeIn,
    request: Request,
    writer: tuple[dict[str, Any], str] = Depends(require_writer),
) -> dict[str, Any]:
    user, via = writer
    tk = request.app.state.store.register_take(
        user["id"],
        project=body.project,
        host=body.host,
        path=body.path,
        label=body.label,
        notes=body.notes,
        source_tool=body.source_tool,
        duration=body.duration,
        width=body.width,
        height=body.height,
        fps=body.fps,
        size=body.size,
        codec=body.codec,
        poster_base64=body.poster_base64,
        via=via,
    )
    return {"take": tk}


@router.post("/takes/upload")
async def upload_take(
    request: Request,
    project: str = Form(...),
    label: str = Form(""),
    notes: str = Form(""),
    file: UploadFile = File(...),
    writer: tuple[dict[str, Any], str] = Depends(require_writer),
) -> dict[str, Any]:
    user, via = writer
    limit_mb = request.app.state.settings.max_upload_mb
    tmp = Path(tempfile.mkstemp(suffix=Path(file.filename or "video.mp4").suffix or ".mp4")[1])
    try:
        size = 0
        with tmp.open("wb") as f:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > limit_mb * 1024 * 1024:
                    raise TooLarge(f"That file is over the {limit_mb} MB upload limit (REELWELL_MAX_UPLOAD_MB).")
                f.write(chunk)
        tk = request.app.state.store.upload_take(
            user["id"],
            project=project,
            filename=file.filename or "video.mp4",
            src_path=tmp,
            label=label,
            notes=notes,
            via=via,
        )
        return {"take": tk}
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


@router.get("/takes/{take_id}")
def get_take(take_id: str, request: Request, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return {"take": request.app.state.store.get_take(user["id"], take_id)}


@router.patch("/takes/{take_id}")
def patch_take(
    take_id: str,
    body: TakePatch,
    request: Request,
    writer: tuple[dict[str, Any], str] = Depends(require_writer),
) -> dict[str, Any]:
    user, via = writer
    tk = request.app.state.store.update_take(
        user["id"],
        take_id,
        label=body.label,
        notes=body.notes,
        starred=body.starred,
        project_id=body.project_id,
        via=via,
    )
    return {"take": tk}


@router.delete("/takes/{take_id}")
def delete_take(
    take_id: str,
    request: Request,
    writer: tuple[dict[str, Any], str] = Depends(require_writer),
) -> dict[str, Any]:
    user, via = writer
    request.app.state.store.delete_take(user["id"], take_id, via=via)
    return {"ok": True}


@router.post("/takes/{take_id}/restore")
def restore_take(
    take_id: str,
    request: Request,
    writer: tuple[dict[str, Any], str] = Depends(require_writer),
) -> dict[str, Any]:
    user, via = writer
    return {"take": request.app.state.store.restore_take(user["id"], take_id, via=via)}


@router.get("/takes/{take_id}/stream")
def stream_take(take_id: str, request: Request, user: dict[str, Any] = Depends(require_user)):
    p = request.app.state.store.resolve_take_file(user["id"], take_id)
    if not p:
        raise NotFound("This take is not stored on the server (e.g. stored on Mac).")
    return media.range_stream(p, request)


@router.get("/takes/{take_id}/poster")
def poster_take(take_id: str, request: Request, user: dict[str, Any] = Depends(require_user)):
    tk = request.app.state.store.get_take(user["id"], take_id)
    rel = tk.get("poster_file") or ""
    if not rel:
        raise NotFound("No poster available.")
    p = (request.app.state.store.data / rel).resolve()
    if request.app.state.store.data.resolve() not in p.parents or not p.is_file():
        raise NotFound("No poster available.")
    return FileResponse(p, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.post("/editor/render")
def editor_render(
    body: RenderIn,
    request: Request,
    writer: tuple[dict[str, Any], str] = Depends(require_writer),
) -> dict[str, Any]:
    user, via = writer
    tk = request.app.state.store.render_edit(
        user["id"],
        project_id=body.project_id,
        spec=body.spec,
        label=body.label,
        notes=body.notes,
        via=via,
    )
    return {"take": tk}


@router.get("/activity")
def activity(request: Request, limit: int = 50, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return {"activity": request.app.state.store.recent_activity(user["id"], limit=limit)}
