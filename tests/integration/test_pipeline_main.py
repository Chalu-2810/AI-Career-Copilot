"""Integration test: data_pipeline.main.run() writes to the configured
canonical jobs path (Story 2d prerequisite, freshly re-implemented)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

import data_pipeline.main as pipeline_main

pytestmark = pytest.mark.slow


def test_run_writes_to_configured_path_and_creates_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "nested" / "dir" / "jobs.csv"
    monkeypatch.setenv("CANONICAL_JOBS_PATH", str(out))
    for var in (
        "RAW_KAGGLE_JOBS_PATH", "RAW_ONET_SKILLS_PATH",
        "RAW_SALARY_SURVEY_PATH", "RAW_STACKOVERFLOW_PATH",
    ):
        monkeypatch.setenv(var, str(tmp_path / "absent.dat"))  # force synthetic data
    validated = pipeline_main.run()
    assert out.exists()
    written = pd.read_csv(out)
    assert len(written) == len(validated) > 0


def test_module_has_no_hardcoded_output_constants() -> None:
    assert not hasattr(pipeline_main, "OUTPUT_DIR")
    assert not hasattr(pipeline_main, "OUTPUT_PATH")


def test_default_output_does_not_touch_repo_when_overridden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_root = Path(pipeline_main.__file__).resolve().parent.parent
    repo_csv = project_root / "data" / "processed" / "canonical_jobs.csv"
    before = repo_csv.stat().st_mtime_ns
    monkeypatch.setenv("CANONICAL_JOBS_PATH", str(tmp_path / "o.csv"))
    for var in ("RAW_KAGGLE_JOBS_PATH", "RAW_ONET_SKILLS_PATH",
                "RAW_SALARY_SURVEY_PATH", "RAW_STACKOVERFLOW_PATH"):
        monkeypatch.setenv(var, str(tmp_path / "absent.dat"))
    pipeline_main.run()
    assert repo_csv.stat().st_mtime_ns == before
