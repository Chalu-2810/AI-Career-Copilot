"""Tests for config.validate_startup()'s report logic.

Includes explicit coverage of the fail-open authentication policy
(missing API_KEY is a WARNING, never an ERROR) since that's a documented
operational decision (see docs/adr/ADR-001) that should be pinned by a
test, not just a comment.
"""
from __future__ import annotations

import pytest

from config import get_settings, validate_startup


class TestValidReport:
    def test_fully_valid_config_including_api_key_has_no_issues(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("API_KEY", "a-real-key")
        report = validate_startup(get_settings())
        assert report.issues == []
        assert not report.has_errors()
        assert report.format() == "Configuration validation passed with no issues."


class TestFailOpenPolicy:
    """Pins the deliberate design decision: missing API_KEY warns, it
    never blocks startup."""

    def test_missing_api_key_is_a_warning_not_an_error(self) -> None:
        report = validate_startup(get_settings())
        assert not report.has_errors()
        warning_fields = [w.field for w in report.warnings()]
        assert "auth.api_key" in warning_fields

    def test_missing_api_key_alone_does_not_fail_startup(self) -> None:
        report = validate_startup(get_settings())
        assert report.has_errors() is False


class TestErrorConditions:
    def test_report_flags_errors_and_has_errors_is_true(self) -> None:
        # Build a minimal fake settings object satisfying just enough of
        # the Protocol shape validate_startup() actually reads, so this
        # test exercises the report logic directly rather than going
        # through get_settings()'s own (already separately tested)
        # validation.
        class _FakeApp:
            environment = "not_a_real_environment"

        class _FakeCors:
            allow_origins: list[str] = []

        class _FakeAuth:
            api_key = "set"

        class _FakeSettings:
            app = _FakeApp()
            cors = _FakeCors()
            auth = _FakeAuth()

        report = validate_startup(_FakeSettings())  # type: ignore[arg-type]
        assert report.has_errors() is True
        error_fields = {e.field for e in report.errors()}
        assert error_fields == {"app.environment", "cors.allow_origins"}

    def test_format_includes_every_issue(self) -> None:
        class _FakeApp:
            environment = "development"

        class _FakeCors:
            allow_origins = ["*"]

        class _FakeAuth:
            api_key = None

        class _FakeSettings:
            app = _FakeApp()
            cors = _FakeCors()
            auth = _FakeAuth()

        report = validate_startup(_FakeSettings())  # type: ignore[arg-type]
        formatted = report.format()
        assert "WARNING" in formatted
        assert "auth.api_key" in formatted
