"""Startup configuration validation.

Runs once, at application startup, against whatever object
`config.get_settings()` returns. Only depends on `config.base.AppSettings`
(the Protocol) and stdlib — no Pydantic import here, so this validation
logic works unchanged even if settings.py's implementation is swapped out
later.

Story 2a scope: checks `app.environment`, `cors.allow_origins`, and warns
on a missing `auth.api_key` (mirrors the fail-open policy from Story 1 —
this is a WARNING, not an ERROR, by design; see docs/adr/ADR-001).
Path/model-artifact existence checks are reserved for Story 2b/2c, once
`paths`/`ml` groups have real fields — the report shape already supports
adding them without a redesign.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Literal

from config.base import AppSettings

_VALID_ENVIRONMENTS = {"development", "testing", "production"}


@dataclass
class ValidationIssue:
    level: Literal["ERROR", "WARNING"]
    field: str
    message: str


@dataclass
class ValidationReport:
    issues: List[ValidationIssue] = field(default_factory=list)

    def has_errors(self) -> bool:
        return any(issue.level == "ERROR" for issue in self.issues)

    def errors(self) -> List[ValidationIssue]:
        return [i for i in self.issues if i.level == "ERROR"]

    def warnings(self) -> List[ValidationIssue]:
        return [i for i in self.issues if i.level == "WARNING"]

    def format(self) -> str:
        if not self.issues:
            return "Configuration validation passed with no issues."
        lines = ["Configuration validation report:"]
        for issue in self.issues:
            lines.append(f"  [{issue.level}] {issue.field}: {issue.message}")
        return "\n".join(lines)


def validate_startup(settings: AppSettings) -> ValidationReport:
    """Validate `settings` once at startup and return a full report.

    Callers (typically the FastAPI startup event) decide what to do with
    the report — Story 2a's `main.py` logs it and raises
    `InvalidConfigurationError` if `has_errors()` is True, refusing to
    start rather than continuing with broken configuration.
    """
    report = ValidationReport()

    if settings.app.environment not in _VALID_ENVIRONMENTS:
        report.issues.append(
            ValidationIssue(
                level="ERROR",
                field="app.environment",
                message=(
                    f"'{settings.app.environment}' is not one of "
                    f"{sorted(_VALID_ENVIRONMENTS)}."
                ),
            )
        )

    if not settings.cors.allow_origins:
        report.issues.append(
            ValidationIssue(
                level="ERROR",
                field="cors.allow_origins",
                message="must be a non-empty list (an empty list blocks all browser clients).",
            )
        )

    if not settings.auth.api_key:
        report.issues.append(
            ValidationIssue(
                level="WARNING",
                field="auth.api_key",
                message=(
                    "not set - authentication is disabled and all protected "
                    "endpoints are public. Set API_KEY before deploying "
                    "outside local development."
                ),
            )
        )

    return report
