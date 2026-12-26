"""FastAPI application wiring REST API, /mcp, and static web UI."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .auth import Auth
from .config import Settings
from .db import DB, ReelwellError
from .mcp_tools import create_mcp
from .notify import Notifier
from .routes_auth import router as auth_router
from .routes_reelwell import router as reelwell_router
from .store import Store
from .timewords import BadTime

WEB = Path(__file__).parent / "web"


def create_app(settings: Settings | None = None) -> FastAPI:
    st = settings or Settings.from_env()
    db = DB(st.data / "reelwell.sqlite")
    auth = Auth(db, registration=st.registration, session_days=st.session_days)
    store = Store(db, st.data, host_prefix=st.host_prefix, host_mount=st.host_mount, tz=st.tz,
                  notifier=Notifier("reelwell", db.path, st.notify_url, st.notify_key, st.tz))

    mcp_holder: dict = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.notifier.start()
        async with mcp_holder["mcp"].session_manager.run():
            yield
        await asyncio.to_thread(store.notifier.stop)

    app = FastAPI(title="Reelwell", version=__version__, docs_url="/api/docs", redoc_url=None, lifespan=lifespan)
    app.state.settings = st
    app.state.db = db
    app.state.auth = auth
    app.state.store = store

    @app.exception_handler(ReelwellError)
    async def _err(_: Request, exc: ReelwellError):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    @app.exception_handler(BadTime)
    async def _bad_time(_: Request, exc: BadTime):
        return JSONResponse({"error": {"code": "invalid", "message": str(exc)}}, status_code=400)

    app.include_router(auth_router)
    app.include_router(reelwell_router)

    mcp, mcp_asgi = create_mcp(app)
    mcp_holder["mcp"] = mcp
    app.mount("/mcp", mcp_asgi)

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/app/")

    if WEB.is_dir():
        app.mount("/app", StaticFiles(directory=str(WEB), html=True), name="web")

    return app
