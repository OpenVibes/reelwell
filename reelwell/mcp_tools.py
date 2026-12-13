"""MCP server at /mcp: lets AI agents register video locations, manage versions, and trigger edits."""
from __future__ import annotations

import contextvars
from typing import Annotated, Any

import anyio
from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .db import ReelwellError
from .store import Store

INSTRUCTIONS = """Reelwell is the user's private video gallery, multi-version comparator, and FFmpeg editor on their server.

When you finish rendering a video (on PC or Mac):
- Keep the video in its default render location (do NOT duplicate large files unnecessarily).
- Call `register_video(project=..., host="pc" | "mac", path=..., label=..., notes=..., source_tool=...)`
  to add the location reference as a new version (take) inside that project.
- PC videos stream directly to web and mobile; Mac videos show their metadata/poster and display as
  unavailable on mobile devices.
"""

_caller: contextvars.ContextVar[tuple[dict[str, Any], dict[str, Any]] | None] = contextvars.ContextVar("reelwell_mcp", default=None)


class McpAuth:
    def __init__(self, fastapi_app: FastAPI, mcp_app: ASGIApp):
        self.fastapi_app, self.mcp_app = fastapi_app, mcp_app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        headers = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        h = headers.get("authorization", "")
        got = self.fastapi_app.state.auth.check(h[7:].strip()) if h.lower().startswith("bearer ") else None
        if not got:
            resp = JSONResponse({"error": {"code": "unauthorized", "message": "Send an rwk_ API key as a bearer token."}}, status_code=401)
            await resp(scope, receive, send)
            return
        reset = _caller.set(got)
        try:
            await self.mcp_app(dict(scope, path="/", raw_path=b"/", root_path=""), receive, send)
        finally:
            _caller.reset(reset)


def create_mcp(fastapi_app: FastAPI) -> tuple[FastMCP, ASGIApp]:
    mcp = FastMCP(
        name="Reelwell",
        instructions=INSTRUCTIONS,
        stateless_http=True,
        streamable_http_path="/",
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    def store() -> Store:
        return fastapi_app.state.store

    def reader() -> dict[str, Any]:
        c = _caller.get()
        if not c:
            raise ToolError("Not signed in.")
        return c[0]

    def writer() -> dict[str, Any]:
        c = _caller.get()
        if not c:
            raise ToolError("Not signed in.")
        if c[1]["scope"] != "full":
            raise ToolError("This API key is read-only.")
        return c[0]

    async def run(fn, *a, **kw):  # type: ignore[no-untyped-def]
        try:
            return await anyio.to_thread.run_sync(lambda: fn(*a, **kw))
        except ReelwellError as e:
            raise ToolError(e.message) from e

    @mcp.tool(description="List all video projects/collections with their take counts and hosts.")
    async def list_projects(query: str = "", host: str = "") -> str:
        u = reader()
        projs = await run(store().list_projects, u["id"], q=query, host=host)
        if not projs:
            return "No projects yet."
        lines = []
        for p in projs:
            hosts = ", ".join(p["hosts"]) or "empty"
            lines.append(f"- **{p['title']}** (`{p['slug']}`, id `{p['id']}`): {p['take_count']} take(s) [{hosts}]")
        return "\n".join(lines)

    @mcp.tool(description="Create a new video project/collection to group versions of the same video.")
    async def create_project(title: str, description: str = "", tags: list[str] | None = None) -> str:
        u = writer()
        p = await run(store().create_project, u["id"], title, description, tags or [], via="mcp")
        return f"Created project **{p['title']}** (`{p['slug']}`, id `{p['id']}`)."

    @mcp.tool(description="Register a video file location (on 'pc' or 'mac') into a project as a new version/take without copying the file.")
    async def register_video(
        project: Annotated[str, Field(description="Project title, slug, or ID (created automatically if new)")],
        path: Annotated[str, Field(description="Full path where the video is stored on its host")],
        host: Annotated[str, Field(description="'pc' (streamable to web & mobile) or 'mac' (reference only on mobile)")] = "pc",
        label: str = "",
        notes: str = "",
        source_tool: str = "remotion",
        duration: float = 0.0,
        width: int = 0,
        height: int = 0,
        fps: float = 0.0,
        poster_base64: str | None = None,
    ) -> str:
        u = writer()
        tk = await run(
            store().register_take,
            u["id"],
            project=project,
            host=host,
            path=path,
            label=label,
            notes=notes,
            source_tool=source_tool,
            duration=duration,
            width=width,
            height=height,
            fps=fps,
            poster_base64=poster_base64,
            via="mcp",
        )
        return (
            f"Registered take **{tk['label']}** (v{tk['version_num']}, id `{tk['id']}`) in project `{project}`.\n"
            f"- host: `{tk['host']}` · availability: `{tk['availability']}`\n"
            f"- path: `{tk['path']}`"
        )

    @mcp.tool(description="List every version (take) inside a project.")
    async def list_takes(project: str) -> str:
        u = reader()
        p = await run(store().get_project, u["id"], project)
        if not p["takes"]:
            return f"Project **{p['title']}** has no takes yet."
        lines = [f"## {p['title']} ({p['take_count']} takes)"]
        for t in p["takes"]:
            lines.append(f"- v{t['version_num']} **{t['label']}** (`{t['id']}`) · {t['host']} ({t['availability']}) · {t['duration']:.1f}s · `{t['path']}`")
        return "\n".join(lines)

    @mcp.tool(description="Update a take's label, notes, starred flag, or move it to another project.")
    async def update_take(take_id: str, label: str | None = None, notes: str | None = None, starred: bool | None = None, project_id: str | None = None) -> str:
        u = writer()
        tk = await run(store().update_take, u["id"], take_id, label=label, notes=notes, starred=starred, project_id=project_id, via="mcp")
        return f"Updated take `{tk['id']}` ({tk['label']})."

    @mcp.tool(description="Move a take to trash (restorable).")
    async def delete_take(take_id: str) -> str:
        u = writer()
        await run(store().delete_take, u["id"], take_id, via="mcp")
        return f"Moved take `{take_id}` to trash."

    @mcp.tool(description="Render a new take in a project using the FFmpeg timeline editor (trim, stitch clips, speed, gain, text overlays, fades).")
    async def render_edit(project_id: str, spec: dict[str, Any], label: str = "", notes: str = "") -> str:
        u = writer()
        tk = await run(store().render_edit, u["id"], project_id=project_id, spec=spec, label=label, notes=notes, via="mcp")
        return f"Rendered new take **{tk['label']}** (`{tk['id']}`, {tk['duration']:.1f}s) in project `{project_id}`."

    @mcp.tool(description="Show recent activity in Reelwell.")
    async def recent_activity(limit: int = 20) -> str:
        u = reader()
        rows = await run(store().recent_activity, u["id"], limit=limit)
        if not rows:
            return "No recent activity."
        return "\n".join(f"- [{r['via']}] {r['action']}: {r['target']} {r['detail']}" for r in rows)

    return mcp, McpAuth(fastapi_app, mcp.streamable_http_app())
