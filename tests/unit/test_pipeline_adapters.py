"""Unit tests for adapter raw-path resolution (Story 2c, freshly
re-implemented). Adapters fall back to synthetic data when the raw file
is absent, so the resolved path is observed by spying on os.path.exists."""
from __future__ import annotations

import importlib
from pathlib import Path
from typing import List

import pytest

_PKG = "data_pipeline.adapters."
_CASES = [
    (_PKG + "kaggle_jobs_adapter", "RAW_KAGGLE_JOBS_PATH", "kaggle_job_postings.csv"),
    (_PKG + "onet_adapter", "RAW_ONET_SKILLS_PATH", "onet_skills.txt"),
    (_PKG + "salary_dataset_adapter", "RAW_SALARY_SURVEY_PATH", "salary_survey.csv"),
    (_PKG + "stackoverflow_adapter", "RAW_STACKOVERFLOW_PATH", "stackoverflow_survey.csv"),
]
_IDS = [c[0].rsplit(".", 1)[1] for c in _CASES]


def _spy_exists(module, monkeypatch: pytest.MonkeyPatch) -> List[str]:
    seen: List[str] = []
    real = module.os.path.exists

    def spy(path):  # noqa: ANN001
        seen.append(str(path))
        return real(path)

    monkeypatch.setattr(module.os.path, "exists", spy)
    return seen


@pytest.mark.parametrize("modname,env,filename", _CASES, ids=_IDS)
def test_no_module_level_default_constant(modname: str, env: str, filename: str) -> None:
    assert not hasattr(importlib.import_module(modname), "RAW_PATH_DEFAULT")


@pytest.mark.parametrize("modname,env,filename", _CASES, ids=_IDS)
def test_default_path_comes_from_settings(
    modname: str, env: str, filename: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = importlib.import_module(modname)
    seen = _spy_exists(module, monkeypatch)
    module.load()
    assert Path(seen[0]).name == filename
    assert Path(seen[0]).parts[-3:-1] == ("data", "raw")


@pytest.mark.parametrize("modname,env,filename", _CASES, ids=_IDS)
def test_env_override_is_honoured(
    modname: str, env: str, filename: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = importlib.import_module(modname)
    target = tmp_path / "elsewhere.dat"
    monkeypatch.setenv(env, str(target))
    seen = _spy_exists(module, monkeypatch)
    module.load()
    assert seen[0] == str(target)


@pytest.mark.parametrize("modname,env,filename", _CASES, ids=_IDS)
def test_explicit_path_wins_over_settings(
    modname: str, env: str, filename: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = importlib.import_module(modname)
    monkeypatch.setenv(env, str(tmp_path / "configured.dat"))
    explicit = tmp_path / "explicit.dat"
    seen = _spy_exists(module, monkeypatch)
    module.load(str(explicit))
    assert seen[0] == str(explicit)


@pytest.mark.parametrize("modname,env,filename", _CASES, ids=_IDS)
def test_missing_raw_file_still_yields_canonical_frame(
    modname: str, env: str, filename: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from data_pipeline.schemas import CANONICAL_COLUMNS

    module = importlib.import_module(modname)
    monkeypatch.setenv(env, str(tmp_path / "absent.dat"))
    df = module.load()
    assert len(df) > 0
    assert list(df.columns) == list(CANONICAL_COLUMNS)
