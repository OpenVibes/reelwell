"""MCP server at /mcp: lets AI agents register video locations, manage versions, and trigger edits."""
from __future__ import annotations

import contextvars
import json
from typing import Annotated, Any

import anyio
from fastapi import FastAPI
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .changes import Caller
from .db import ReelwellError
from .mcp_from import RANGE_SENTENCE, By, From, Server, To
from .store import Store
from .timewords import BadTime

INSTRUCTIONS = """Reelwell is the user's private video gallery, multi-version comparator, and FFmpeg editor on their server.

When you finish rendering a video (on PC or Mac):
- Keep the video in its default render location (do NOT duplicate large files unnecessarily).
- Call `register_video(project=..., host="pc" | "mac", path=..., label=..., notes=..., source_tool=...)`
  to add the location reference as a new version (take) inside that project.
- Projects can be grouped into collections (for example "Server Project" for app launch films, "Blender"
  for 3D films, "Family"). Pass `collection=...` to `register_video` to file a new project into one
  (created if new), or use `add_to_collection`. A project can be in several collections.
- PC videos stream directly to web and mobile; Mac videos show their metadata/poster and display as
  unavailable on mobile devices.
""" + RANGE_SENTENCE + "\n"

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


def asked(from_: str, to: str, by: str) -> dict[str, str]:
    return {"from": from_, "to": to, "by": by}


def times(r: dict[str, Any], from_: str, to: str) -> str:
    """When something was made and changed, for answers about a time."""
    return f" · made {r['created_at']}, updated {r['updated_at']}" if from_ or to else ""


