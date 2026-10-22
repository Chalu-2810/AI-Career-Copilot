"""Unit tests for the `pipeline` settings group (Story 2c, freshly
re-implemented after a sandbox reset)."""
from __future__ import annotations

from pathlib import Path

import pytest

from config import get_settings

_ROOT = Path(__file__).resolve().parent.parent.parent

_DEFAULTS = {
    "raw_kaggle_jobs_path": "kaggle_job_postings.csv",
    "raw_onet_skills_path": "onet_skills.txt",
    "raw_salary_survey_path": "salary_survey.csv",
    "raw_stackoverflow_path": "stackoverflow_survey.csv",
}
_ENV = {
    "raw_kaggle_jobs_path": "RAW_KAGGLE_JOBS_PATH",
    "raw_onet_skills_path": "RAW_ONET_SKILLS_PATH",
    "raw_salary_survey_path": "RAW_SALARY_SURVEY_PATH",
    "raw_stackoverflow_path": "RAW_STACKOVERFLOW_PATH",
}


@pytest.mark.parametrize("field,filename", sorted(_DEFAULTS.items()))
def test_default_is_under_data_raw(field: str, filename: str) -> None:
    value = getattr(get_settings().pipeline, field)
    assert isinstance(value, Path)
    assert value == _ROOT / "data" / "raw" / filename


@pytest.mark.parametrize("field,env", sorted(_ENV.items()))
def test_env_override_is_applied_and_coerced_to_path(
    field: str, env: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(env, "/tmp/custom/input.dat")
    value = getattr(get_settings().pipeline, field)
    assert value == Path("/tmp/custom/input.dat")
    assert isinstance(value, Path)


def test_override_of_one_path_leaves_others_at_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RAW_ONET_SKILLS_PATH", "/tmp/x.txt")
    pipeline = get_settings().pipeline
    assert pipeline.raw_kaggle_jobs_path == _ROOT / "data" / "raw" / "kaggle_job_postings.csv"
    assert pipeline.raw_salary_survey_path == _ROOT / "data" / "raw" / "salary_survey.csv"


def test_settings_are_cached_per_process(monkeypatch: pytest.MonkeyPatch) -> None:
    first = get_settings()
    monkeypatch.setenv("RAW_KAGGLE_JOBS_PATH", "/tmp/late.csv")
    assert get_settings() is first
    assert get_settings().pipeline.raw_kaggle_jobs_path != Path("/tmp/late.csv")
