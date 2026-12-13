"""Auth routes: status, register, login, logout, me, API keys."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from .auth import COOKIE
from .deps import require_auth, require_user

router = APIRouter(prefix="/api/v1")


class AuthIn(BaseModel):
    email: str
    password: str
    name: str = ""


class KeyIn(BaseModel):
    name: str
    scope: str = "full"


@router.get("/auth/status")
def auth_status(request: Request) -> dict[str, Any]:
    a = request.app.state.auth
    return {"has_owner": a.has_owner(), "registration": a.registration}


@router.post("/auth/register")
def register(body: AuthIn, request: Request, response: Response) -> dict[str, Any]:
    a = request.app.state.auth
    u = a.register(body.email, body.password, body.name)
    raw, _ = a.issue(u["id"], "session", "Web browser", "full")
    response.set_cookie(COOKIE, raw, httponly=True, samesite="lax", max_age=a.session_days * 86400)
    return {"user": u}


@router.post("/auth/login")
def login(body: AuthIn, request: Request, response: Response) -> dict[str, Any]:
    a = request.app.state.auth
    u, raw = a.login(body.email, body.password)
    response.set_cookie(COOKIE, raw, httponly=True, samesite="lax", max_age=a.session_days * 86400)
    return {"user": u}


@router.post("/auth/logout")
def logout(request: Request, response: Response) -> dict[str, Any]:
    request.app.state.auth.logout(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def me(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return {"user": user}


@router.get("/keys")
def list_keys(request: Request, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return {"keys": request.app.state.auth.list_keys(user["id"])}


@router.post("/keys")
def create_key(body: KeyIn, request: Request, auth: tuple[dict[str, Any], dict[str, Any]] = Depends(require_auth)) -> dict[str, Any]:
    user, _ = auth
    scope = "read" if body.scope == "read" else "full"
    raw, tok = request.app.state.auth.issue(user["id"], "key", body.name, scope)
    return {"key": raw, "token": tok}


@router.delete("/keys/{token_id}")
def delete_key(token_id: str, request: Request, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    request.app.state.auth.revoke(user["id"], token_id)
    return {"ok": True}
