"""Regression tests for the global exception handler (TD-ERR-01).

These verify the handler's CONTRACT: a genuinely unhandled exception
must never surface its type, message, or any other implementation
detail to the HTTP client, while still being logged server-side for
debugging. A route is registered and removed within each test rather
than relying on any existing endpoint's internals, so this test is
independent of what any particular router happens to catch or not
catch — it isolates the global handler itself.

Note: this does NOT cover the separate, not-yet-fixed router-level
leaks in backend/routers/{salary,ats}.py (their own try/except blocks
raise HTTPException with the raw exception message interpolated in —
see TD-ERR-02 in the debt register). Those never reach this handler at
all, since FastAPI resolves HTTPException before the catch-all
`Exception` handler runs.
"""
from __future__ import annotations

import logging
from typing import Iterator

import pytest
from fastapi.testclient import TestClient


_SENSITIVE_MARKER = "sensitive-detail-/etc/shadow-API_KEY=super-secret-value"


@pytest.fixture
def error_client() -> Iterator[TestClient]:
    """A TestClient with raise_server_exceptions=False.

    Starlette's TestClient re-raises unhandled server exceptions into the
    test process by default (a debugging convenience) rather than
    returning the actual HTTP response the client would have received.
    That's the wrong tool for testing an exception HANDLER's behavior —
    this fixture builds a client that instead returns the real response,
    exactly as a genuine HTTP client would see it. Scoped to this file
    only; the shared `client`/`client_factory` fixtures in conftest.py
    are untouched, since every other test in this suite wants the
    default (fail-loud) behavior.
    """
    import backend.main as main_module

    with TestClient(main_module.app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def temp_broken_route(error_client: TestClient) -> Iterator[str]:
    """Registers a route on the live app that deliberately raises an
    exception containing an obviously sensitive-looking string, then
    removes it afterward so it can never leak into another test via the
    shared `app` object (the same class of cross-test state leakage
    documented in tests/conftest.py's reload_app fixture)."""
    import backend.main as main_module

    @main_module.app.get("/__test_unhandled_error__")
    def _boom() -> None:  # pragma: no cover - executed via HTTP, not directly
        raise RuntimeError(_SENSITIVE_MARKER)

    added_route = main_module.app.routes[-1]
    yield "/__test_unhandled_error__"
    main_module.app.routes.remove(added_route)


@pytest.mark.integration
class TestGlobalExceptionHandler:
    def test_returns_500(self, error_client: TestClient, temp_broken_route: str) -> None:
        response = error_client.get(temp_broken_route)
        assert response.status_code == 500

    def test_response_body_is_generic(
        self, error_client: TestClient, temp_broken_route: str
    ) -> None:
        response = error_client.get(temp_broken_route)
        assert response.json() == {"detail": "Internal server error."}

    def test_no_exception_type_or_message_in_response(
        self, error_client: TestClient, temp_broken_route: str
    ) -> None:
        response = error_client.get(temp_broken_route)
        body_text = response.text
        assert "RuntimeError" not in body_text
        assert _SENSITIVE_MARKER not in body_text
        assert "API_KEY" not in body_text
        assert "/etc/" not in body_text

    def test_no_leak_in_response_headers_either(
        self, error_client: TestClient, temp_broken_route: str
    ) -> None:
        response = error_client.get(temp_broken_route)
        header_text = " ".join(f"{k}:{v}" for k, v in response.headers.items())
        assert _SENSITIVE_MARKER not in header_text

    def test_exception_is_logged_server_side(
        self,
        error_client: TestClient,
        temp_broken_route: str,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """The scrubbing applies only to the HTTP response — the full
        exception, including the normally-sensitive-looking message,
        must still reach server-side logs so the issue is debuggable."""
        caplog.set_level(logging.ERROR, logger="backend.main")
        error_client.get(temp_broken_route)
        assert _SENSITIVE_MARKER in caplog.text
        assert "RuntimeError" in caplog.text

    def test_route_cleanup_leaves_no_trace_for_other_tests(
        self, error_client: TestClient
    ) -> None:
        """Confirms the fixture's own teardown worked — if a previous
        test's temp_broken_route leaked, this would return 200 (route
        not found -> FastAPI 404) instead. Runs without requesting
        temp_broken_route itself."""
        response = error_client.get("/__test_unhandled_error__")
        assert response.status_code == 404


@pytest.mark.integration
class TestExistingBehaviorUnaffected:
    """Confirms the exception-handler change didn't alter any existing
    successful or intentional-error (401/422) response — only the
    truly-unhandled-exception path changed."""

    def test_health_unaffected(self, client) -> None:
        assert client.get("/health").status_code == 200

    def test_salary_predict_success_unaffected(self, client_factory, monkeypatch) -> None:
        monkeypatch.setenv("API_KEY", "k")
        with client_factory() as client:
            response = client.post(
                "/salary/predict",
                json={"title": "Data Scientist", "country": "US",
                      "experience_level": "mid", "employment_type": "full_time",
                      "remote": True},
                headers={"X-API-Key": "k"},
            )
            assert response.status_code == 200

    def test_missing_api_key_still_returns_401_unchanged(
        self, client_factory, monkeypatch
    ) -> None:
        monkeypatch.setenv("API_KEY", "k")
        with client_factory() as client:
            response = client.post("/salary/predict", json={"title": "x"})
            assert response.status_code == 401
            assert response.json() == {"detail": "Missing or invalid API key."}
