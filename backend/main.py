"""FastAPI application entrypoint.

Run with:
    uvicorn backend.main:app --reload --port 8000

Fixes (v2):
- Structured error handler for unhandled exceptions
- Startup event validates critical dependencies
"""
from __future__ import annotations

import logging
import os
import sys

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.routers import ats, health, resume, salary  # noqa: E402
from config import InvalidConfigurationError, get_settings, validate_startup  # noqa: E402

settings = get_settings()

app = FastAPI(
    title=settings.app.title,
    description="Resume ATS scoring, salary prediction, and resume upload API.",
    version=settings.app.version,
)

# allow_credentials must stay False alongside a wildcard origin: the
# Fetch/CORS spec forbids `Access-Control-Allow-Origin: *` together with
# `Access-Control-Allow-Credentials: true`, and no client here uses
# cookie/credentialed requests (auth is via the X-API-Key header, which
# does not require CORS "credentials" mode).
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors.allow_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(resume.router)
app.include_router(ats.router)
app.include_router(salary.router)

logger = logging.getLogger("backend.main")

# Matches the pattern established in backend/auth.py: a dedicated,
# timestamped handler so server-side error logs are traceable, since the
# rest of this codebase otherwise relies on plain print(). Guarded by
# `if not logger.handlers` so re-importing this module (tests, autoreload)
# never registers duplicate handlers.
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler for any exception not already handled by a
    router's own try/except (see TD-ERR-02 in the debt register for the
    separate, not-yet-fixed router-level leaks — this handler only
    covers truly unhandled exceptions).

    The client-facing response is intentionally generic: it never
    includes the exception type, message, traceback, or any other
    implementation detail (file paths, variable values, secrets that
    happened to be in scope, etc.) — see TD-ERR-01. Full detail,
    including a traceback, IS preserved server-side via
    logger.exception(), which is the "useful server-side logging" half
    of this fix; only the HTTP response body is scrubbed.
    """
    logger.exception("Unhandled exception for %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error."},
    )


@app.on_event("startup")
async def startup_event() -> None:
    """Validate configuration, then pre-warm the salary model singleton."""
    report = validate_startup(settings)
    print(f"[startup] {report.format()}")
    if report.has_errors():
        raise InvalidConfigurationError([f"{i.field}: {i.message}" for i in report.errors()])

    try:
        from models.salary_model import get_model
        m = get_model()
        status = "lightgbm" if m.is_trained else "heuristic_fallback"
        print(f"[startup] salary model ready ({status})")
    except Exception as exc:
        print(f"[startup] WARNING: salary model failed to load: {exc}")


@app.get("/")
def root() -> dict:
    return {
        "message": "AI Career Copilot API v1.1.0",
        "docs": "/docs",
        "health": "/health",
    }
