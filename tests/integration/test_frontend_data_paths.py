"""Integration tests: the Streamlit home page and dashboard read the
canonical dataset from configuration (Story 2d, freshly re-implemented)."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

_ROOT = Path(__file__).resolve().parent.parent.parent
_APP = str(_ROOT / "frontend_streamlit" / "app.py")
_DASH = str(_ROOT / "frontend_streamlit" / "pages" / "dashboard.py")

pytestmark = pytest.mark.slow


def _texts(at: AppTest) -> str:
    elements = list(at.success) + list(at.warning) + list(at.info)
    parts = [e.value for e in elements]
    return " | ".join(str(p) for p in parts)


def test_home_reports_data_available_for_configured_path(
    tmp_jobs_csv: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CANONICAL_JOBS_PATH", str(tmp_jobs_csv))
    at = AppTest.from_file(_APP).run(timeout=60)
    assert not at.exception
    assert "Pipeline Data: Available" in _texts(at)


def test_home_reports_data_missing_for_absent_configured_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CANONICAL_JOBS_PATH", str(tmp_path / "nope.csv"))
    at = AppTest.from_file(_APP).run(timeout=60)
    assert not at.exception
    assert "Pipeline Data: Missing" in _texts(at)


def test_dashboard_stops_with_warning_when_configured_path_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CANONICAL_JOBS_PATH", str(tmp_path / "nope.csv"))
    at = AppTest.from_file(_DASH).run(timeout=60)
    assert not at.exception
    assert "No processed dataset found" in _texts(at)


def test_dashboard_loads_configured_dataset(
    tmp_jobs_csv: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CANONICAL_JOBS_PATH", str(tmp_jobs_csv))
    at = AppTest.from_file(_DASH).run(timeout=60)
    assert not at.exception
    assert "No processed dataset found" not in _texts(at)
