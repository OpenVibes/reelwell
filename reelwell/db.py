"""SQLite storage in WAL mode: users, tokens, projects, takes (versions), collections, activity."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .notify import init_outbox

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL DEFAULT '',
  password TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'member',
  created REAL NOT NULL,
  last_login REAL
);

CREATE TABLE IF NOT EXISTS tokens(
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,             -- session | key
  name TEXT NOT NULL DEFAULT '',
  prefix TEXT NOT NULL,
  hash TEXT UNIQUE NOT NULL,
  scope TEXT NOT NULL DEFAULT 'full',  -- full | read
  created REAL NOT NULL,
  last_used REAL,
  expires REAL
);
CREATE INDEX IF NOT EXISTS tokens_user ON tokens(user_id);

CREATE TABLE IF NOT EXISTS projects(
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  slug TEXT NOT NULL,
  title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  tags TEXT NOT NULL DEFAULT '[]',
  pinned INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL,
  updated REAL NOT NULL,
  UNIQUE(user_id, slug)
);
CREATE INDEX IF NOT EXISTS projects_user ON projects(user_id, updated DESC);

CREATE TABLE IF NOT EXISTS takes(
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  version_num INTEGER NOT NULL DEFAULT 1,
  label TEXT NOT NULL DEFAULT '',
  host TEXT NOT NULL DEFAULT 'pc',         -- pc | mac | server
  path TEXT NOT NULL DEFAULT '',           -- original path on host (never duplicated)
  stored_file TEXT NOT NULL DEFAULT '',    -- relative path inside /data for uploaded/rendered takes
  poster_file TEXT NOT NULL DEFAULT '',    -- relative path inside /data/posters
  duration REAL NOT NULL DEFAULT 0,
  width INTEGER NOT NULL DEFAULT 0,
  height INTEGER NOT NULL DEFAULT 0,
  fps REAL NOT NULL DEFAULT 0,
  size INTEGER NOT NULL DEFAULT 0,
  codec TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  source_tool TEXT NOT NULL DEFAULT '',    -- remotion | ffmpeg | reelwell-editor | cap | etc.
  parent_take_id TEXT,
  edit_spec TEXT,                          -- JSON non-destructive timeline spec
  starred INTEGER NOT NULL DEFAULT 0,
  via TEXT NOT NULL DEFAULT 'web',
  created REAL NOT NULL,
  trashed REAL
);
CREATE INDEX IF NOT EXISTS takes_proj ON takes(project_id, version_num DESC);
CREATE INDEX IF NOT EXISTS takes_user ON takes(user_id, created DESC);

-- Collections group projects by theme (launch films, Blender, family…). A project can be in several.
CREATE TABLE IF NOT EXISTS collections(
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  slug TEXT NOT NULL,
  title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,
  updated REAL NOT NULL,
  UNIQUE(user_id, slug)
);
CREATE INDEX IF NOT EXISTS collections_user ON collections(user_id, updated DESC);

CREATE TABLE IF NOT EXISTS collection_items(
  collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
  project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  added REAL NOT NULL,
  PRIMARY KEY(collection_id, project_id)
);
CREATE INDEX IF NOT EXISTS collection_items_proj ON collection_items(project_id);

CREATE TABLE IF NOT EXISTS activity(
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  at REAL NOT NULL,
  via TEXT NOT NULL DEFAULT 'web',
  action TEXT NOT NULL,
  target TEXT NOT NULL DEFAULT '',
  detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS activity_at ON activity(at DESC);
"""

# Columns that came after 0.1.0. All of them may be empty, so an older version can still open the database.
ADDED = {"takes": ("updated REAL",), "activity": ("kind TEXT", "object TEXT", "title TEXT", "summary TEXT", "who TEXT")}


class ReelwellError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str = ""):
        super().__init__(message)
        self.message = message


class Invalid(ReelwellError):
    status, code = 400, "invalid"


class Unauthorized(ReelwellError):
    status, code = 401, "unauthorized"


class Forbidden(ReelwellError):
    status, code = 403, "forbidden"


class NotFound(ReelwellError):
    status, code = 404, "not_found"


class Conflict(ReelwellError):
    status, code = 409, "conflict"


class TooLarge(ReelwellError):
    status, code = 413, "too_large"


def now() -> float:
    return time.time()


def jload(v: Any, default: Any = None) -> Any:
    if not v:
        return default
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return default


class DB:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        with self.tx() as c:
            c.executescript(SCHEMA)
            for table, columns in ADDED.items():
                have = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
                for column in columns:
                    if column.split()[0] not in have:
                        c.execute(f"ALTER TABLE {table} ADD COLUMN {column}")
            init_outbox(c)

    def _conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA busy_timeout=15000")
            self._local.conn = c
        return c

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """A transaction. One inside another joins it: the outermost saves everything, or nothing."""
        c = self._conn()
        inside = getattr(self._local, "depth", 0)
        self._local.depth = inside + 1
        try:
            yield c
            if not inside:
                c.commit()
        except BaseException:
            if not inside:
                c.rollback()
            raise
        finally:
            self._local.depth = inside

    def q(self, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        return [dict(r) for r in self._conn().execute(sql, args).fetchall()]

    def one(self, sql: str, args: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        r = self._conn().execute(sql, args).fetchone()
        return dict(r) if r else None

    def val(self, sql: str, args: tuple[Any, ...] = (), default: Any = None) -> Any:
        r = self._conn().execute(sql, args).fetchone()
        return r[0] if r and r[0] is not None else default
