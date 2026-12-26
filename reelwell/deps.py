"""FastAPI auth dependencies."""
from __future__ import annotations

from typing import Any

from fastapi import Request

from .auth import COOKIE
from .changes import Caller
from .db import Forbidden, Unauthorized


def _bearer(r: Request) -> str | None:
    h = r.headers.get("authorization", "")
    return h[7:].strip() if h.lower().startswith("bearer ") else None


def require_auth(r: Request) -> tuple[dict[str, Any], dict[str, Any]]:
    raw = _bearer(r) or r.cookies.get(COOKIE) or r.query_params.get("token")
    got = r.app.state.auth.check(raw)
    if not got:
        raise Unauthorized("Sign in first.")
    return got


def require_user(r: Request) -> dict[str, Any]:
    return require_auth(r)[0]


def require_writer(r: Request) -> tuple[dict[str, Any], str]:
    user, tok = require_auth(r)
    if tok["scope"] != "full":
        raise Forbidden("This API key is read-only.")
    return user, Caller("api", tok["name"]) if tok["kind"] == "key" else Caller("web")
