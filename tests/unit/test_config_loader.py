"""Tests for get_settings()'s caching contract.

This is the executable documentation for the operational decision noted
in config/README.md: configuration is immutable for the lifetime of a
process, and `cache_clear()` is the only way to force a reconstruction.
"""
from __future__ import annotations

import pytest

from config import get_settings
from config.loader import get_settings as loader_get_settings


class TestSingletonCaching:
    def test_repeated_calls_return_the_same_object(self) -> None:
        first = get_settings()
        second = get_settings()
        assert first is second

    def test_env_change_without_cache_clear_has_no_effect(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Documents the immutability decision: changing an env var
        mid-process does NOT retroactively change an already-cached
        settings object."""
        first = get_settings()
        monkeypatch.setenv("API_KEY", "should-not-appear-yet")
        second = get_settings()
        assert first is second
        assert second.auth.api_key is None

    def test_cache_clear_forces_a_fresh_object_reflecting_new_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        first = get_settings()
        monkeypatch.setenv("API_KEY", "now-it-should-appear")
        loader_get_settings.cache_clear()
        second = get_settings()
        assert first is not second
        assert second.auth.api_key == "now-it-should-appear"


class TestEnvFileSelection:
    """APP_ENV picks the profile; an absent .env.* file is not an error
    (every field has a default)."""

    def test_unset_app_env_does_not_raise(self) -> None:
        # No .env file is expected to exist in the test environment;
        # get_settings() must still succeed using field defaults.
        settings = get_settings()
        assert settings.app.environment == "development"

    def test_explicit_testing_profile_does_not_raise(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("APP_ENV", "testing")
        settings = get_settings()
        assert settings.app.environment == "testing"

    def test_explicit_production_profile_does_not_raise(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("APP_ENV", "production")
        settings = get_settings()
        assert settings.app.environment == "production"
