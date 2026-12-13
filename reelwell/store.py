"""Reelwell store: projects, takes (versions), collections of projects, references (PC/Mac), editor renders, and activity."""
from __future__ import annotations

import base64
import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Any

from . import editor, media
from .db import DB, Conflict, Invalid, NotFound, jload, now


def _slugify(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return s[:64] or uuid.uuid4().hex[:8]


class Store:
    def __init__(self, db: DB, data: Path, *, host_prefix: str = "", host_mount: Path = Path("/host-media")):
        self.db = db
        self.data = data
        self.host_prefix = host_prefix
        self.host_mount = host_mount
        self.media_dir = data / "media"
        self.renders_dir = data / "renders"
        self.posters_dir = data / "posters"
        for d in (self.media_dir, self.renders_dir, self.posters_dir):
            d.mkdir(parents=True, exist_ok=True)

    def _log(self, user_id: str, action: str, target: str = "", detail: str = "", via: str = "web") -> None:
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO activity(id, user_id, at, via, action, target, detail) VALUES(?,?,?,?,?,?,?)",
                (uuid.uuid4().hex[:12], user_id, now(), via, action, target, detail),
            )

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
        return p

    def _takes_of(self, project_id: str) -> list[dict[str, Any]]:
        return [
            self._decorate_take(t)
            for t in self.db.q(
                "SELECT * FROM takes WHERE project_id=? AND trashed IS NULL ORDER BY version_num DESC, created DESC",
                (project_id,),
            )
        ]

    def list_projects(self, user_id: str, q: str = "", host: str = "", collection: str = "") -> list[dict[str, Any]]:
        rows = self.db.q("SELECT * FROM projects WHERE user_id=? ORDER BY pinned DESC, updated DESC", (user_id,))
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
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO projects(id, user_id, slug, title, description, tags, pinned, created, updated) VALUES(?,?,?,?,?,?,0,?,?)",
                (pid, user_id, slug, title, description.strip(), json.dumps(clean_tags), t, t),
            )
        self._log(user_id, "Created project", title, f"slug: {slug}", via=via)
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
        if collections is not None:
            self.set_project_collections(user_id, p["id"], collections, via=via)
        sets: list[str] = ["updated=?"]
        vals: list[Any] = [now()]
        if title is not None and title.strip():
            sets.append("title=?")
            vals.append(title.strip())
        if description is not None:
            sets.append("description=?")
            vals.append(description.strip())
        if tags is not None:
            clean = sorted({x.strip().lower() for x in tags if x.strip()})
            sets.append("tags=?")
            vals.append(json.dumps(clean))
        if pinned is not None:
            sets.append("pinned=?")
            vals.append(1 if pinned else 0)
        vals.append(p["id"])
        with self.db.tx() as c:
            c.execute(f"UPDATE projects SET {', '.join(sets)} WHERE id=?", tuple(vals))
        self._log(user_id, "Updated project", title or p["title"], via=via)
        return self.get_project(user_id, p["id"])

    def delete_project(self, user_id: str, project_id: str, via: str = "web") -> None:
        p = self.get_project(user_id, project_id)
        with self.db.tx() as c:
            c.execute("DELETE FROM projects WHERE id=? AND user_id=?", (p["id"], user_id))
        self._log(user_id, "Deleted project", p["title"], via=via)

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
        return out

    def list_collections(self, user_id: str) -> list[dict[str, Any]]:
        rows = self.db.q("SELECT * FROM collections WHERE user_id=? ORDER BY lower(title)", (user_id,))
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
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO collections(id, user_id, slug, title, description, created, updated) VALUES(?,?,?,?,?,?,?)",
                (cid, user_id, slug, title, description.strip(), t, t),
            )
        self._log(user_id, "Created collection", title, f"slug: {slug}", via=via)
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
        with self.db.tx() as c:
            c.execute(f"UPDATE collections SET {', '.join(sets)} WHERE id=?", tuple(vals))
            if new_ids is not None:
                keep = set(new_ids)
                for r in c.execute("SELECT project_id FROM collection_items WHERE collection_id=?", (col["id"],)).fetchall():
                    if r[0] not in keep:
                        c.execute("DELETE FROM collection_items WHERE collection_id=? AND project_id=?", (col["id"], r[0]))
                for pid in new_ids:
                    c.execute("INSERT OR IGNORE INTO collection_items(collection_id, project_id, added) VALUES(?,?,?)", (col["id"], pid, t))
        detail = f"{len(new_ids)} project(s)" if new_ids is not None else ""
        self._log(user_id, "Updated collection", (title or "").strip() or col["title"], detail, via=via)
        return self.get_collection(user_id, col["id"])

    def delete_collection(self, user_id: str, ref: str, via: str = "web") -> None:
        col = self._find_collection(user_id, ref)
        with self.db.tx() as c:
            c.execute("DELETE FROM collections WHERE id=? AND user_id=?", (col["id"], user_id))
        self._log(user_id, "Deleted collection", col["title"], "its projects were kept", via=via)

    def add_to_collection(self, user_id: str, ref: str, projects: list[str], *, create: bool = False, via: str = "web") -> dict[str, Any]:
        col = self.find_or_create_collection(user_id, ref, via=via) if create else self._find_collection(user_id, ref)
        rows = [self._find_project_row(user_id, p) for p in projects]
        t = now()
        with self.db.tx() as c:
            for r in rows:
                c.execute("INSERT OR IGNORE INTO collection_items(collection_id, project_id, added) VALUES(?,?,?)", (col["id"], r["id"], t))
            c.execute("UPDATE collections SET updated=? WHERE id=?", (t, col["id"]))
        if rows:
            self._log(user_id, "Added to collection", col["title"], ", ".join(r["title"] for r in rows), via=via)
        return self.get_collection(user_id, col["id"])

    def remove_from_collection(self, user_id: str, ref: str, projects: list[str], via: str = "web") -> dict[str, Any]:
        col = self._find_collection(user_id, ref)
        rows = [self._find_project_row(user_id, p) for p in projects]
        with self.db.tx() as c:
            for r in rows:
                c.execute("DELETE FROM collection_items WHERE collection_id=? AND project_id=?", (col["id"], r["id"]))
            c.execute("UPDATE collections SET updated=? WHERE id=?", (now(), col["id"]))
        if rows:
            self._log(user_id, "Removed from collection", col["title"], ", ".join(r["title"] for r in rows), via=via)
        return self.get_collection(user_id, col["id"])

    def set_project_collections(self, user_id: str, project_ref: str, collections: list[str], via: str = "web") -> None:
        p = self._find_project_row(user_id, project_ref)
        ids = list(dict.fromkeys(self._find_collection(user_id, c)["id"] for c in collections))
        t = now()
        with self.db.tx() as c:
            c.execute(
                "DELETE FROM collection_items WHERE project_id=? AND collection_id IN (SELECT id FROM collections WHERE user_id=?)",
                (p["id"], user_id),
            )
            for cid in ids:
                c.execute("INSERT INTO collection_items(collection_id, project_id, added) VALUES(?,?,?)", (cid, p["id"], t))
        self._log(user_id, "Set collections", p["title"], f"{len(ids)} collection(s)", via=via)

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

        proj = self.find_or_create_project(user_id, project, via=via)
        tid = uuid.uuid4().hex[:12]
        next_ver = int(self.db.val("SELECT MAX(version_num) FROM takes WHERE project_id=?", (proj["id"],), 0)) + 1
        final_label = label.strip() or f"v{next_ver}"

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

        t = now()
        with self.db.tx() as c:
            c.execute(
                """INSERT INTO takes(
                   id, project_id, user_id, version_num, label, host, path, stored_file, poster_file,
                   duration, width, height, fps, size, codec, notes, source_tool, parent_take_id,
                   edit_spec, starred, via, created
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?)""",
                (
                    tid, proj["id"], user_id, next_ver, final_label, host, path.strip(), stored_file.strip(),
                    poster_rel, float(duration), int(width), int(height), float(fps), int(size), codec.strip(),
                    notes.strip(), source_tool.strip(), parent_take_id,
                    json.dumps(edit_spec) if edit_spec else None, via, t,
                ),
            )
            c.execute("UPDATE projects SET updated=? WHERE id=?", (t, proj["id"]))

        self._log(user_id, "Added take", f"{proj['title']} · {final_label}", f"{host}:{path or stored_file}", via=via)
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
        sets: list[str] = []
        vals: list[Any] = []
        if label is not None and label.strip():
            sets.append("label=?")
            vals.append(label.strip())
        if notes is not None:
            sets.append("notes=?")
            vals.append(notes.strip())
        if starred is not None:
            sets.append("starred=?")
            vals.append(1 if starred else 0)
        if project_id is not None:
            target_proj = self.get_project(user_id, project_id)
            next_v = int(self.db.val("SELECT MAX(version_num) FROM takes WHERE project_id=?", (target_proj["id"],), 0)) + 1
            sets.extend(["project_id=?", "version_num=?"])
            vals.extend([target_proj["id"], next_v])
        if sets:
            vals.append(tk["id"])
            with self.db.tx() as c:
                c.execute(f"UPDATE takes SET {', '.join(sets)} WHERE id=?", tuple(vals))
            self._log(user_id, "Updated take", label or tk["label"], via=via)
        return self.get_take(user_id, tk["id"])

    def delete_take(self, user_id: str, take_id: str, via: str = "web") -> None:
        tk = self.get_take(user_id, take_id)
        with self.db.tx() as c:
            c.execute("UPDATE takes SET trashed=? WHERE id=? AND user_id=?", (now(), tk["id"], user_id))
        self._log(user_id, "Trashed take", tk["label"], f"id: {tk['id']}", via=via)

    def restore_take(self, user_id: str, take_id: str, via: str = "web") -> dict[str, Any]:
        r = self.db.one("SELECT * FROM takes WHERE id=? AND user_id=?", (take_id, user_id))
        if not r:
            raise NotFound("Take not found.")
        with self.db.tx() as c:
            c.execute("UPDATE takes SET trashed=NULL WHERE id=?", (take_id,))
        self._log(user_id, "Restored take", r["label"], via=via)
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

    def recent_activity(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        return self.db.q(
            "SELECT id, at, via, action, target, detail FROM activity WHERE user_id=? ORDER BY at DESC LIMIT ?",
            (user_id, max(1, min(200, limit))),
        )
