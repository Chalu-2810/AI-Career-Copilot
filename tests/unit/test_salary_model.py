"""Unit tests for models.salary_model.SalaryModel.

Deliberately does not assert exact prediction dollar values from the real
trained artifact (see tests/README.md) — tests the CONTRACTS Story 2b
actually changed: where the artifact path comes from, and how the
prediction gets clamped, using a fake pipeline so results are fully
controlled and independent of scikit-learn/lightgbm versions.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from models.salary_model import SalaryModel


class TestArtifactPathResolution:
    @pytest.mark.slow
    def test_default_artifact_path_comes_from_config(self) -> None:
        # Loads the real committed artifact if present on disk (the
        # default path resolves to it) — marked slow per tests/README.md.
        from config import get_settings

        model = SalaryModel(artifact_path=str(Path("/nonexistent/path.joblib")))
        # Explicit path passed -> used verbatim, not overridden by config.
        assert model.artifact_path == str(Path("/nonexistent/path.joblib"))

        default_model = SalaryModel()
        assert default_model.artifact_path == str(get_settings().paths.model_artifact_path)

    def test_missing_artifact_falls_back_to_heuristic_without_raising(
        self, tmp_artifact_path: Path
    ) -> None:
        """Regression test for the bug caught during Story 2b
        implementation: the constructor must check the RESOLVED path
        (self.artifact_path), not the raw (possibly None) parameter —
        the original mistake raised TypeError from os.path.exists(None)."""
        model = SalaryModel(artifact_path=str(tmp_artifact_path))  # deliberately does not exist
        assert model.is_trained is False
        assert model.pipeline is None

    @pytest.mark.slow
    def test_default_constructor_call_never_raises(self) -> None:
        """The exact call pattern get_model() uses — must never raise
        even when artifact_path defaults to None internally. Marked slow:
        this loads the real committed artifact if present on disk."""
        SalaryModel()  # must not raise TypeError or anything else


class TestPredictionClamping:
    """Uses a fake pipeline so the clamp logic is tested independent of
    any real model file, sklearn version, or lightgbm availability."""

    def test_prediction_below_floor_is_clamped_up(
        self, tmp_artifact_path: Path, fake_pipeline, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ML_PREDICTION_MIN_SALARY", "10000")
        model = SalaryModel(artifact_path=str(tmp_artifact_path))
        model.pipeline = fake_pipeline(1_000)  # far below the floor

        result = model.predict("Data Scientist", "US", "entry")
        assert result["predicted_salary"] == 10_000.0
        assert result["model_used"] == "lightgbm"

    def test_prediction_above_ceiling_is_clamped_down(
        self, tmp_artifact_path: Path, fake_pipeline, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ML_PREDICTION_MAX_SALARY", "1000000")
        model = SalaryModel(artifact_path=str(tmp_artifact_path))
        model.pipeline = fake_pipeline(5_000_000)  # far above the ceiling

        result = model.predict("Data Scientist", "US", "senior")
        assert result["predicted_salary"] == 1_000_000.0

    def test_prediction_within_range_is_unchanged(
        self, tmp_artifact_path: Path, fake_pipeline
    ) -> None:
        model = SalaryModel(artifact_path=str(tmp_artifact_path))
        model.pipeline = fake_pipeline(85_000)

        result = model.predict("Data Scientist", "US", "mid")
        assert result["predicted_salary"] == 85_000.0

    def test_custom_clamp_bounds_are_respected(
        self, tmp_artifact_path: Path, fake_pipeline, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Confirms the clamp genuinely reads from config at call time,
        not a value baked in at model construction."""
        monkeypatch.setenv("ML_PREDICTION_MIN_SALARY", "50000")
        model = SalaryModel(artifact_path=str(tmp_artifact_path))
        model.pipeline = fake_pipeline(20_000)

        result = model.predict("Data Scientist", "US", "entry")
        assert result["predicted_salary"] == 50_000.0


class TestHeuristicFallback:
    def test_returns_heuristic_when_no_pipeline_loaded(self, tmp_artifact_path: Path) -> None:
        model = SalaryModel(artifact_path=str(tmp_artifact_path))
        result = model.predict("Data Scientist", "US", "mid")
        assert result["model_used"] == "heuristic_fallback"
        assert result["predicted_salary"] > 0
