"""Scrypt password auth, rws_ web sessions (30d sliding), and rwk_ API keys."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from typing import Any

from .db import DB, Conflict, Forbidden, Invalid, Unauthorized, now

COOKIE = "reelwell_session"


def _hash_pw(pw: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def _check_pw(pw: str, stored: str) -> bool:
    try:
        alg, sh, dh = stored.split("$")
        if alg != "scrypt":
            return False
        dk = hashlib.scrypt(pw.encode("utf-8"), salt=bytes.fromhex(sh), n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(dk.hex(), dh)
    except Exception:
        return False


def _hash_tok(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class Auth:
    def __init__(self, db: DB, *, registration: str = "closed", session_days: int = 30):
        self.db = db
        self.registration = registration
        self.session_days = session_days

    def has_owner(self) -> bool:
        return bool(self.db.val("SELECT COUNT(*) FROM users", (), 0))

    def find_user(self, email: str) -> dict[str, Any] | None:
        return self.db.one("SELECT * FROM users WHERE lower(email)=lower(?)", (email.strip(),))

    def register(self, email: str, password: str, name: str = "") -> dict[str, Any]:
        email = email.strip().lower()
        if not email or "@" not in email:
            raise Invalid("Enter a valid email address.")
        if len(password) < 6:
            raise Invalid("Password must be at least 6 characters.")
        first = not self.has_owner()
        if not first and self.registration != "open":
            raise Forbidden("Registration is closed on this server.")
        if self.find_user(email):
            raise Conflict("An account with that email already exists.")
        uid = uuid.uuid4().hex[:12]
        role = "owner" if first else "member"
        display = name.strip() or email.split("@")[0].title()
        t = now()
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO users(id, email, name, password, role, created, last_login) VALUES(?,?,?,?,?,?,?)",
                (uid, email, display, _hash_pw(password), role, t, t),
            )
        return self.public_user(self.db.one("SELECT * FROM users WHERE id=?", (uid,)) or {})

    def login(self, email: str, password: str) -> tuple[dict[str, Any], str]:
        u = self.find_user(email)
        if not u or not _check_pw(password, u["password"]):
            raise Unauthorized("Wrong email or password.")
        raw, _ = self.issue(u["id"], "session", "Web browser", "full")
        with self.db.tx() as c:
            c.execute("UPDATE users SET last_login=? WHERE id=?", (now(), u["id"]))
        return self.public_user(u), raw

    def issue(self, user_id: str, kind: str, name: str, scope: str = "full") -> tuple[str, dict[str, Any]]:
        prefix = "rws_" if kind == "session" else "rwk_"
        raw = prefix + secrets.token_urlsafe(32)
        tid = uuid.uuid4().hex[:12]
        t = now()
        exp = t + self.session_days * 86400 if kind == "session" else None
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO tokens(id, user_id, kind, name, prefix, hash, scope, created, last_used, expires) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (tid, user_id, kind, name.strip() or kind, raw[:10], _hash_tok(raw), scope, t, t, exp),
            )
        tok = self.db.one("SELECT id, kind, name, prefix, scope, created, last_used, expires FROM tokens WHERE id=?", (tid,)) or {}
        return raw, tok

    def check(self, raw: str | None) -> tuple[dict[str, Any], dict[str, Any]] | None:
        if not raw:
            return None
        tok = self.db.one("SELECT * FROM tokens WHERE hash=?", (_hash_tok(raw),))
        if not tok:
            return None
        t = now()
        if tok["expires"] and tok["expires"] < t:
            return None
        u = self.db.one("SELECT * FROM users WHERE id=?", (tok["user_id"],))
        if not u:
            return None
        new_exp = t + self.session_days * 86400 if tok["kind"] == "session" else tok["expires"]
        with self.db.tx() as c:
            c.execute("UPDATE tokens SET last_used=?, expires=? WHERE id=?", (t, new_exp, tok["id"]))
        return self.public_user(u), tok

    def list_keys(self, user_id: str) -> list[dict[str, Any]]:
        return self.db.q(
            "SELECT id, name, prefix, scope, created, last_used FROM tokens WHERE user_id=? AND kind='key' ORDER BY created DESC",
            (user_id,),
        )

    def revoke(self, user_id: str, token_id: str) -> None:
        with self.db.tx() as c:
            c.execute("DELETE FROM tokens WHERE id=? AND user_id=?", (token_id, user_id))

    def logout(self, raw: str | None) -> None:
        if raw:
            with self.db.tx() as c:
                c.execute("DELETE FROM tokens WHERE hash=?", (_hash_tok(raw),))

    def public_user(self, u: dict[str, Any]) -> dict[str, Any]:
        return {k: u.get(k) for k in ("id", "email", "name", "role", "created")}
