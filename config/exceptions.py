"""Configuration-specific exceptions.

Business modules should only ever need to catch `ConfigurationError` (the
base class) if they want to handle startup configuration problems at all —
they never need to know whether the underlying implementation is Pydantic,
YAML, or anything else. This file has no dependency on Pydantic or any
other configuration-library internals, by design.
"""
from __future__ import annotations


class ConfigurationError(Exception):
    """Base class for all configuration-related errors."""


class InvalidConfigurationError(ConfigurationError):
    """Raised when one or more configuration values fail validation.

    Carries the list of human-readable problem descriptions so the caller
    (typically the FastAPI startup event) can log/print all of them at
    once, rather than failing on the first one and hiding the rest.
    """

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        message = "Invalid configuration:\n" + "\n".join(f"  - {p}" for p in problems)
        super().__init__(message)
