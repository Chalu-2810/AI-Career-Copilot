"""Integration tests: the assembled FastAPI app, exercised through
TestClient. This persists the manual verification performed live during
every review in Stories 1/2a/2b — health public, missing/invalid/valid
key behavior across every protected router, and the CORS fix.

Uses `client_factory` (not the plain `client` fixture) for every test
that sets an env var via monkeypatch — see conftest.py's docstring for
why: the plain `client` fixture's startup event reads settings before a
test body's monkeypatch call would take effect.
"""
from __future__ import annotations

import pytest

_VALID_SALARY_PAYLOAD = {
    "title": "Data Scientist", "country": "US", "experience_level": "mid",
    "employment_type": "full_time", "remote": True,
}
_VALID_ATS_PAYLOAD = {
    "resume_text": "Python, SQL, machine learning",
    "job_description": "Looking for Python and SQL skills",
}


@pytest.mark.integration
class TestHealthIsAlwaysPublic:
    def test_health_requires_no_key(self, client) -> None:
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_ignores_a_key_if_sent_anyway(self, client_factory, monkeypatch) -> None:
        monkeypatch.setenv("API_KEY", "some-key")
        with client_factory() as client:
            response = client.get(
                "/health", headers={"X-API-Key": "wrong-value-does-not-matter"}
            )
            assert response.status_code == 200


@pytest.mark.integration
class TestProtectedRoutersRequireAuth:
    """Every protected router, across the three auth states, matching
    exactly what was manually verified after every story so far."""

    @pytest.mark.parametrize(
        "path,payload",
        [("/salary/predict", _VALID_SALARY_PAYLOAD), ("/ats/score", _VALID_ATS_PAYLOAD)],
    )
    def test_missing_key_rejected(self, client_factory, monkeypatch, path, payload) -> None:
        monkeypatch.setenv("API_KEY", "correct-key")
        with client_factory() as client:
            response = client.post(path, json=payload)
            assert response.status_code == 401
            assert response.json() == {"detail": "Missing or invalid API key."}

    @pytest.mark.parametrize(
        "path,payload",
        [("/salary/predict", _VALID_SALARY_PAYLOAD), ("/ats/score", _VALID_ATS_PAYLOAD)],
    )
    def test_invalid_key_rejected(self, client_factory, monkeypatch, path, payload) -> None:
        monkeypatch.setenv("API_KEY", "correct-key")
        with client_factory() as client:
            # A valid body is required here so a 401 (auth) isn't masked
            # by a 422 (body validation) — the two are independent checks
            # and this test isolates the auth one specifically.
            response = client.post(path, json=payload, headers={"X-API-Key": "wrong"})
            assert response.status_code == 401

    def test_valid_key_allows_salary_predict(self, client_factory, monkeypatch) -> None:
        monkeypatch.setenv("API_KEY", "correct-key")
        with client_factory() as client:
            response = client.post(
                "/salary/predict",
                json=_VALID_SALARY_PAYLOAD,
                headers={"X-API-Key": "correct-key"},
            )
            assert response.status_code == 200
            body = response.json()
            assert "predicted_salary" in body
            assert "model_used" in body

    def test_valid_key_allows_ats_score(self, client_factory, monkeypatch) -> None:
        monkeypatch.setenv("API_KEY", "correct-key")
        with client_factory() as client:
            response = client.post(
                "/ats/score", json=_VALID_ATS_PAYLOAD, headers={"X-API-Key": "correct-key"}
            )
            assert response.status_code == 200

    def test_no_configured_key_allows_all_requests(self, client) -> None:
        """Fail-open: with no API_KEY set at all, protected routes behave
        as if unprotected — the deliberate ADR-001 policy."""
        response = client.post("/salary/predict", json=_VALID_SALARY_PAYLOAD)
        assert response.status_code == 200


@pytest.mark.integration
class TestCORSSpecCompliance:
    """Pins the Story 1 CORS fix: wildcard origin without credentials."""

    def test_preflight_returns_wildcard_origin_without_credentials_header(self, client) -> None:
        response = client.options(
            "/salary/predict",
            headers={
                "Origin": "https://example.com",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == "*"
        assert "access-control-allow-credentials" not in {
            k.lower() for k in response.headers.keys()
        }
