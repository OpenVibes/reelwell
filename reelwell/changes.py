"""`changes`: what happened in the library, in the words of docs/CHANGES.md.

The activity log keeps its old words ("Added take", with the file's path beside it). Since 0.1.1 a line also has a kind,
an object, a title and a short sentence, and those never hold a path. `fill` gives them to the older lines at start,
as far as an old line can tell.
"""
from __future__ import annotations

import time
from datetime import tzinfo
from typing import Any, Iterable

from . import timewords
from .db import DB, Invalid

APP = "reelwell"
KEPT_DAYS = 30                                      # how long something that was deleted for good stays known
CHUNK = 300
# What an old line says: kind and summary.
OLD = {
    "Created project": ("project.created", "New project"),
    "Updated project": ("project.updated", "Edited"),
    "Deleted project": ("project.deleted", "Deleted with its takes"),
    "Created collection": ("collection.created", "New collection"),
    "Updated collection": ("collection.updated", "Edited"),
    "Deleted collection": ("collection.deleted", "Deleted, its projects were kept"),
    "Added to collection": ("collection.updated", "Added "),
    "Removed from collection": ("collection.updated", "Took out "),
    "Set collections": ("project.updated", "Now in "),
    "Added take": ("take.created", "New take"),
    "Updated take": ("take.updated", "Edited"),
    "Trashed take": ("take.deleted", "Moved to the trash"),
    "Restored take": ("take.restored", "Back from the trash"),
}


class Caller(str):
    """How a change came in (web, api or mcp), with the name of the API key it came with."""

    who: str = ""

    def __new__(cls, via: str, who: str = "") -> "Caller":
        c = super().__new__(cls, via)
        c.who = who
        return c


def names(titles: list[str]) -> str:
    return ", ".join(titles[:3]) + (f" and {len(titles) - 3} more" if len(titles) > 3 else "")


def fill(db: DB) -> None:
    """Words for the lines that a version before 0.1.1 wrote."""
    with db.tx() as c:
        for r in db.q("SELECT * FROM activity WHERE kind IS NULL"):
            c.execute("UPDATE activity SET kind=?, object=?, title=?, summary=? WHERE id=?", (*_old(db, r), r["id"]))


def _old(db: DB, r: dict[str, Any]) -> tuple[str, str, str, str]:
    kind, summary = OLD.get(r["action"], ("", ""))
    obj = ""
    if summary.endswith(" "):
        summary += r["detail"].replace("(s)", "" if r["detail"].startswith("1 ") else "s")
    if r["action"].startswith("Created "):
        what = kind.split(".")[0]
        i = db.val(f"SELECT id FROM {what}s WHERE user_id=? AND slug=? AND abs(created-?)<2",
                   (r["user_id"], r["detail"].removeprefix("slug: "), r["at"]))
        obj = f"{what}:{i}" if i else ""
    elif r["action"] == "Added take":           # its detail is a path, which stays in the old list
        i = db.val("SELECT id FROM takes WHERE user_id=? AND abs(created-?)<2", (r["user_id"], r["at"]))
        obj = f"take:{i}" if i else ""
    elif r["action"] == "Trashed take":
        obj = "take:" + r["detail"].removeprefix("id: ")
    return kind and f"{APP}.{kind}", obj, r["target"], summary


def actor(via: str, who: str | None, owner: str) -> dict[str, str]:
    """Signed in is `me`, an API key an agent. Before 0.1.1 the key's name wasn't kept."""
    return {"type": "me", "name": owner, "via": "web"} if via == "web" else {"type": "agent", "name": who or "", "via": via}


def fetch(kind: str, obj: str) -> dict[str, Any] | None:
    """Reelwell's own MCP tool that shows more about an object; none for what is gone."""
    what, _, i = obj.partition(":")
    if not i or kind.endswith(".deleted"):
        return None
    if what == "collection":
        return {"tool": "list_projects", "arguments": {"collection": i}}
    return {"tool": "list_takes", "arguments": {what: i}}


def wanted(kinds: str | Iterable[str] | None) -> list[str]:
    given = kinds.split(",") if isinstance(kinds, str) else kinds or []
    clean = [k.strip().lower().removeprefix(APP + ".") for k in given if k and k.strip()]
    return [f"{APP}.{k}" for k in clean if k != APP]


def out(r: dict[str, Any], owner: str, tz: tzinfo) -> dict[str, Any]:
    return {"id": r["id"], "at": timewords.iso(r["at"], tz), "kind": r["kind"], "object": r["object"], "title": r["title"],
            "actor": actor(r["via"], r["who"], owner), "summary": " ".join(r["summary"].split())[:200]}


def listing(db: DB, tz: tzinfo, user_id: str, start: str | None = None, end: str | None = None,
            kinds: str | Iterable[str] | None = None, who: str | None = None, limit: int = 50,
            cursor: str | None = None) -> dict[str, Any]:
    """One account's changes, newest first. The cursor is the id of the last line."""
    where, args = timewords.within(start, end, tz=tz, created="at")
    where += ["user_id=?", "kind!=''", "NOT (kind IN (?,?) AND at<?)"]
    args = [*args, user_id, f"{APP}.project.deleted", f"{APP}.collection.deleted", time.time() - KEPT_DAYS * 86400]
    below: tuple[float, int] = (float("inf"), 0)
    if cursor:
        r = db.one("SELECT at, rowid AS n FROM activity WHERE id=? AND user_id=?", (cursor, user_id))
        if not r:
            raise Invalid("That cursor isn't one of ours. Start from the first page.")
        below = (r["at"], r["n"])
    owner = db.val("SELECT name FROM users WHERE id=?", (user_id,), "")
    limit, asked, who = max(1, min(200, limit)), wanted(kinds), (who or "").strip().lower()
    found: list[dict[str, Any]] = []
    while len(found) <= limit:
        rows = db.q(f"SELECT *, rowid AS n FROM activity WHERE {' AND '.join(where)} AND (at<? OR (at=? AND rowid<?)) "
                    "ORDER BY at DESC, rowid DESC LIMIT ?", (*args, below[0], *below, CHUNK))
        for r in rows:
            c = out(r, owner, tz)
            if asked and not any(c["kind"] == k or c["kind"].startswith(k + ".") for k in asked):
                continue
            if who and who not in (c["actor"]["type"], c["actor"]["name"].lower()):
                continue
            found.append(c)
        if len(rows) < CHUNK:
            break
        below = (rows[-1]["at"], rows[-1]["n"])
    page = found[:limit]
    return {"changes": page, "next_cursor": page[-1]["id"] if len(found) > limit else None}
