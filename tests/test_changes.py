"""Times, `changes` and alerts (docs/CHANGES.md), and that nothing an older client reads has changed.

saved/ holds a made-up library from 0.1.0, and what 0.1.0 answered for it.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from reelwell import media
from reelwell.app import create_app
from reelwell.config import Settings

SAVED = Path(__file__).parent / "saved"
API = "/api/v1"
DAY = 86400
NEW = {"created_at", "updated_at", "updated"}


@pytest.fixture(scope="module")
def was():
    return json.loads((SAVED / "reelwell-0.1.0-answers.json").read_text())


class World:
    """A server with its owner signed in, an agent's key and a read-only key."""

    def __init__(self, folder: Path, register: bool = True, **settings):
        self.app = create_app(Settings(data=folder, host_mount=folder / "none", **settings))
        self.db, auth = self.app.state.db, self.app.state.auth
        if register:
            auth.register("owner@example.com", "correct-horse", "Sam")
        self.me = self.client("owner@example.com", "session", "Web browser")
        self.agent = self.client("owner@example.com", "key", "claude-code")
        self.reader = self.client("owner@example.com", "key", "reader", "read")

    def client(self, email, kind, name, scope="full"):
        auth = self.app.state.auth
        return TestClient(self.app, headers={"Authorization": "Bearer " + auth.issue(auth.find_user(email)["id"], kind, name, scope)[0]})

    def do(self, method, path, body=None, who=None, status=200):
        r = (who or self.me).request(method, API + path, json=body)
        assert r.status_code == status, r.text
        return r.json()

    def get(self, path, who=None, status=200):
        return self.do("GET", path, who=who, status=status)

    def changes(self, query="limit=200", who=None):
        return self.get("/changes?" + query, who or self.reader)["changes"]

    def said(self, query="limit=200"):
        return [(c["kind"].removeprefix("reelwell."), c["object"], c["title"], c["summary"], c["actor"]["type"]) for c in self.changes(query)]

    def take(self, project="Moss film", who=None, **kw):
        body = {"project": project, "host": "pc", "path": "/home/you/SECRETDIR/moss.mp4", "label": "First cut"} | kw
        return self.do("POST", "/takes/register", body, who)["take"]

    def rpc(self, method, params, who=None):
        r = (who or self.reader).post("/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                                      headers={"Accept": "application/json, text/event-stream"})
        return json.loads(r.text.split("data: ", 1)[1] if "data: " in r.text else r.text)["result"]

    def tool(self, tool, who=None, **args):
        return self.rpc("tools/call", {"name": tool, "arguments": args}, who)["content"][0]["text"]


@pytest.fixture
def w(tmp_path):
    return World(tmp_path / "data")


@pytest.fixture
def old(tmp_path, monkeypatch, was):
    """The library of 0.1.0, opened by this version, on the day it was made."""
    monkeypatch.setattr("reelwell.changes.time", SimpleNamespace(time=lambda: was["now"]))
    (tmp_path / "data").mkdir()
    shutil.copy(SAVED / "reelwell-0.1.0.db", tmp_path / "data" / "reelwell.sqlite")
    return World(tmp_path / "data", register=False)


def added(was, now, where=""):
    """Everything old must still be there and equal; gives the names of the fields that came along."""
    if isinstance(was, dict):
        assert isinstance(now, dict) and set(was) <= set(now), where
        return (set(now) - set(was)).union(*(added(was[k], now[k], f"{where}.{k}") for k in was))
    if isinstance(was, list):
        assert isinstance(now, list) and len(was) == len(now), where
        return set().union(*(added(a, b, f"{where}[{i}]") for i, (a, b) in enumerate(zip(was, now))))
    assert was == now, where
    return set()


# ---------------------------------------------------------------- older clients, older databases

def test_every_old_answer_is_still_there(old, was):
    for path, before in was["rest"].items():
        assert added(before, old.get(path, old.reader), path) <= NEW, path
    assert old.get("/activity") == was["rest"]["/activity"]
    with old.me:
        for name, args, before in was["mcp"]:
            assert old.tool(name, **args) == before, name
        now = {t["name"]: t["inputSchema"] for t in old.rpc("tools/list", {})["tools"]}
    assert set(now) - set(was["tools"]) == {"changes"}
    assert all(set(args) <= set(now[n]["properties"]) <= set(args) | {"from", "to", "by", "take"} for n, args in was["tools"].items())


def test_the_database_only_gains(old):
    def shape(path):
        with sqlite3.connect(path) as c:
            tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            return {t: {(r[1], r[2], r[3]) for r in c.execute(f"PRAGMA table_info({t})")} for t in tables}

    before, after = shape(SAVED / "reelwell-0.1.0.db"), shape(old.db.path)
    assert set(after) - set(before) <= {"notify_outbox", "sqlite_sequence"} and "notify_outbox" in after
    assert all(cols <= after[t] and not any(c[2] for c in after[t] - cols) for t, cols in before.items())


def test_changes_reads_the_old_log(old, was):
    i = was["ids"]
    rows = old.said()[::-1]
    p2, films = f"project:{i['p2']}", f"collection:{i['k']}"
    assert sorted(rows[3:7]) == sorted([                    # one call, made at the same moment
        ("project.created", p2, "Beach day", "New project", "agent"),
        ("take.created", f"take:{i['t3']}", "Beach day · Holiday", "New take", "agent"),
        ("collection.created", "", "Family", "New collection", "agent"),
        ("collection.updated", "", "Family", "Added Beach day", "agent")])
    assert rows[:3] + rows[7:12] == [
        ("project.created", "project:" + i["p1"], "Moss film", "New project", "me"),
        ("take.created", "take:" + i["t1"], "Moss film · First cut", "New take", "agent"),
        ("take.created", "take:" + i["t2"], "Moss film · v2", "New take", "me"),
        ("project.updated", "", "Moss, the film", "Edited", "me"),
        ("take.updated", "", "Rough cut", "Edited", "me"),
        ("take.deleted", "take:" + i["t2"], "v2", "Moved to the trash", "me"),
        ("take.restored", "", "v2", "Back from the trash", "me"),
        ("take.deleted", "take:" + i["t1"], "Rough cut", "Moved to the trash", "me")]
    assert sorted(rows[12:]) == sorted([
        ("collection.created", films, "Launch films", "New collection", "me"),
        ("collection.updated", "", "Launch films", "Added Moss, the film", "me"),
        ("collection.updated", "", "Films", "Edited", "agent"),
        ("collection.updated", "", "Films", "Added Beach day", "me"),
        ("collection.updated", "", "Films", "Took out Beach day", "me"),
        ("project.updated", "", "Beach day", "Now in 1 collection", "me"),
        ("project.updated", "", "Beach day", "Edited", "me"),
        ("project.created", "", "Scrap", "New project", "agent"),
        ("project.deleted", "", "Scrap", "Deleted with its takes", "me"),
        ("collection.deleted", "", "Family", "Deleted, its projects were kept", "me")])
    said = old.changes()
    assert "/home/you" not in json.dumps(said) and "/home/you" in json.dumps(old.get("/activity"))
    assert said[-1]["at"] == "2026-12-01T04:40:00+00:00" and said[-1]["actor"] == {"type": "me", "name": "Sam", "via": "web"}
    assert said[-2]["actor"] == {"type": "agent", "name": "", "via": "api"}


def test_what_an_older_version_wrote_in_between(old):
    uid = old.db.val("SELECT id FROM users")
    with old.db.tx() as c:
        c.execute("INSERT INTO activity(id,user_id,at,via,action,target,detail) VALUES('x',?,1796200000,'web','Added take','Moss · v9','pc:/home/you/m.mp4')", (uid,))
    assert old.changes("limit=1")[0]["title"] != "Moss · v9"
    again = World(old.app.state.settings.data, register=False)
    assert again.said("limit=1") == [("take.created", "", "Moss · v9", "New take", "me")]


# ---------------------------------------------------------------- ranges

def test_ranges_on_every_list(old, was):
    i = was["ids"]

    def ids(path):
        return [x["id"] for x in old.get(path)[path[1:].split("?")[0]]]
    assert ids("/projects?from=2026-12-01T05:00") == [i["p2"]] and ids("/projects?to=2026-12-01T05:00") == [i["p1"]]
    assert ids("/projects?by=updated&from=2026-12-01T06:00") == [i["p2"]] and ids("/projects?from=2026-12-02") == []
    assert ids("/projects?q=moss&from=2026-12-01") == [i["p1"]] and ids("/projects?q=moss&from=2026-12-01T05:00") == []
    assert ids("/collections?from=2026-12-01") == [i["k"]] and ids("/collections?to=2026-11-30") == []
    assert ids("/takes") == [i["t3"], i["t2"]] and ids("/takes?project=beach-day") == [i["t3"]]
    assert ids("/takes?to=2026-12-01T05:05") == [i["t2"]] and ids("/takes?by=updated&from=2026-12-02") == []
    assert len(old.get("/activity?from=2026-12-01T07:00&to=2026-12-01T07:10")["activity"]) == 2
    for path in ("/projects", "/collections", "/takes", "/changes", "/activity"):
        r = old.get(path + "?from=someday", status=400)["error"]
        assert r["code"] == "invalid" and "last 7 days" in r["message"], path
    old.get("/takes?by=price", status=400)


def test_filters_and_pages(old):
    assert len(old.changes("kinds=take.created")) == 3 == len(old.changes("kinds=reelwell.take.created"))
    assert {c["kind"] for c in old.changes("kinds=take.deleted,project.deleted")} == {"reelwell.take.deleted", "reelwell.project.deleted"}
    assert old.changes("kinds=tak") == [] and len(old.changes("actor=agent")) == 7
    assert len(old.changes("from=2026-12-01T05:20&to=2026-12-01T05:40")) == 3
    seen, cursor = [], ""
    while cursor is not None:                               # four lines of the log share a moment
        page = old.get(f"/changes?limit=3&cursor={cursor}")
        seen += page["changes"]
        cursor = page["next_cursor"]
    assert seen == old.changes() and len(seen) == 22
    old.get("/changes?cursor=nope", status=400)


def test_today_follows_the_zone(tmp_path, old):
    w = World(old.app.state.settings.data, register=False, tz="Pacific/Auckland")
    assert w.changes("limit=1")[0]["at"] == "2026-12-01T20:20:00+13:00"
    assert w.changes("from=2026-12-01&to=2026-12-01") and not w.changes("to=2026-11-30")


# ---------------------------------------------------------------- new changes

def test_what_was_done_with_names_and_never_a_path(w):
    a = w.take(who=w.agent, collection="Launch films")
    p, k = a["project_id"], w.get("/collections")["collections"][0]["id"]
    b = w.take(label="", collection="Launch films")
    w.do("PATCH", f"/takes/{a['id']}", {"starred": True})
    w.do("PATCH", f"/takes/{a['id']}", {"label": "Rough cut", "notes": "Slower"})
    w.do("PATCH", f"/takes/{a['id']}", {"project_id": w.do("POST", "/projects", {"title": "Scrap"})["project"]["id"]})
    w.do("DELETE", f"/takes/{b['id']}")
    w.do("POST", f"/takes/{b['id']}/restore")
    w.do("PATCH", f"/projects/{p}", {"title": "Moss", "collections": []})
    w.do("PATCH", f"/projects/{p}", {"description": "In a tray", "tags": ["moss"]})
    w.do("PATCH", f"/collections/{k}", {"projects": [p, "scrap"]})
    w.do("DELETE", f"/projects/{p}")
    w.do("DELETE", f"/collections/{k}")
    proj, take, second, coll = f"project:{p}", f"take:{a['id']}", f"take:{b['id']}", f"collection:{k}"
    assert w.said()[::-1] == [
        ("project.created", proj, "Moss film", "New project", "agent"),
        ("take.created", take, "Moss film · First cut", "New take, version 1", "agent"),
        ("collection.created", coll, "Launch films", "New collection", "agent"),
        ("collection.updated", coll, "Launch films", "Added Moss film", "agent"),
        ("take.created", second, "Moss film · v2", "New take, version 2", "me"),
        ("take.updated", take, "Moss film · First cut", "Starred", "me"),
        ("take.updated", take, "Moss film · Rough cut", "Renamed, was First cut", "me"),
        ("project.created", w.said("kinds=project.created&limit=1")[0][1], "Scrap", "New project", "me"),
        ("take.updated", take, "Scrap · Rough cut", "Moved, was in Moss film", "me"),
        ("take.deleted", second, "Moss film · v2", "Moved to the trash", "me"),
        ("take.restored", second, "Moss film · v2", "Back from the trash", "me"),
        ("project.updated", proj, "Moss film", "Now in 0 collections", "me"),
        ("project.updated", proj, "Moss", "Renamed, was Moss film", "me"),
        ("project.updated", proj, "Moss", "Changed the description and tags", "me"),
        ("collection.updated", coll, "Launch films", "Now 2 projects", "me"),
        ("project.deleted", proj, "Moss", "Deleted with 1 take", "me"),
        ("collection.deleted", coll, "Launch films", "Deleted, its projects were kept", "me")]
    assert "SECRETDIR" not in json.dumps(w.changes()) and "SECRETDIR" in json.dumps(w.get("/activity"))
    assert w.changes()[-1]["actor"] == {"type": "agent", "name": "claude-code", "via": "api"}


def test_an_edit_that_changes_nothing_is_only_in_the_old_list(w):
    t = w.take(collection="Launch films")
    before = w.changes()
    with w.db.tx() as c:
        c.execute("UPDATE takes SET updated=1000")
    w.do("PATCH", f"/takes/{t['id']}", {"label": "First cut", "starred": False})
    w.do("POST", f"/takes/{t['id']}/restore")
    w.do("PATCH", "/projects/moss-film", {"title": "Moss film", "pinned": False, "collections": ["Launch films"]})
    w.do("PATCH", "/collections/launch-films", {"title": "Launch films", "projects": ["Moss film"]})
    w.do("POST", "/collections/launch-films/projects", {"projects": ["Moss film"]})
    assert w.changes() == before and len(w.get("/activity")["activity"]) == len(before) + 6
    assert w.get(f"/takes/{t['id']}")["take"]["updated_at"] == "1970-01-01T00:16:40+00:00"
    w.take(collection="Launch films")                       # the same file again is a new version, as it always was
    assert [s for _, _, _, s, _ in w.said()][:-len(before)] == ["New take, version 2"]


def test_deleted_for_good_stays_known_for_30_days(w):
    w.do("POST", "/projects", {"title": "Scrap"})
    w.do("DELETE", "/projects/scrap")
    assert w.said("limit=1")[0][:3:2] == ("project.deleted", "Scrap")
    with w.db.tx() as c:
        c.execute("UPDATE activity SET at=at-?", (31 * DAY,))
    assert w.said("kinds=project.deleted") == [] and len(w.changes()) == 1


def test_each_account_sees_its_own(tmp_path):
    w = World(tmp_path / "data", registration="open")
    w.take()
    w.app.state.auth.register("other@example.com", "correct-horse", "Kim")
    kim = w.client("other@example.com", "session", "Web browser")
    assert w.changes(who=kim) == [] == w.get("/takes", who=kim)["takes"]
    w.do("POST", "/projects", {"title": "Theirs"}, kim)
    theirs = w.changes(who=kim)
    assert [c["actor"]["name"] for c in theirs] == ["Kim"] and "Theirs" not in json.dumps(w.changes())
    w.get(f"/changes?cursor={theirs[0]['id']}", status=400)
    assert TestClient(w.app).get(API + "/changes").status_code == 401


def test_a_registration_is_all_or_nothing(w, monkeypatch):
    def broken(*a, **kw):
        raise RuntimeError
    monkeypatch.setattr(w.app.state.store, "add_to_collection", broken)
    with pytest.raises(RuntimeError):
        w.take(collection="Launch films")
    assert w.get("/projects")["projects"] == [] == w.changes() == w.get("/activity")["activity"]
    monkeypatch.undo()
    w.take()
    assert len(w.changes()) == 2


def test_over_mcp_the_argument_is_called_from(w):
    t = w.take(collection="Launch films")
    with w.me:
        schema = {x["name"]: x["inputSchema"]["properties"] for x in w.rpc("tools/list", {})["tools"]}
        assert not any("from_" in p for p in schema.values())
        assert all({"from", "to", "by"} <= set(schema[n]) for n in ("list_projects", "list_collections", "list_takes"))
        got = json.loads(w.tool("changes", **{"from": "today", "kinds": ["take"]}))
        assert [c["object"] for c in got["changes"]] == [f"take:{t['id']}"] and got["next_cursor"] is None
        for tool in ("list_projects", "list_collections", "list_takes"):
            assert f"made {t['created_at'][:10]}" in w.tool(tool, **{"from": "today"})
            assert "from that time" in w.tool(tool, **{"from": "yesterday"})
        assert "First cut" in w.tool("list_takes") and "First cut" in w.tool("list_takes", take=t["id"])
        assert w.tool("list_takes", take="nope") == "No such take."
        assert "last 7 days" in w.tool("changes", **{"from": "whenever"})
        w.tool("register_video", w.agent, project="Beach", path="/home/you/b.mp4")
        assert json.loads(w.tool("changes", limit=1))["changes"][0]["actor"] == {"type": "agent", "name": "claude-code", "via": "mcp"}
        said = w.rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
        assert "call `changes` with a time range such as `yesterday` or `last 7 days`." in said["instructions"]


# ---------------------------------------------------------------- alerts

class Pingdesk:
    def __init__(self):
        self.got = got = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                alerts = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["alerts"]
                got.extend(alerts)
                body = json.dumps({"accepted": [{"key": a["key"], "id": 1, "folded": False} for a in alerts], "rejected": []}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def desk():
    d = Pingdesk()
    yield d
    d.server.shutdown()


def test_one_action_is_one_alert_for_information(tmp_path, desk):
    w = World(tmp_path / "data", registration="open", notify_url=desk.url, notify_key="k")

    def sent():
        w.app.state.store.notifier.flush_once()
        got, desk.got[:] = list(desk.got), []
        assert all(a["needs"] == "info" for a in got) and "SECRETDIR" not in json.dumps(got)
        return got
    t = w.take(who=w.agent, collection="Launch films")          # four lines of the log
    (a,) = sent()
    assert (a["kind"], a["object"], a["summary"]) == ("reelwell.take.created", f"take:{t['id']}", "Moss film · First cut: New take, version 1")
    assert a["actor"] == {"type": "agent", "name": "claude-code", "via": "api"}
    w.do("POST", "/collections", {"title": "Films", "projects": ["Moss film"]})
    w.do("PATCH", "/projects/moss-film", {"title": "Moss", "collections": ["Films", "Launch films"]})
    w.do("PATCH", "/projects/moss-film", {"title": "Moss"})             # nothing new
    fetches = [a["fetch"]] + [x["fetch"] for x in sent()]
    assert fetches[1:] == [{"tool": "list_projects", "arguments": {"collection": w.get("/collections/films")["collection"]["id"]}},
                           {"tool": "list_takes", "arguments": {"project": t["project_id"]}}]
    with w.me:
        assert ["First cut" in w.tool(f["tool"], **f["arguments"]) for f in fetches] == [True, False, True]
        assert "Moss" in w.tool("list_projects", **fetches[1]["arguments"])
    w.app.state.auth.register("other@example.com", "correct-horse", "Kim")
    w.do("POST", "/projects", {"title": "Theirs"}, w.client("other@example.com", "session", "Web"))
    assert sent() == []


def test_no_alert_without_settings(w):
    w.take()
    assert w.db.val("SELECT COUNT(*) FROM notify_outbox") == 0


def test_an_upload_says_nothing_about_where_it_went(w, tmp_path, monkeypatch):
    monkeypatch.setattr(media, "probe_video", lambda p: dict(duration=1.0, width=1, height=1, fps=1.0, size=1, codec="h264"))
    monkeypatch.setattr(media, "make_poster", lambda *a, **kw: False)
    r = w.me.post(API + "/takes/upload", data={"project": "Uploads"}, files={"file": ("holiday.mp4", b"x", "video/mp4")})
    assert r.status_code == 200, r.text
    assert w.changes("limit=1")[0]["title"] == "Uploads · holiday" and "media/" not in json.dumps(w.changes())