def create_mcp(fastapi_app: FastAPI) -> tuple[Server, ASGIApp]:
    mcp = Server(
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

    def caller() -> Caller:
        c = _caller.get()
        return Caller("mcp", c[1]["name"] if c else "")

    async def run(fn, *a, **kw):  # type: ignore[no-untyped-def]
        try:
            return await anyio.to_thread.run_sync(lambda: fn(*a, **kw))
        except ReelwellError as e:
            raise ToolError(e.message) from e
        except BadTime as e:
            raise ToolError(str(e)) from e

    @mcp.tool(description="List video projects with their take counts, hosts and collections. Optionally only those in one collection, or made (by=updated: changed) in a time range.")
    async def list_projects(query: str = "", host: str = "", collection: str = "", from_: From = "", to: To = "", by: By = "") -> str:
        u = reader()
        projs = await run(store().list_projects, u["id"], q=query, host=host, collection=collection, when=asked(from_, to, by))
        if not projs and (from_ or to):
            return "No projects from that time."
        if not projs:
            return "No projects yet." if not collection else f"No projects in collection `{collection}`."
        lines = []
        for p in projs:
            hosts = ", ".join(p["hosts"]) or "empty"
            colls = ", ".join(c["title"] for c in p["collections"])
            lines.append(
                f"- **{p['title']}** (`{p['slug']}`, id `{p['id']}`): {p['take_count']} take(s) [{hosts}]"
                + (f" · in {colls}" if colls else "")
                + times(p, from_, to)
            )
        return "\n".join(lines)

    @mcp.tool(description="Create a new video project to group versions (takes) of the same video.")
    async def create_project(title: str, description: str = "", tags: list[str] | None = None) -> str:
        u = writer()
        p = await run(store().create_project, u["id"], title, description, tags or [], via=caller())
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
        collection: Annotated[str, Field(description="Optional collection to file the project in (title, slug or id; created if new)")] = "",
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
            collection=collection,
            via=caller(),
        )
        return (
            f"Registered take **{tk['label']}** (v{tk['version_num']}, id `{tk['id']}`) in project `{project}`"
            + (f", collection `{collection}`" if collection else "")
            + ".\n"
            f"- host: `{tk['host']}` · availability: `{tk['availability']}`\n"
            f"- path: `{tk['path']}`"
        )

    @mcp.tool(description="List collections (groups of projects, e.g. 'Server Project', 'Blender', 'Family') with their project counts. Optionally only those made (by=updated: changed) in a time range.")
    async def list_collections(from_: From = "", to: To = "", by: By = "") -> str:
        u = reader()
        cols = await run(store().list_collections, u["id"], asked(from_, to, by))
        if not cols and (from_ or to):
            return "No collections from that time."
        if not cols:
            return "No collections yet."
        return "\n".join(
            f"- **{c['title']}** (`{c['slug']}`, id `{c['id']}`): {c['project_count']} project(s), {c['take_count']} take(s)" + times(c, from_, to)
            for c in cols
        )

    @mcp.tool(description="Create a collection, optionally with projects in it (titles, slugs or ids).")
    async def create_collection(title: str, description: str = "", projects: list[str] | None = None) -> str:
        u = writer()
        c = await run(store().create_collection, u["id"], title, description, projects or [], via=caller())
        return f"Created collection **{c['title']}** (`{c['slug']}`, id `{c['id']}`) with {c['project_count']} project(s)."

    @mcp.tool(description="Add projects to a collection. The collection is created if it doesn't exist yet. A project can be in several collections.")
    async def add_to_collection(collection: str, projects: list[str]) -> str:
        u = writer()
        c = await run(store().add_to_collection, u["id"], collection, projects, create=True, via=caller())
        return f"**{c['title']}** now has {c['project_count']} project(s): " + ", ".join(p["title"] for p in c["projects"])

    @mcp.tool(description="Take projects out of a collection. The projects and their videos are kept.")
    async def remove_from_collection(collection: str, projects: list[str]) -> str:
        u = writer()
        c = await run(store().remove_from_collection, u["id"], collection, projects, via=caller())
        return f"**{c['title']}** now has {c['project_count']} project(s)."

    @mcp.tool(description="Rename a collection or change its description.")
    async def update_collection(collection: str, title: str | None = None, description: str | None = None) -> str:
        u = writer()
        c = await run(store().update_collection, u["id"], collection, title=title, description=description, via=caller())
        return f"Updated collection **{c['title']}** (`{c['slug']}`)."

    @mcp.tool(description="Delete a collection. Its projects and videos are kept.")
    async def delete_collection(collection: str) -> str:
        u = writer()
        await run(store().delete_collection, u["id"], collection, via=caller())
        return f"Deleted collection `{collection}`; its projects are untouched."

    @mcp.tool(description="List every version (take) inside a project; without a project, or with a time range, the newest takes of "
                          "all projects or of that one (at most 50). `take` is the id of a single one.")
    async def list_takes(project: str = "", from_: From = "", to: To = "", by: By = "", take: str = "") -> str:
        u = reader()
        if take or from_ or to or not project.strip():
            found = await run(store().list_takes, u["id"], project, asked(from_, to, by), take=take)
            if not found:
                return "No takes from that time." if from_ or to else "No such take." if take else "No takes yet."
            return "\n".join(
                f"- {t['project_title']}: v{t['version_num']} **{t['label']}** (`{t['id']}`) · {t['host']} ({t['availability']}) · "
                f"{t['duration']:.1f}s · `{t['path']}` · made {t['created_at']}, updated {t['updated_at']}" for t in found)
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
        tk = await run(store().update_take, u["id"], take_id, label=label, notes=notes, starred=starred, project_id=project_id, via=caller())
        return f"Updated take `{tk['id']}` ({tk['label']})."

    @mcp.tool(description="Move a take to trash (restorable).")
    async def delete_take(take_id: str) -> str:
        u = writer()
        await run(store().delete_take, u["id"], take_id, via=caller())
        return f"Moved take `{take_id}` to trash."

    @mcp.tool(description="Render a new take in a project using the FFmpeg timeline editor (trim, stitch clips, speed, gain, text overlays, fades).")
    async def render_edit(project_id: str, spec: dict[str, Any], label: str = "", notes: str = "") -> str:
        u = writer()
        tk = await run(store().render_edit, u["id"], project_id=project_id, spec=spec, label=label, notes=notes, via=caller())
        return f"Rendered new take **{tk['label']}** (`{tk['id']}`, {tk['duration']:.1f}s) in project `{project_id}`."

    @mcp.tool(description="What happened in a time range, newest first, as JSON: projects, takes and collections that were made, "
                          "changed or deleted, and who did it. kinds: for example [\"take\"] or [\"project.deleted\"]. actor: me, agent, "
                          "or a name. limit: at most 200. cursor: next_cursor of the last answer, for the next page.")
    async def changes(from_: From = "", to: To = "", kinds: list[str] | None = None, actor: str = "", limit: int = 50, cursor: str = "") -> str:
        u = reader()
        return json.dumps(await run(store().changes, u["id"], from_, to, kinds, actor, limit, cursor), ensure_ascii=False)

    @mcp.tool(description="Show recent activity in Reelwell. `changes` is the same with a time range.")
    async def recent_activity(limit: int = 20) -> str:
        u = reader()
        rows = await run(store().recent_activity, u["id"], limit=limit)
        if not rows:
            return "No recent activity."
        return "\n".join(f"- [{r['via']}] {r['action']}: {r['target']} {r['detail']}" for r in rows)

    return mcp, McpAuth(fastapi_app, mcp.streamable_http_app())
