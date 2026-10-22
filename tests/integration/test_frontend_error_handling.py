"""Regression tests for the frontend exception-disclosure fix.

Covers the four confirmed leak paths found during the post-Story-7
checkpoint (see docs/TECHNICAL_DEBT_REGISTER.md — filed as a new,
separate item; this is NOT TD-ERR-02, which covers the already-resolved
backend router leaks):
  - frontend_streamlit/app.py — salary model status check (col2)
  - frontend_streamlit/app.py — ATS engine status check (col3)
  - frontend_streamlit/pages/salary.py — prediction failure
  - frontend_streamlit/pages/ats.py — scoring failure

Uses Streamlit's official `streamlit.testing.v1.AppTest` framework,
which runs the script in a simulated Streamlit runtime and exposes
rendered elements (st.error, st.success, etc.) for inspection — the
correct tool for testing a Streamlit script, which cannot be imported
and driven like an ordinary module (it executes top-level `st.*` calls
immediately, including `st.set_page_config`).

Note on logger names: AppTest executes each script as `__main__` (the
same way `streamlit run` or `python script.py` would), so
`logging.getLogger(__name__)` inside these scripts resolves to the
`__main__` logger at test time, not e.g. `frontend_streamlit.app`. Log
assertions here check for the logged message text via caplog's
`.text`, which is independent of exactly which logger name captured it.
"""
from __future__ import annotations

import logging
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

_SENSITIVE_MARKER = "leaked-secret-API_KEY=abc123-/etc/passwd"

# AppTest.from_file() resolves relative paths against the file that
# calls it, not the current working directory — these are computed
# explicitly (project root = three levels up from this file:
# tests/integration/this_file.py -> tests/integration -> tests -> root)
# so the tests work regardless of where pytest is invoked from.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_APP_PY = _PROJECT_ROOT / "frontend_streamlit" / "app.py"
_SALARY_PAGE = _PROJECT_ROOT / "frontend_streamlit" / "pages" / "salary.py"
_ATS_PAGE = _PROJECT_ROOT / "frontend_streamlit" / "pages" / "ats.py"


class _RaisingModel:
    def predict(self, *_args: object, **_kwargs: object) -> None:
        raise RuntimeError(_SENSITIVE_MARKER)


def _raise_sensitive(*_args: object, **_kwargs: object) -> None:
    raise RuntimeError(_SENSITIVE_MARKER)


@pytest.mark.integration
class TestAppStatusChecksDoNotLeak:
    """frontend_streamlit/app.py's two status-check try/except blocks."""

    def test_salary_model_check_failure_shows_generic_message(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import models.salary_model as sm

        monkeypatch.setattr(sm, "get_model", _raise_sensitive)
        at = AppTest.from_file(str(_APP_PY))
        at.run(timeout=15)
        errors = [e.value for e in at.error]
        assert errors == ["Salary Model: unavailable"]
        assert _SENSITIVE_MARKER not in " ".join(errors)

    def test_salary_model_check_failure_is_logged(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        import models.salary_model as sm

        monkeypatch.setattr(sm, "get_model", _raise_sensitive)
        caplog.set_level(logging.ERROR)
        at = AppTest.from_file(str(_APP_PY))
        at.run(timeout=15)
        assert _SENSITIVE_MARKER in caplog.text
        assert "RuntimeError" in caplog.text

    def test_ats_engine_check_failure_shows_generic_message(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The app.py check only imports score_resume — it never calls
        it — so its only realistic failure mode is an ImportError, not
        an exception raised by the function itself. Setting a
        sys.modules entry to None is a documented Python mechanism that
        forces the next `import`/`from...import` of that name to raise
        ImportError immediately."""
        monkeypatch.setitem(__import__("sys").modules, "models.ats_scoring", None)
        at = AppTest.from_file(str(_APP_PY))
        at.run(timeout=15)
        errors = [e.value for e in at.error]
        assert errors == ["ATS Engine: unavailable"]
        # The real ImportError text ("halted", "sys.modules") must not
        # leak into the UI either — same contract, different exception
        # type than the salary-model check above.
        assert "halted" not in " ".join(errors)
        assert "sys.modules" not in " ".join(errors)

    def test_successful_status_checks_unaffected(self) -> None:
        """No monkeypatching — confirms the fix didn't change the
        successful-path messages."""
        at = AppTest.from_file(str(_APP_PY))
        at.run(timeout=15)
        assert at.exception == []
        successes = [s.value for s in at.success]
        assert "ATS Engine: Ready" in successes


@pytest.mark.integration
@pytest.mark.slow
class TestSalaryPageDoesNotLeak:
    """frontend_streamlit/pages/salary.py's prediction-failure path.
    Marked slow: loads the page and interacts with a real form submit,
    slower than a pure-unit test."""

    def test_prediction_failure_shows_generic_message(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import models.salary_model as sm

        monkeypatch.setattr(sm, "get_model", lambda: _RaisingModel())
        at = AppTest.from_file(str(_SALARY_PAGE))
        at.run(timeout=15)
        at.button[0].click().run(timeout=15)
        errors = [e.value for e in at.error]
        assert errors == [
            "Something went wrong while calculating this estimate. Please try again."
        ]
        assert _SENSITIVE_MARKER not in " ".join(errors)

    def test_prediction_failure_is_logged(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        import models.salary_model as sm

        monkeypatch.setattr(sm, "get_model", lambda: _RaisingModel())
        caplog.set_level(logging.ERROR)
        at = AppTest.from_file(str(_SALARY_PAGE))
        at.run(timeout=15)
        at.button[0].click().run(timeout=15)
        assert _SENSITIVE_MARKER in caplog.text
        assert "RuntimeError" in caplog.text

    def test_successful_prediction_unaffected(self) -> None:
        at = AppTest.from_file(str(_SALARY_PAGE))
        at.run(timeout=15)
        at.button[0].click().run(timeout=15)
        assert at.exception == []
        assert at.error == []


@pytest.mark.integration
@pytest.mark.slow
class TestAtsPageDoesNotLeak:
    """frontend_streamlit/pages/ats.py's scoring-failure path."""

    def test_scoring_failure_shows_generic_message(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import models.ats_scoring as ats_module

        monkeypatch.setattr(ats_module, "score_resume", _raise_sensitive)
        at = AppTest.from_file(str(_ATS_PAGE))
        at.run(timeout=15)
        at.text_area[0].input("Python, SQL, machine learning")
        at.text_area[1].input("Looking for Python and SQL skills")
        at.button[0].click().run(timeout=15)
        errors = [e.value for e in at.error]
        assert errors == [
            "Something went wrong while scoring this resume. Please try again."
        ]
        assert _SENSITIVE_MARKER not in " ".join(errors)

    def test_scoring_failure_is_logged(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        import models.ats_scoring as ats_module

        monkeypatch.setattr(ats_module, "score_resume", _raise_sensitive)
        caplog.set_level(logging.ERROR)
        at = AppTest.from_file(str(_ATS_PAGE))
        at.run(timeout=15)
        at.text_area[0].input("Python, SQL, machine learning")
        at.text_area[1].input("Looking for Python and SQL skills")
        at.button[0].click().run(timeout=15)
        assert _SENSITIVE_MARKER in caplog.text
        assert "RuntimeError" in caplog.text

    def test_successful_scoring_unaffected(self) -> None:
        at = AppTest.from_file(str(_ATS_PAGE))
        at.run(timeout=15)
        at.text_area[0].input("Python, SQL, machine learning")
        at.text_area[1].input("Looking for Python and SQL skills")
        at.button[0].click().run(timeout=15)
        assert at.exception == []
        assert at.error == []
