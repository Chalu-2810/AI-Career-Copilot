"""Integration tests for backend.main's module-level construction and
startup validation.

Uses `reload_app` (see tests/conftest.py) — the ONE fixture in this suite
that forces a real re-import of backend.main. Restricted here to exactly
the things that can only be observed at module-construction time: the
app's baked-in title/version/CORS origins, and startup validation's
fail-closed behavior. Everything else in the suite uses the plain
`client` fixture instead.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from config.exceptions import InvalidConfigurationError


@pytest.mark.integration
@pytest.mark.slow
class TestModuleLevelConstruction:
    def test_default_title_and_version(self, reload_app) -> None:
        app = reload_app()
        assert app.title == "AI Career Copilot API"
        assert app.version == "1.1.0"

    def test_custom_title_and_version_from_env(self, reload_app) -> None:
        app = reload_app(APP_TITLE="Custom Title", APP_VERSION="9.9.9")
        assert app.title == "Custom Title"
        assert app.version == "9.9.9"

    def test_custom_cors_origins_reflected_in_real_preflight_response(self, reload_app) -> None:
        app = reload_app(CORS_ALLOW_ORIGINS="https://app.example.com")
        with TestClient(app) as client:
            response = client.options(
                "/salary/predict",
                headers={
                    "Origin": "https://app.example.com",
                    "Access-Control-Request-Method": "POST",
                },
            )
            assert response.headers.get("access-control-allow-origin") == "https://app.example.com"


@pytest.mark.integration
@pytest.mark.slow
class TestStartupValidationFailsClosed:
    def test_invalid_app_env_refuses_to_construct(self, reload_app) -> None:
        with pytest.raises(InvalidConfigurationError):
            reload_app(APP_ENV="not_a_real_environment")

    def test_empty_cors_origins_refuses_to_construct(self, reload_app) -> None:
        with pytest.raises(InvalidConfigurationError):
            reload_app(CORS_ALLOW_ORIGINS="")

    def test_valid_config_constructs_and_lifespan_starts_cleanly(self, reload_app) -> None:
        app = reload_app(API_KEY="a-real-key")
        with TestClient(app) as client:
            response = client.get("/health")
            assert response.status_code == 200
