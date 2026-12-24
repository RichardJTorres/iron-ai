"""FastAPI application factory for Iron AI."""

from contextlib import asynccontextmanager

import sqlalchemy as sa
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import db
from ..config import DEFAULT_MODE, UPLOADS_DIR, VALID_MODES, WEB_DIST_DIR, get_settings
from ..modes import MODES
from .conversations import recover_interrupted_turns
from .deps import init_backend
from .login import LoginMiddleware, router as login_router
from .routers import (
    analytics,
    chat,
    history,
    memories,
    profile,
    readiness,
    routines,
    settings,
    status,
    sync,
    usage,
    workouts,
)
from .security import CrossSiteGuard


@asynccontextmanager
async def lifespan(app: FastAPI):
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    saved_mode = db.get_setting("mode", DEFAULT_MODE)
    if saved_mode not in VALID_MODES:
        saved_mode = DEFAULT_MODE
    saved_provider = db.get_setting("provider", get_settings().provider)
    init_backend(app, mode=saved_mode, provider=saved_provider)
    recover_interrupted_turns()
    yield


_docs = get_settings().api_docs
app = FastAPI(
    title="Iron AI",
    lifespan=lifespan,
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)

_cors_origins = get_settings().cors_origin_list
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
app.add_middleware(LoginMiddleware)
app.add_middleware(CrossSiteGuard)

app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR), check_dir=False), name="uploads")

app.include_router(login_router, prefix="/api")
app.include_router(settings.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(workouts.router, prefix="/api")
app.include_router(routines.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(memories.router, prefix="/api")
app.include_router(profile.router, prefix="/api")
app.include_router(sync.router, prefix="/api")
app.include_router(history.router, prefix="/api")
app.include_router(readiness.router, prefix="/api")
app.include_router(status.router, prefix="/api")
app.include_router(usage.router, prefix="/api")


@app.get("/api/modes")
def get_modes():
    return {
        name: {
            "activity_label": cfg.activity_label,
            "hidden_tabs": [],
        }
        for name, cfg in MODES.items()
    }


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health():
    try:
        with db.get_engine().connect() as conn:
            conn.execute(sa.text("SELECT 1"))
    except Exception as exc:
        return JSONResponse(
            status_code=503, content={"status": "error", "detail": type(exc).__name__}
        )
    return {"status": "ok"}


if WEB_DIST_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(WEB_DIST_DIR), html=True), name="web")
