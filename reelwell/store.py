"""Reelwell store: projects, takes (versions), collections of projects, references (PC/Mac), editor renders, and activity."""
from __future__ import annotations

import base64
import json
import re
import shutil
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import changes, editor, media, timewords
from .changes import names
from .db import DB, Conflict, Invalid, NotFound, jload, now
from .notify import Notifier

When = dict[str, str]                               # a time range as it was asked for: from, to and by


def _slugify(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return s[:64] or uuid.uuid4().hex[:8]


def _times(created: float, updated: float | None) -> dict[str, str | None]:
    return {"created_at": timewords.iso(created), "updated_at": timewords.iso(updated or created)}


def _edits(was: dict[str, Any], said: dict[str, Any], title: str) -> str:
    """What an edit changed, in words; empty when everything is as it was."""
    new = {k: v for k, v in said.items() if v != was[k]}
    if title in new:
        return f"Renamed, was {was[title]}"
    for flag, words in (("starred", ("Starred", "No longer starred")), ("pinned", ("Pinned", "No longer pinned"))):
        if flag in new:
            return words[0] if new[flag] else words[1]
    return "Changed the " + " and ".join(new) if new else ""


class Store:
    def __init__(self, db: DB, data: Path, *, host_prefix: str = "", host_mount: Path = Path("/host-media"),
                 tz: str = "UTC", notifier: Notifier | None = None):
        self.db = db
        self.tz = timewords.zone(tz)
        self.notifier = notifier or Notifier(changes.APP, db.path)
        self._local = threading.local()
        self.data = data
        self.host_prefix = host_prefix
        self.host_mount = host_mount
        self.media_dir = data / "media"
        self.renders_dir = data / "renders"
        self.posters_dir = data / "posters"
        for d in (self.media_dir, self.renders_dir, self.posters_dir):
            d.mkdir(parents=True, exist_ok=True)
        changes.fill(db)

    @contextmanager
    def _action(self) -> Iterator[None]:
        """What somebody does at once: one transaction, however many lines of the log, and one alert."""
        if getattr(self._local, "lines", None) is not None:
            yield
            return
        self._local.lines = []
        try:
            with self.db.tx() as c:
                yield
                if self.notifier.enabled:
                    self._alert(c, self._local.lines)
        finally:
            self._local.lines = None
        self.notifier.wake()

    def _alert(self, c: Any, lines: list[dict[str, Any]]) -> None:
        """An alert about a new take rather than about the project and the collection that were made for it. Pingdesk
        belongs to the server's owner, so other accounts' changes stay out of it."""
        said = [x for x in lines if x["kind"]]
        x = next((x for x in said if x["kind"].startswith("reelwell.take.")), said[0] if said else None)
        user = self.db.one("SELECT name, role FROM users WHERE id=?", (x["user_id"],)) if x else None
        if not user or user["role"] != "owner":
            return
        row = changes.out(x, user["name"], self.tz)
        self.notifier.enqueue(c, kind=row["kind"], object=row["object"], summary=f"{row['title']}: {row['summary']}", actor=row["actor"],
                              needs="info", priority="low", fetch=changes.fetch(row["kind"], row["object"]), at=row["at"])

    def _log(self, user_id: str, action: str, target: str = "", detail: str = "", via: str = "web", *, obj: str,
             summary: str, title: str = "") -> None:
        """Every change passes here. `summary` is for `changes` and never holds a path; without one nothing changed,
        and only the old list shows the line."""
        kind = f"{changes.APP}.{changes.OLD[action][0]}" if summary else ""
        line = {"id": uuid.uuid4().hex[:12], "user_id": user_id, "at": now(), "via": via, "action": action, "target": target,
                "detail": detail, "kind": kind, "object": obj, "title": title or target, "summary": summary,
                "who": getattr(via, "who", "")}
        with self._action(), self.db.tx() as c:
            c.execute(f"INSERT INTO activity({', '.join(line)}) VALUES({', '.join('?' * len(line))})", tuple(line.values()))
            self._local.lines.append(line)

    def changes(self, user_id: str, start: str | None = None, end: str | None = None, kinds: Any = None, actor: str | None = None,
                limit: int = 50, cursor: str | None = None) -> dict[str, Any]:
        return changes.listing(self.db, self.tz, user_id, start, end, kinds, actor, limit, cursor)

    def _within(self, when: When | None, created: str = "created", updated: str = "updated") -> tuple[str, list[Any]]:
        """A time range as ` AND …` with its arguments; empty without one."""
        w = when or {}
        where, args = timewords.within(w.get("from"), w.get("to"), w.get("by"), self.tz, created, updated)
        return "".join(f" AND {x}" for x in where), args

    def _decorate_take(self, t: dict[str, Any]) -> dict[str, Any]:
        playable_path = media.resolve_playable_path(t, self.data, self.host_prefix, self.host_mount)
        host = (t.get("host") or "pc").lower()
        out = dict(t)
        out["edit_spec"] = jload(t.get("edit_spec"), None)
        out["starred"] = bool(t.get("starred"))
        out["playable"] = playable_path is not None
        if playable_path is not None:
            out["availability"] = "playable"
            out["stream_url"] = f"/api/v1/takes/{t['id']}/stream"
        elif host == "mac":
            out["availability"] = "mac_only"
            out["stream_url"] = None
        else:
            out["availability"] = "missing"
            out["stream_url"] = None
        out["poster_url"] = f"/api/v1/takes/{t['id']}/poster" if t.get("poster_file") else None
        out["updated"] = t.get("updated") or t["created"]
        out |= _times(t["created"], t.get("updated"))
        return out

    # ------------------------------------------------------------------ projects
    def _project_dict(self, r: dict[str, Any], takes: list[dict[str, Any]], colls: list[dict[str, Any]]) -> dict[str, Any]:
        p = dict(r)
        p["tags"] = jload(r.get("tags"), []) or []
        p["pinned"] = bool(r["pinned"])
        p["take_count"] = len(takes)
        p["latest"] = takes[0] if takes else None
        p["hosts"] = sorted({t["host"] for t in takes})
        p["takes"] = takes
        p["collections"] = colls
        return p | _times(r["created"], r["updated"])

    def _takes_of(self, project_id: str) -> list[dict[str, Any]]:
        return [
            self._decorate_take(t)
            for t in self.db.q(
                "SELECT * FROM takes WHERE project_id=? AND trashed IS NULL ORDER BY version_num DESC, created DESC",
                (project_id,),
            )
        ]

    def list_projects(self, user_id: str, q: str = "", host: str = "", collection: str = "",
                      when: When | None = None) -> list[dict[str, Any]]:
        cond, args = self._within(when)
        rows = self.db.q(f"SELECT * FROM projects WHERE user_id=?{cond} ORDER BY pinned DESC, updated DESC", (user_id, *args))
        if collection.strip():
            c = self._find_collection(user_id, collection)
            members = {r["project_id"] for r in self.db.q("SELECT project_id FROM collection_items WHERE collection_id=?", (c["id"],))}
            rows = [r for r in rows if r["id"] in members]
        by_proj = self._collections_by_project(user_id)
        ql = q.strip().lower()
        hl = host.strip().lower()
        out: list[dict[str, Any]] = []
        for r in rows:
            takes = self._takes_of(r["id"])
            if hl:
                takes = [t for t in takes if t["host"].lower() == hl]
                if not takes:
                    continue
            colls = by_proj.get(r["id"], [])
            tags = jload(r.get("tags"), []) or []
            if ql:
                hay = " ".join(
                    [r["title"], r["description"], " ".join(tags), " ".join(c["title"] for c in colls)]
                    + [t["label"] + " " + t["notes"] + " " + t["path"] for t in takes]
                ).lower()
                if ql not in hay:
                    continue
            out.append(self._project_dict(r, takes, colls))
        return out

    def list_takes(self, user_id: str, project: str = "", when: When | None = None, limit: int = 50,
                   take: str = "") -> list[dict[str, Any]]:
        """Takes of one project or of all of them, newest first, each with its project's title."""
        cond, args = self._within(when, "t.created", "COALESCE(t.updated, t.created)")
        if project.strip():
            cond, args = cond + " AND t.project_id=?", [*args, self._find_project_row(user_id, project)["id"]]
        if take:
            cond, args = cond + " AND t.id=?", [*args, take]
        rows = self.db.q("SELECT t.*, p.title AS project_title FROM takes t JOIN projects p ON p.id=t.project_id WHERE t.user_id=? "
                         f"AND t.trashed IS NULL{cond} ORDER BY t.created DESC LIMIT ?", (user_id, *args, max(1, min(200, limit))))
        return [self._decorate_take(r) for r in rows]

    def _title_of(self, project_id: str) -> str:
        return self.db.val("SELECT title FROM projects WHERE id=?", (project_id,), "")

    def _find_project_row(self, user_id: str, project_ref: str) -> dict[str, Any]:
        # An id, a slug, or the title (any case).
        ref = (project_ref or "").strip()
        r = self.db.one(
            "SELECT * FROM projects WHERE user_id=? AND (id=? OR slug=? OR slug=? OR lower(title)=lower(?))",
            (user_id, ref, ref, _slugify(ref), ref),
        )
        if not r:
            raise NotFound(f"Project not found: {ref}" if ref else "Project not found.")
        return r

    def get_project(self, user_id: str, project_ref: str) -> dict[str, Any]:
        r = self._find_project_row(user_id, project_ref)
        return self._project_dict(r, self._takes_of(r["id"]), self._collections_by_project(user_id).get(r["id"], []))

    def create_project(
        self,
        user_id: str,
        title: str,
        description: str = "",
        tags: list[str] | None = None,
        via: str = "web",
    ) -> dict[str, Any]:
        title = title.strip()
        if not title:
            raise Invalid("Project title is required.")
        base_slug = _slugify(title)
        slug = base_slug
        n = 2
        while self.db.one("SELECT 1 FROM projects WHERE user_id=? AND slug=?", (user_id, slug)):
            slug = f"{base_slug}-{n}"
            n += 1
        pid = uuid.uuid4().hex[:12]
        t = now()
        clean_tags = sorted({x.strip().lower() for x in (tags or []) if x.strip()})
        with self._action(), self.db.tx() as c:
            c.execute(
                "INSERT INTO projects(id, user_id, slug, title, description, tags, pinned, created, updated) VALUES(?,?,?,?,?,?,0,?,?)",
                (pid, user_id, slug, title, description.strip(), json.dumps(clean_tags), t, t),
            )
            self._log(user_id, "Created project", title, f"slug: {slug}", via=via, obj=f"project:{pid}", summary="New project")
        return self.get_project(user_id, pid)

    def find_or_create_project(self, user_id: str, title_or_id: str, via: str = "web") -> dict[str, Any]:
        ref = title_or_id.strip()
        if not ref:
            raise Invalid("Project name or ID is required.")
        r = self.db.one(
            "SELECT id FROM projects WHERE user_id=? AND (id=? OR slug=? OR lower(title)=lower(?))",
            (user_id, ref, _slugify(ref), ref),
        )
        if r:
            return self.get_project(user_id, r["id"])
        return self.create_project(user_id, ref, via=via)

    def update_project(
        self,
        user_id: str,
        project_id: str,
        *,
        title: str | None = None,
        description: str | None = None,
        tags: list[str] | None = None,
        pinned: bool | None = None,
        collections: list[str] | None = None,
        via: str = "web",
    ) -> dict[str, Any]:
        p = self.get_project(user_id, project_id)
        said: dict[str, Any] = {}
        if title is not None and title.strip():
            said["title"] = title.strip()
        if description is not None:
            said["description"] = description.strip()
        if tags is not None:
            said["tags"] = sorted({x.strip().lower() for x in tags if x.strip()})
        if pinned is not None:
            said["pinned"] = bool(pinned)
        row = said | ({"tags": json.dumps(said["tags"])} if "tags" in said else {}) | {"updated": now()}
        with self._action(), self.db.tx() as c:
            if collections is not None:
                self.set_project_collections(user_id, p["id"], collections, via=via)
            c.execute(f"UPDATE projects SET {', '.join(f'{k}=?' for k in row)} WHERE id=?", (*row.values(), p["id"]))
            self._log(user_id, "Updated project", title or p["title"], via=via, obj=f"project:{p['id']}",
                      title=said.get("title", p["title"]), summary=_edits(p, said, "title"))
        return self.get_project(user_id, p["id"])

    def delete_project(self, user_id: str, project_id: str, via: str = "web") -> None:
        p = self.get_project(user_id, project_id)
        n = p["take_count"]
        with self._action(), self.db.tx() as c:
            c.execute("DELETE FROM projects WHERE id=? AND user_id=?", (p["id"], user_id))
            self._log(user_id, "Deleted project", p["title"], via=via, obj=f"project:{p['id']}",
                      summary=f"Deleted with {n} take{'' if n == 1 else 's'}" if n else "Deleted")

    # ------------------------------------------------------------------ collections
    def _collections_by_project(self, user_id: str) -> dict[str, list[dict[str, Any]]]:
        rows = self.db.q(
            """SELECT ci.project_id, c.id, c.slug, c.title FROM collection_items ci
               JOIN collections c ON c.id=ci.collection_id WHERE c.user_id=? ORDER BY lower(c.title)""",
            (user_id,),
        )
        out: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            out.setdefault(r["project_id"], []).append({"id": r["id"], "slug": r["slug"], "title": r["title"]})
        return out

    def _find_collection(self, user_id: str, ref: str) -> dict[str, Any]:
        ref = (ref or "").strip()
        r = self.db.one(
            "SELECT * FROM collections WHERE user_id=? AND (id=? OR slug=? OR slug=? OR lower(title)=lower(?))",
            (user_id, ref, ref, _slugify(ref), ref),
        )
        if not r:
            raise NotFound(f"Collection not found: {ref}" if ref else "Collection not found.")
        return r

    def _collection_summary(self, c: dict[str, Any]) -> dict[str, Any]:
        projs = self.db.q(
            """SELECT p.id FROM collection_items ci JOIN projects p ON p.id=ci.project_id
               WHERE ci.collection_id=? ORDER BY p.pinned DESC, p.updated DESC""",
            (c["id"],),
        )
        covers: list[str] = []
        takes = 0
        for p in projs:
            takes += int(self.db.val("SELECT COUNT(*) FROM takes WHERE project_id=? AND trashed IS NULL", (p["id"],), 0))
            if len(covers) < 4:
                t = self.db.one(
                    """SELECT id FROM takes WHERE project_id=? AND trashed IS NULL AND poster_file!=''
                       ORDER BY version_num DESC, created DESC LIMIT 1""",
                    (p["id"],),
                )
                if t:
                    covers.append(f"/api/v1/takes/{t['id']}/poster")
        out = dict(c)
        out["project_count"] = len(projs)
        out["take_count"] = takes
        out["covers"] = covers
        return out | _times(c["created"], c["updated"])

    def list_collections(self, user_id: str, when: When | None = None) -> list[dict[str, Any]]:
        cond, args = self._within(when)
        rows = self.db.q(f"SELECT * FROM collections WHERE user_id=?{cond} ORDER BY lower(title)", (user_id, *args))
        return [self._collection_summary(r) for r in rows]

    def get_collection(self, user_id: str, ref: str) -> dict[str, Any]:
        c = self._collection_summary(self._find_collection(user_id, ref))
        c["projects"] = self.list_projects(user_id, collection=c["id"])
        return c

    def create_collection(
        self,
        user_id: str,
        title: str,
        description: str = "",
        projects: list[str] | None = None,
        via: str = "web",
    ) -> dict[str, Any]:
        title = title.strip()
        if not title:
            raise Invalid("Collection title is required.")
        if self.db.one("SELECT 1 FROM collections WHERE user_id=? AND lower(title)=lower(?)", (user_id, title)):
            raise Conflict(f"There is already a collection called {title}.")
        base_slug = _slugify(title)
        slug, n = base_slug, 2
        while self.db.one("SELECT 1 FROM collections WHERE user_id=? AND slug=?", (user_id, slug)):
            slug = f"{base_slug}-{n}"
            n += 1
        cid = uuid.uuid4().hex[:12]
        t = now()
        with self._action(), self.db.tx() as c:
            c.execute(
                "INSERT INTO collections(id, user_id, slug, title, description, created, updated) VALUES(?,?,?,?,?,?,?)",
                (cid, user_id, slug, title, description.strip(), t, t),
            )
            self._log(user_id, "Created collection", title, f"slug: {slug}", via=via, obj=f"collection:{cid}", summary="New collection")
            if projects:
                self.add_to_collection(user_id, cid, projects, via=via)
        return self.get_collection(user_id, cid)

    def find_or_create_collection(self, user_id: str, ref: str, via: str = "web") -> dict[str, Any]:
        try:
            return self._find_collection(user_id, ref)
        except NotFound:
            self.create_collection(user_id, ref, via=via)
            return self._find_collection(user_id, ref)

    def update_collection(
        self,
        user_id: str,
        ref: str,
        *,
        title: str | None = None,
        description: str | None = None,
        projects: list[str] | None = None,
        via: str = "web",
    ) -> dict[str, Any]:
        col = self._find_collection(user_id, ref)
        sets: list[str] = ["updated=?"]
        vals: list[Any] = [now()]
        if title is not None and title.strip() and title.strip() != col["title"]:
            if self.db.one(
                "SELECT 1 FROM collections WHERE user_id=? AND lower(title)=lower(?) AND id!=?", (user_id, title.strip(), col["id"])
            ):
                raise Conflict(f"There is already a collection called {title.strip()}.")
            sets.append("title=?")
            vals.append(title.strip())
        if description is not None:
            sets.append("description=?")
            vals.append(description.strip())
        new_ids: list[str] | None = None
        if projects is not None:
            new_ids = list(dict.fromkeys(self._find_project_row(user_id, p)["id"] for p in projects))
        vals.append(col["id"])
        t = now()
        said = {k: v.strip() for k, v in (("title", title), ("description", description)) if v is not None and (v.strip() or k != "title")}
        with self._action(), self.db.tx() as c:
            c.execute(f"UPDATE collections SET {', '.join(sets)} WHERE id=?", tuple(vals))
            summary = _edits(col, said, "title")
            if new_ids is not None:
                keep = set(new_ids)
                had = c.execute("SELECT project_id FROM collection_items WHERE collection_id=?", (col["id"],)).fetchall()
                if not summary and {r[0] for r in had} != keep:
                    summary = f"Now {len(keep)} project{'' if len(keep) == 1 else 's'}"
                for r in had:
                    if r[0] not in keep:
                        c.execute("DELETE FROM collection_items WHERE collection_id=? AND project_id=?", (col["id"], r[0]))
                for pid in new_ids:
                    c.execute("INSERT OR IGNORE INTO collection_items(collection_id, project_id, added) VALUES(?,?,?)", (col["id"], pid, t))
            detail = f"{len(new_ids)} project(s)" if new_ids is not None else ""
            self._log(user_id, "Updated collection", (title or "").strip() or col["title"], detail, via=via,
                      obj=f"collection:{col['id']}", summary=summary)
        return self.get_collection(user_id, col["id"])

    def delete_collection(self, user_id: str, ref: str, via: str = "web") -> None:
        col = self._find_collection(user_id, ref)
        with self._action(), self.db.tx() as c:
            c.execute("DELETE FROM collections WHERE id=? AND user_id=?", (col["id"], user_id))
            self._log(user_id, "Deleted collection", col["title"], "its projects were kept", via=via,
                      obj=f"collection:{col['id']}", summary="Deleted, its projects were kept")

    def add_to_collection(self, user_id: str, ref: str, projects: list[str], *, create: bool = False, via: str = "web") -> dict[str, Any]:
        with self._action(), self.db.tx() as c:
            col = self.find_or_create_collection(user_id, ref, via=via) if create else self._find_collection(user_id, ref)
            rows = [self._find_project_row(user_id, p) for p in projects]
            t, new = now(), []
            for r in rows:
                done = c.execute("INSERT OR IGNORE INTO collection_items(collection_id, project_id, added) VALUES(?,?,?)", (col["id"], r["id"], t))
                new += [r["title"]] if done.rowcount else []
            c.execute("UPDATE collections SET updated=? WHERE id=?", (t, col["id"]))
            if rows:
                self._log(user_id, "Added to collection", col["title"], ", ".join(r["title"] for r in rows), via=via,
                          obj=f"collection:{col['id']}", summary=f"Added {names(new)}" if new else "")
        return self.get_collection(user_id, col["id"])

    def remove_from_collection(self, user_id: str, ref: str, projects: list[str], via: str = "web") -> dict[str, Any]:
        col = self._find_collection(user_id, ref)
        rows = [self._find_project_row(user_id, p) for p in projects]
        with self._action(), self.db.tx() as c:
            gone: list[str] = []
            for r in rows:
                done = c.execute("DELETE FROM collection_items WHERE collection_id=? AND project_id=?", (col["id"], r["id"]))
                gone += [r["title"]] if done.rowcount else []
            c.execute("UPDATE collections SET updated=? WHERE id=?", (now(), col["id"]))
            if rows:
                self._log(user_id, "Removed from collection", col["title"], ", ".join(r["title"] for r in rows), via=via,
                          obj=f"collection:{col['id']}", summary=f"Took out {names(gone)}" if gone else "")
        return self.get_collection(user_id, col["id"])

    def set_project_collections(self, user_id: str, project_ref: str, collections: list[str], via: str = "web") -> None:
        p = self._find_project_row(user_id, project_ref)
        ids = list(dict.fromkeys(self._find_collection(user_id, c)["id"] for c in collections))
        had = {x["id"] for x in self._collections_by_project(user_id).get(p["id"], [])}
        t = now()
        with self._action(), self.db.tx() as c:
            c.execute(
                "DELETE FROM collection_items WHERE project_id=? AND collection_id IN (SELECT id FROM collections WHERE user_id=?)",
                (p["id"], user_id),
            )
            for cid in ids:
                c.execute("INSERT INTO collection_items(collection_id, project_id, added) VALUES(?,?,?)", (cid, p["id"], t))
            self._log(user_id, "Set collections", p["title"], f"{len(ids)} collection(s)", via=via, obj=f"project:{p['id']}",
                      summary=f"Now in {len(ids)} collection{'' if len(ids) == 1 else 's'}" if set(ids) != had else "")

    # ------------------------------------------------------------------ takes (versions)
    def get_take(self, user_id: str, take_id: str) -> dict[str, Any]:
        r = self.db.one("SELECT * FROM takes WHERE id=? AND user_id=? AND trashed IS NULL", (take_id, user_id))
        if not r:
            raise NotFound("Take not found.")
        return self._decorate_take(r)

    def resolve_take_file(self, user_id: str, take_id: str) -> Path | None:
        r = self.db.one("SELECT * FROM takes WHERE id=? AND user_id=? AND trashed IS NULL", (take_id, user_id))
        if not r:
            return None
        return media.resolve_playable_path(r, self.data, self.host_prefix, self.host_mount)

    def register_take(
        self,
        user_id: str,
        *,
        project: str,
        host: str = "pc",
        path: str = "",
        stored_file: str = "",
        label: str = "",
        notes: str = "",
        source_tool: str = "",
        duration: float = 0.0,
        width: int = 0,
        height: int = 0,
        fps: float = 0.0,
        size: int = 0,
        codec: str = "",
        poster_base64: str | None = None,
        parent_take_id: str | None = None,
        edit_spec: dict[str, Any] | None = None,
        collection: str = "",
        via: str = "web",
    ) -> dict[str, Any]:
        host = host.strip().lower()
        if host not in ("pc", "mac", "server"):
            raise Invalid("host must be 'pc', 'mac', or 'server'.")
        if not path.strip() and not stored_file.strip():
            raise Invalid("Provide a file path on the host or upload a video file.")

        if not project.strip():
            raise Invalid("Project name or ID is required.")
        tid = uuid.uuid4().hex[:12]

        # Probe real file if readable on this server
        probe_target = media.resolve_playable_path(
            {"host": host, "path": path, "stored_file": stored_file},
            self.data,
            self.host_prefix,
            self.host_mount,
        )
        if probe_target is not None:
            info = media.probe_video(probe_target)
            duration = duration or info["duration"]
            width = width or info["width"]
            height = height or info["height"]
            fps = fps or info["fps"]
            size = size or info["size"]
            codec = codec or info["codec"]

        poster_rel = ""
        if poster_base64:
            try:
                raw_img = base64.b64decode(poster_base64)
                pf = self.posters_dir / f"{tid}.jpg"
                pf.write_bytes(raw_img)
                poster_rel = f"posters/{tid}.jpg"
            except Exception:
                pass
        elif probe_target is not None:
            pf = self.posters_dir / f"{tid}.jpg"
            seek = min(2.0, duration * 0.25) if duration > 0 else 1.0
            if media.make_poster(probe_target, pf, at_sec=seek):
                poster_rel = f"posters/{tid}.jpg"

        # Reading the file took its time; from here on it is one transaction.
        with self._action(), self.db.tx() as c:
            proj = self.find_or_create_project(user_id, project, via=via)
            next_ver = int(self.db.val("SELECT MAX(version_num) FROM takes WHERE project_id=?", (proj["id"],), 0)) + 1
            final_label = label.strip() or f"v{next_ver}"
            t = now()
            c.execute(
                """INSERT INTO takes(
                   id, project_id, user_id, version_num, label, host, path, stored_file, poster_file,
                   duration, width, height, fps, size, codec, notes, source_tool, parent_take_id,
                   edit_spec, starred, via, created, updated
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?,?)""",
                (
                    tid, proj["id"], user_id, next_ver, final_label, host, path.strip(), stored_file.strip(),
                    poster_rel, float(duration), int(width), int(height), float(fps), int(size), codec.strip(),
                    notes.strip(), source_tool.strip(), parent_take_id,
                    json.dumps(edit_spec) if edit_spec else None, via, t, t,
                ),
            )
            c.execute("UPDATE projects SET updated=? WHERE id=?", (t, proj["id"]))
            self._log(user_id, "Added take", f"{proj['title']} · {final_label}", f"{host}:{path or stored_file}", via=via,
                      obj=f"take:{tid}", summary=f"New take, version {next_ver}")
            if collection.strip():
                self.add_to_collection(user_id, collection, [proj["id"]], create=True, via=via)
        return self.get_take(user_id, tid)

    def upload_take(
        self,
        user_id: str,
        *,
        project: str,
        filename: str,
        src_path: Path,
        label: str = "",
        notes: str = "",
        source_tool: str = "upload",
        collection: str = "",
        via: str = "web",
    ) -> dict[str, Any]:
        ext = Path(filename).suffix.lower() or ".mp4"
        if ext not in (".mp4", ".mov", ".mkv", ".webm", ".m4v"):
            raise Invalid("Supported video formats: mp4, mov, mkv, webm, m4v.")
        fname = f"{uuid.uuid4().hex[:12]}{ext}"
        dst = self.media_dir / fname
        shutil.move(str(src_path), str(dst))
        return self.register_take(
            user_id,
            project=project,
            host="server",
            path=filename,
            stored_file=f"media/{fname}",
            label=label or Path(filename).stem,
            notes=notes,
            source_tool=source_tool,
            collection=collection,
            via=via,
        )

    def update_take(
        self,
        user_id: str,
        take_id: str,
        *,
        label: str | None = None,
        notes: str | None = None,
        starred: bool | None = None,
        project_id: str | None = None,
        via: str = "web",
    ) -> dict[str, Any]:
        tk = self.get_take(user_id, take_id)
        said: dict[str, Any] = {}
        if label is not None and label.strip():
            said["label"] = label.strip()
        if notes is not None:
            said["notes"] = notes.strip()
        if starred is not None:
            said["starred"] = bool(starred)
        summary = _edits(tk, said, "label")
        row = dict(said)
        project = self._title_of(tk["project_id"])
        if project_id is not None:
            target_proj = self.get_project(user_id, project_id)
            next_v = int(self.db.val("SELECT MAX(version_num) FROM takes WHERE project_id=?", (target_proj["id"],), 0)) + 1
            row |= {"project_id": target_proj["id"], "version_num": next_v}
            if target_proj["id"] != tk["project_id"]:
                summary, project = f"Moved, was in {project}", target_proj["title"]
            else:
                summary = summary or f"Now version {next_v}"
        if row:
            row |= {"updated": now()} if summary else {}
            with self._action(), self.db.tx() as c:
                c.execute(f"UPDATE takes SET {', '.join(f'{k}=?' for k in row)} WHERE id=?", (*row.values(), tk["id"]))
                self._log(user_id, "Updated take", label or tk["label"], via=via, obj=f"take:{tk['id']}",
                          title=f"{project} · {said.get('label', tk['label'])}", summary=summary)
        return self.get_take(user_id, tk["id"])

    def delete_take(self, user_id: str, take_id: str, via: str = "web") -> None:
        tk = self.get_take(user_id, take_id)
        t = now()
        with self._action(), self.db.tx() as c:
            c.execute("UPDATE takes SET trashed=?, updated=? WHERE id=? AND user_id=?", (t, t, tk["id"], user_id))
            self._log(user_id, "Trashed take", tk["label"], f"id: {tk['id']}", via=via, obj=f"take:{tk['id']}",
                      title=f"{self._title_of(tk['project_id'])} · {tk['label']}", summary="Moved to the trash")

    def restore_take(self, user_id: str, take_id: str, via: str = "web") -> dict[str, Any]:
        r = self.db.one("SELECT * FROM takes WHERE id=? AND user_id=?", (take_id, user_id))
        if not r:
            raise NotFound("Take not found.")
        with self._action(), self.db.tx() as c:
            c.execute("UPDATE takes SET trashed=NULL, updated=? WHERE id=?", (now() if r["trashed"] else r["updated"], take_id))
            self._log(user_id, "Restored take", r["label"], via=via, obj=f"take:{take_id}",
                      title=f"{self._title_of(r['project_id'])} · {r['label']}", summary="Back from the trash" if r["trashed"] else "")
        return self.get_take(user_id, take_id)

    def render_edit(
        self,
        user_id: str,
        *,
        project_id: str,
        spec: dict[str, Any],
        label: str = "",
        notes: str = "",
        via: str = "web",
    ) -> dict[str, Any]:
        proj = self.get_project(user_id, project_id)
        out_name = f"edit_{uuid.uuid4().hex[:10]}.mp4"
        out_path = self.renders_dir / out_name
        editor.render_timeline(spec, lambda tid: self.resolve_take_file(user_id, tid), out_path)
        parent_id = str((spec.get("clips") or [{}])[0].get("take_id") or "") or None
        return self.register_take(
            user_id,
            project=proj["id"],
            host="server",
            path=out_name,
            stored_file=f"renders/{out_name}",
            label=label.strip() or f"Edit v{proj['take_count'] + 1}",
            notes=notes.strip() or "Rendered in Reelwell Editor",
            source_tool="reelwell-editor",
            parent_take_id=parent_id,
            edit_spec=spec,
            via=via,
        )

    def recent_activity(self, user_id: str, limit: int = 50, when: When | None = None) -> list[dict[str, Any]]:
        where, args = timewords.within((when or {}).get("from"), (when or {}).get("to"), tz=self.tz, created="at")
        return self.db.q(
            f"SELECT id, at, via, action, target, detail FROM activity WHERE {' AND '.join(['user_id=?', *where])} ORDER BY at DESC LIMIT ?",
            (user_id, *args, max(1, min(200, limit))),
        )
