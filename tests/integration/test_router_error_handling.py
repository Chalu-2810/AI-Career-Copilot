"""Regression tests for TD-ERR-02: router-level exception disclosure.

Covers the three confirmed leak paths found while inspecting the global
handler for TD-ERR-01 (see docs/TECHNICAL_DEBT_REGISTER.md):
  - backend/routers/salary.py::predict — 500 on prediction failure
  - backend/routers/ats.py::score — 500 on scoring failure
  - backend/routers/resume.py::_extract_text — 422 on PDF parse failure

Each of these raises its own HTTPException directly, so — unlike
TD-ERR-01's global Exception handler — they are NOT covered by
tests/integration/test_error_handling.py, and needed their own
regression tests.

Uses raise_server_exceptions=False, same as
tests/integration/test_error_handling.py, scoped locally to this file's
own fixture rather than the shared client/client_factory fixtures.
"""
from __future__ import annotations

import logging
from typing import Iterator

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def error_client() -> Iterator[TestClient]:
    """See tests/integration/test_error_handling.py for why this is
    needed instead of the shared `client` fixture: TestClient re-raises
    unhandled exceptions into the test process by default, which is the
    wrong tool for observing an error handler's actual HTTP response."""
    import backend.main as main_module

    with TestClient(main_module.app, raise_server_exceptions=False) as c:
        yield c


_VALID_SALARY_PAYLOAD = {
    "title": "Data Scientist", "country": "US", "experience_level": "mid",
    "employment_type": "full_time", "remote": True,
}
_VALID_ATS_PAYLOAD = {
    "resume_text": "Python, SQL, machine learning",
    "job_description": "Looking for Python and SQL skills",
}
_SENSITIVE_MARKER = "leaked-internal-detail-API_KEY=super-secret-/etc/passwd"


@pytest.mark.integration
class TestSalaryPredictionFailureIsGeneric:
    def test_failure_returns_500_with_generic_detail(
        self, error_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _boom() -> None:
            raise RuntimeError(_SENSITIVE_MARKER)

        monkeypatch.setattr("backend.routers.salary.get_model", _boom)
        response = error_client.post("/salary/predict", json=_VALID_SALARY_PAYLOAD)
        assert response.status_code == 500
        assert response.json() == {"detail": "Salary prediction failed."}

    def test_failure_does_not_leak_exception_message(
        self, error_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _boom() -> None:
            raise RuntimeError(_SENSITIVE_MARKER)

        monkeypatch.setattr("backend.routers.salary.get_model", _boom)
        response = error_client.post("/salary/predict", json=_VALID_SALARY_PAYLOAD)
        assert _SENSITIVE_MARKER not in response.text
        assert "RuntimeError" not in response.text
        header_text = " ".join(f"{k}:{v}" for k, v in response.headers.items())
        assert _SENSITIVE_MARKER not in header_text

    def test_failure_is_logged_server_side(
        self,
        error_client: TestClient,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        def _boom() -> None:
            raise RuntimeError(_SENSITIVE_MARKER)

        monkeypatch.setattr("backend.routers.salary.get_model", _boom)
        caplog.set_level(logging.ERROR, logger="backend.routers.salary")
        error_client.post("/salary/predict", json=_VALID_SALARY_PAYLOAD)
        assert _SENSITIVE_MARKER in caplog.text
        assert "RuntimeError" in caplog.text

    def test_successful_prediction_unaffected(
        self, client_factory, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("API_KEY", "k")
        with client_factory() as client:
            response = client.post(
                "/salary/predict", json=_VALID_SALARY_PAYLOAD, headers={"X-API-Key": "k"}
            )
            assert response.status_code == 200
            assert "predicted_salary" in response.json()


@pytest.mark.integration
class TestAtsScoringFailureIsGeneric:
    def test_failure_returns_500_with_generic_detail(
        self, error_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _boom(*_args: object, **_kwargs: object) -> None:
            raise RuntimeError(_SENSITIVE_MARKER)

        monkeypatch.setattr("backend.routers.ats.score_resume", _boom)
        response = error_client.post("/ats/score", json=_VALID_ATS_PAYLOAD)
        assert response.status_code == 500
        assert response.json() == {"detail": "ATS scoring failed."}

    def test_failure_does_not_leak_exception_message(
        self, error_client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def _boom(*_args: object, **_kwargs: object) -> None:
            raise RuntimeError(_SENSITIVE_MARKER)

        monkeypatch.setattr("backend.routers.ats.score_resume", _boom)
        response = error_client.post("/ats/score", json=_VALID_ATS_PAYLOAD)
        assert _SENSITIVE_MARKER not in response.text
        assert "RuntimeError" not in response.text
        header_text = " ".join(f"{k}:{v}" for k, v in response.headers.items())
        assert _SENSITIVE_MARKER not in header_text

    def test_failure_is_logged_server_side(
        self,
        error_client: TestClient,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        def _boom(*_args: object, **_kwargs: object) -> None:
            raise RuntimeError(_SENSITIVE_MARKER)

        monkeypatch.setattr("backend.routers.ats.score_resume", _boom)
        caplog.set_level(logging.ERROR, logger="backend.routers.ats")
        error_client.post("/ats/score", json=_VALID_ATS_PAYLOAD)
        assert _SENSITIVE_MARKER in caplog.text
        assert "RuntimeError" in caplog.text

    def test_successful_scoring_unaffected(
        self, client_factory, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("API_KEY", "k")
        with client_factory() as client:
            response = client.post(
                "/ats/score", json=_VALID_ATS_PAYLOAD, headers={"X-API-Key": "k"}
            )
            assert response.status_code == 200


@pytest.mark.integration
class TestResumePdfParseFailureIsGeneric:
    """Uses a genuinely malformed PDF (not a mock) — pdfplumber's real
    parser raises a real exception whose message includes internal
    library detail, which is exactly what must not reach the client."""

    def test_malformed_pdf_returns_422_with_generic_detail(
        self, error_client: TestClient
    ) -> None:
        response = error_client.post(
            "/resume/upload",
            files={"file": ("fake.pdf", b"not a real pdf file", "application/pdf")},
        )
        assert response.status_code == 422
        assert response.json() == {"detail": "Could not parse the uploaded PDF."}

    def test_malformed_pdf_does_not_leak_parser_internals(
        self, error_client: TestClient
    ) -> None:
        response = error_client.post(
            "/resume/upload",
            files={"file": ("fake.pdf", b"not a real pdf file", "application/pdf")},
        )
        body_text = response.text
        # The real pdfminer/pdfplumber exception message for malformed
        # input mentions its own internals — none of that may reach the
        # client.
        assert "pdfminer" not in body_text
        assert "PDFSyntaxError" not in body_text
        assert "Root object" not in body_text

    def test_malformed_pdf_failure_is_logged_server_side(
        self, error_client: TestClient, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.ERROR, logger="backend.routers.resume")
        error_client.post(
            "/resume/upload",
            files={"file": ("fake.pdf", b"not a real pdf file", "application/pdf")},
        )
        assert "pdfminer" in caplog.text or "PDF" in caplog.text

    def test_valid_txt_upload_unaffected(self, client_factory, monkeypatch) -> None:
        monkeypatch.setenv("API_KEY", "k")
        with client_factory() as client:
            response = client.post(
                "/resume/upload",
                files={"file": ("resume.txt", b"Python SQL machine learning", "text/plain")},
                headers={"X-API-Key": "k"},
            )
            assert response.status_code == 200
