"""API key authentication module.

Exposes a single FastAPI dependency, `verify_api_key`, used by protected
routers. All auth logic is isolated here so it can be swapped for
JWT/OAuth2 later WITHOUT changing router signatures or business logic —
routers only ever import and depend on `verify_api_key`, never on how it
validates a caller.

Migration path (API Key -> JWT/OAuth2):
    When per-user identity, token expiry, or scopes are needed, replace the
    body of `verify_api_key` (or add a parallel `get_current_principal`
    dependency returning a claims object instead of `None`) with token
    validation, e.g. `fastapi.security.OAuth2PasswordBearer` + a JWT
    decode/verify step. Because every router depends on the dependency
    CALLABLE via `Depends(verify_api_key)`, not on its internals, no
    router file needs to change when the validation strategy changes.
    A future user/client table (planned alongside the Postgres-backed
    build) would slot in here without touching `resume.py`, `ats.py`, or
    `salary.py`.

Configuration (Story 2a: sourced via config.get_settings(), never
os.getenv() directly — see config/README.md):
    API_KEY - env var holding the shared secret. Never hardcoded.
              If unset, authentication is disabled and a warning is
              surfaced by config.validate_startup() at application
              startup, so local/dev runs stay frictionless. Set API_KEY
              before any public or staging deployment.

Header:
    Clients send:  X-API-Key: <key>

Failure behavior:
    Missing header and wrong key both return the SAME generic 401 message
    (no oracle distinguishing the two failure modes). Constant-time
    comparison (secrets.compare_digest) prevents timing side-channels on
    key guessing. The submitted key value is never logged.
"""
from __future__ import annotations

import logging
import secrets
from typing import Optional

from fastapi import Header, HTTPException, Request, status

from config import get_settings

logger = logging.getLogger("backend.auth")

# Attach a dedicated handler with an explicit timestamp so auth events are
# traceable (path, method, client IP, when) even though the rest of this
# codebase relies on plain print() and has no app-wide logging config.
# Guarded by `if not logger.handlers` so re-importing this module (e.g. in
# tests or an autoreloading dev server) never registers duplicate handlers.
# propagate=False keeps these lines from also being duplicated by the root
# logger if the app later adds its own basicConfig().
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

_HEADER_NAME = "X-API-Key"
_UNAUTHORIZED_DETAIL = "Missing or invalid API key."


async def verify_api_key(
    request: Request,
    x_api_key: Optional[str] = Header(default=None, alias=_HEADER_NAME),
) -> None:
    """FastAPI dependency that validates the X-API-Key header.

    No-op (auth disabled) when API_KEY is not configured, to keep local
    development frictionless. Raises HTTP 401 on a missing or incorrect
    key whenever API_KEY is configured. Intended usage in a router:

        @router.post("/predict")
        def predict(request: SalaryPredictRequest,
                     _: None = Depends(verify_api_key)) -> SalaryPredictResponse:
            ...

    Note (Story 2a): the expected key now comes from the cached
    `config.get_settings()` singleton rather than a fresh `os.getenv()`
    call on every request. In practice this makes no difference — the
    process reads its environment once at startup either way — except
    that changing `API_KEY` in the environment of an already-running
    process (without restarting it) is no longer picked up, whereas the
    Story 1 implementation would have picked it up on the next request.
    This is an intentional, documented trade-off of introducing the
    settings singleton (see config/loader.py), not an oversight.
    """
    expected = get_settings().auth.api_key

    if expected is None:
        # Auth intentionally disabled for this deployment; already
        # surfaced by config.validate_startup() at application startup.
        return

    client_host = request.client.host if request.client else "unknown"

    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        logger.warning(
            "Authentication failed for %s %s from %s",
            request.method,
            request.url.path,
            client_host,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=_UNAUTHORIZED_DETAIL,
        )

    logger.debug(
        "Authentication succeeded for %s %s from %s",
        request.method,
        request.url.path,
        client_host,
    )
