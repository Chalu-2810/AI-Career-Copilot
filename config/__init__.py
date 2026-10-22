"""Configuration subsystem — public API.

Business modules should import ONLY from this file:

    from config import get_settings, AppSettings
    from config.exceptions import ConfigurationError

Never `from config.settings import PydanticAppSettings` (that's the
concrete implementation, subject to change) and never `import pydantic`
or `import pydantic_settings` in a business module — see config/README.md
for the full rationale.
"""
from __future__ import annotations

from config.base import AppSettings
from config.exceptions import ConfigurationError, InvalidConfigurationError
from config.loader import get_settings
from config.validators import ValidationIssue, ValidationReport, validate_startup

__all__ = [
    "get_settings",
    "AppSettings",
    "ConfigurationError",
    "InvalidConfigurationError",
    "validate_startup",
    "ValidationReport",
    "ValidationIssue",
]
