"""Configuration factory and singleton caching.

`get_settings()` is the one function business modules call. It returns an
object satisfying `config.base.AppSettings` — currently a
`PydanticAppSettings` instance, but callers never need to know that.

Env file selection: `APP_ENV` picks which `.env.*` file is loaded before
`PydanticAppSettings` reads the process environment. `APP_ENV` itself is
read directly from `os.environ`, not from the Settings object, since it
has to be known before Settings can be constructed.

    APP_ENV unset or "development"  -> .env      (gitignored, local only)
    APP_ENV=testing                 -> .env.test
    APP_ENV=production              -> no file — real environment
                                        variables only, injected by the
                                        deployment platform
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import ValidationError

from config.base import AppSettings
from config.exceptions import InvalidConfigurationError
from config.settings import PydanticAppSettings

_PROJECT_ROOT = Path(__file__).resolve().parent.parent

_ENV_FILE_BY_PROFILE = {
    "development": _PROJECT_ROOT / ".env",
    "testing": _PROJECT_ROOT / ".env.test",
    "production": None,  # no file — env vars only
}


def _resolve_env_file() -> Optional[Path]:
    profile = os.getenv("APP_ENV", "development")
    env_file = _ENV_FILE_BY_PROFILE.get(profile, _PROJECT_ROOT / ".env")
    if env_file is not None and not env_file.exists():
        return None  # fine — all fields have defaults; nothing to load
    return env_file


@lru_cache
def get_settings() -> AppSettings:
    """Return the cached application settings singleton.

    Cached with `lru_cache` so repeated calls (from multiple routers, for
    example) don't re-parse environment variables or re-read a `.env`
    file on every call — this is what keeps this change from affecting
    startup time.

    Raises `config.exceptions.InvalidConfigurationError` (never a raw
    Pydantic exception) if a value fails validation at construction time.
    """
    env_file = _resolve_env_file()
    try:
        if env_file is not None:
            return PydanticAppSettings(_env_file=env_file)
        return PydanticAppSettings()
    except ValidationError as exc:
        problems = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
        raise InvalidConfigurationError(problems) from exc
