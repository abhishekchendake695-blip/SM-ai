"""FastAPI application entrypoint."""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import api_router
from app.core import settings
from app.db import Base, engine
from app.models import *  # noqa: F401,F403 - registers all models
from app.vision import backend_name

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s :: %(message)s")
log = logging.getLogger("smartattend")

app = FastAPI(
    title=f"{settings.app_name} API",
    version=settings.app_version,
    description=(
        "AI-powered attendance management platform: JWT auth with role-based access control, "
        "face recognition, attendance workflow with audit trail, ML training and evaluation, "
        "analytics and report exports."
    ),
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(p) for p in first.get("loc", []) if p not in ("body", "query", "path"))
    message = first.get("msg", "Invalid request")
    errors = [
        {
            "loc": [str(p) for p in err.get("loc", [])],
            "msg": str(err.get("msg", "")),
            "type": str(err.get("type", "")),
        }
        for err in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": f"{loc}: {message}" if loc else message, "errors": errors})


@app.on_event("startup")
def on_startup() -> None:
    settings.ensure_dirs()
    Base.metadata.create_all(bind=engine)
    log.info("Database ready at %s", settings.database_url)

    # Zero-config first run: make sure an administrator account exists.
    from app.seed import bootstrap_admin
    from app.db import SessionLocal
    from app.models import User

    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            admin = bootstrap_admin(db)
            log.info("Bootstrapped administrator account: %s", admin.email)
        else:
            log.info("Administrator accounts present; skipping bootstrap")
    except Exception as exc:  # noqa: BLE001 - never block startup on bootstrap
        log.warning("Admin bootstrap skipped: %s", exc)
    finally:
        db.close()

    log.info("Face embedding backend: %s", backend_name())


@app.get("/api/health", tags=["system"])
def health() -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "embedding_backend": backend_name(),
    }


app.include_router(api_router, prefix=settings.api_prefix)

# Serve the built React app when it is present (single-origin deployment).
class SPAStaticFiles(StaticFiles):
    """Static files with a history-API fallback so client routes survive a refresh."""

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except Exception:
            return await super().get_response("index.html", scope)


_frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _frontend_dist.is_dir():
    app.mount("/", SPAStaticFiles(directory=str(_frontend_dist), html=True), name="frontend")
    log.info("Serving built frontend from %s", _frontend_dist)
