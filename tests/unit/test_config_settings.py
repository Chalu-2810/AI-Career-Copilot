"""Behavioral contract tests for config field defaults and env overrides.

These assert WHAT get_settings() returns for a given environment, never
HOW settings.py is implemented internally — if the Pydantic details
changed but these values stayed the same, every test here should still
pass.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from config import get_settings


class TestDefaults:
    """No env vars set -> every field matches its documented default.
    This is the executable form of "preserve current public behavior
    exactly" for Stories 1/2a/2b."""

    def test_app_defaults(self) -> None:
        settings = get_settings()
        assert settings.app.environment == "development"
        assert settings.app.title == "AI Career Copilot API"
        assert settings.app.version == "1.1.0"

    def test_auth_defaults_to_disabled(self) -> None:
        settings = get_settings()
        assert settings.auth.api_key is None

    def test_cors_defaults(self) -> None:
        settings = get_settings()
        assert settings.cors.allow_origins == ["*"]

    def test_ml_defaults_match_original_hardcoded_values(self) -> None:
        """Pins the exact values that were hardcoded literals before
        Story 2b (5_000 / 10_000 / 1_000_000) — this is the regression
        test for the migration itself."""
        settings = get_settings()
        assert settings.ml.training_outlier_floor == 5_000
        assert settings.ml.prediction_min_salary == 10_000
        assert settings.ml.prediction_max_salary == 1_000_000

    def test_paths_default_to_project_locations(self) -> None:
        settings = get_settings()
        assert settings.paths.model_artifact_path.parts[-3:] == (
            "models", "artifacts", "salary_model.joblib",
        )
        assert settings.paths.canonical_jobs_path.parts[-3:] == (
            "data", "processed", "canonical_jobs.csv",
        )
        assert isinstance(settings.paths.model_artifact_path, Path)
        assert isinstance(settings.paths.canonical_jobs_path, Path)


class TestEnvironmentOverrides:
    """Every documented env var actually overrides its field, with
    correct type coercion."""

    def test_api_key_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("API_KEY", "test-key-123")
        assert get_settings().auth.api_key == "test-key-123"

    def test_cors_allow_origins_override_splits_on_comma(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(
            "CORS_ALLOW_ORIGINS", "https://a.example.com, https://b.example.com"
        )
        assert get_settings().cors.allow_origins == [
            "https://a.example.com",
            "https://b.example.com",
        ]

    def test_app_title_and_version_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("APP_TITLE", "Custom Title")
        monkeypatch.setenv("APP_VERSION", "9.9.9")
        settings = get_settings()
        assert settings.app.title == "Custom Title"
        assert settings.app.version == "9.9.9"

    def test_model_artifact_path_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("MODEL_ARTIFACT_PATH", "/tmp/custom/model.joblib")
        assert get_settings().paths.model_artifact_path == Path("/tmp/custom/model.joblib")

    def test_canonical_jobs_path_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("CANONICAL_JOBS_PATH", "/tmp/custom/jobs.csv")
        assert get_settings().paths.canonical_jobs_path == Path("/tmp/custom/jobs.csv")

    def test_ml_threshold_overrides_coerce_to_float(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ML_TRAINING_OUTLIER_FLOOR", "7500")
        monkeypatch.setenv("ML_PREDICTION_MIN_SALARY", "12000")
        monkeypatch.setenv("ML_PREDICTION_MAX_SALARY", "900000")
        settings = get_settings()
        assert settings.ml.training_outlier_floor == 7500.0
        assert settings.ml.prediction_min_salary == 12000.0
        assert settings.ml.prediction_max_salary == 900000.0
        assert isinstance(settings.ml.training_outlier_floor, float)


class TestValidationFailures:
    """Structurally invalid config fails closed with a clear,
    framework-agnostic exception - never a raw Pydantic traceback."""

    def test_invalid_app_env_raises_invalid_configuration_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from config.exceptions import InvalidConfigurationError

        monkeypatch.setenv("APP_ENV", "not_a_real_environment")
        with pytest.raises(InvalidConfigurationError) as exc_info:
            get_settings()
        assert "environment" in str(exc_info.value)

    def test_empty_cors_origins_raises_invalid_configuration_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from config.exceptions import InvalidConfigurationError

        monkeypatch.setenv("CORS_ALLOW_ORIGINS", "")
        with pytest.raises(InvalidConfigurationError):
            get_settings()
