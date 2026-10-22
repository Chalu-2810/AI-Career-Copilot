"""Unit tests for models.train_salary_model's pure functions.

Does not run a full training pass by default (see the `slow`-marked test
at the bottom) — tests the CONTRACT Story 2b changed: where the outlier
floor and data path come from, using tiny synthetic data.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from models.train_salary_model import _remove_salary_outliers, load_training_data


class TestOutlierFloorFromConfig:
    def test_floor_defaults_to_5000(self) -> None:
        # A synthetic column with one clear low outlier and one clear
        # high outlier, well away from the 5th/95th percentile band.
        df = pd.DataFrame({"salary": [1, 60_000, 62_000, 65_000, 68_000, 70_000, 500_000]})
        result = _remove_salary_outliers(df, "salary")
        # The floor (5,000 by default) must exclude the "1" row.
        assert 1 not in result["salary"].values

    def test_custom_floor_from_env_is_respected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ML_TRAINING_OUTLIER_FLOOR", "61000")
        df = pd.DataFrame({"salary": [1, 60_000, 62_000, 65_000, 68_000, 70_000, 500_000]})
        result = _remove_salary_outliers(df, "salary")
        # With a floor of 61,000, the row at 60,000 must ALSO be excluded
        # now, proving the bound genuinely comes from config, not a
        # hardcoded 5_000 literal.
        assert 60_000 not in result["salary"].values
        assert 1 not in result["salary"].values


class TestLoadTrainingDataPathResolution:
    def test_uses_configured_path_when_none_given(
        self, tmp_jobs_csv: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CANONICAL_JOBS_PATH", str(tmp_jobs_csv))
        df = load_training_data()
        assert len(df) == 3
        assert "avg_salary" in df.columns

    def test_explicit_path_overrides_config(self, tmp_jobs_csv: Path) -> None:
        df = load_training_data(path=str(tmp_jobs_csv))
        assert len(df) == 3

    def test_missing_file_raises_clear_error_not_a_pandas_exception(
        self, tmp_path: Path
    ) -> None:
        missing = tmp_path / "does_not_exist.csv"
        with pytest.raises(FileNotFoundError, match="not found"):
            load_training_data(path=str(missing))
