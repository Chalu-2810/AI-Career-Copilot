"""Shared fixtures for the test suite.

Kept deliberately small — see tests/README.md for the philosophy. Two
fixtures exist purely to solve cross-cutting test-isolation problems that
would otherwise cause order-dependent flakiness:

- `_reset_caches` (autouse): clears the two process-wide caches this
  codebase intentionally uses (`config.get_settings()`'s `lru_cache`, and
  `models.salary_model`'s module-level `_model_singleton`) before and
  after every test, so no test can leak its configuration or model state
  into the next one.
- `reload_app`: the ONE place `importlib.reload` is used. Restricted to
  the handful of tests that genuinely need a freshly-constructed
  `backend.main` module (its `FastAPI(...)` app, CORS middleware, and
  `settings` are all built once at import time — see backend/main.py).
  Most tests should use the plain `client` fixture instead.

Everything else here is small, inert test data (a temp artifact path, a
temp CSV, a stub prediction pipeline) — not application logic.
"""
from __future__ import annotations

import importlib
from pathlib import Path
from typing import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

import backend.main as _main_module
import config.loader as config_loader
import models.salary_model as salary_model_module

# Snapshot of the pristine, never-reloaded app — captured once at conftest
# collection time (before any test has touched env vars), so reload_app
# can restore backend.main to this exact state afterward. Without this,
# importlib.reload mutates backend.main.app in place, and that mutation
# would otherwise leak into every later test that uses the plain `client`
# fixture (Python caches the module — a second `import backend.main`
# returns the same, already-mutated module object).
_PRISTINE_APP = _main_module.app


@pytest.fixture(autouse=True)
def _reset_caches() -> Iterator[None]:
    """Clear the settings singleton and the salary-model singleton before
    and after every test. Without this, whichever test runs first would
    silently decide the configuration/model every later test sees."""
    config_loader.get_settings.cache_clear()
    salary_model_module._model_singleton = None
    yield
    config_loader.get_settings.cache_clear()
    salary_model_module._model_singleton = None


@pytest.fixture
def reload_app(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., object]]:
    """Factory fixture: set env vars, clear caches, and force a genuine
    re-import of backend.main so its module-level `app`/`settings`
    construction actually runs again.

    Usage:
        app = reload_app(APP_ENV="production", API_KEY="k")

    Restricted to tests that specifically need to observe module-level
    construction (startup validation, CORS origin baked into the app,
    app title/version). Everything else should use the `client` fixture,
    which reuses whatever app is already importable.

    Teardown restores backend.main.app to the pristine pre-test-session
    snapshot, so a later test using the plain `client` fixture never sees
    a previous reload_app test's configuration.
    """

    def _reload(**env_vars: str) -> object:
        for key, value in env_vars.items():
            monkeypatch.setenv(key, value)
        config_loader.get_settings.cache_clear()
        importlib.reload(_main_module)
        return _main_module.app

    yield _reload

    _main_module.app = _PRISTINE_APP
    config_loader.get_settings.cache_clear()


@pytest.fixture
def client_factory() -> Callable[[], TestClient]:
    """Factory: returns a context-manager-capable TestClient builder over
    the CURRENT backend.main.app, clearing both process-wide caches
    immediately before construction so the startup event (which calls
    get_model(), which calls get_settings()) reads whatever env vars are
    in effect at the moment this is called — not whatever was cached
    earlier.

    Use this (not the plain `client` fixture) whenever a test sets env
    vars via `monkeypatch` and needs the app's startup/request behavior
    to reflect them. Call it AFTER monkeypatch.setenv(...), inside the
    test body:

        def test_x(self, client_factory, monkeypatch):
            monkeypatch.setenv("API_KEY", "k")
            with client_factory() as client:
                ...

    This fixture exists because of a real bug caught while writing this
    suite: a naively eager `client` fixture enters TestClient (running
    startup, which populates the settings cache) BEFORE the test body's
    monkeypatch.setenv() call — silently using stale, pre-monkeypatch
    config for the entire test.
    """

    def _build() -> TestClient:
        config_loader.get_settings.cache_clear()
        salary_model_module._model_singleton = None
        return TestClient(_main_module.app)

    return _build


@pytest.fixture
def client(client_factory: Callable[[], TestClient]) -> Iterator[TestClient]:
    """Convenience fixture for the common case: no per-test env vars.
    For tests that call monkeypatch.setenv(...), use `client_factory`
    instead and build the client afterward — see its docstring."""
    with client_factory() as c:
        yield c


@pytest.fixture
def tmp_jobs_csv(tmp_path: Path) -> Path:
    """A small, deterministic canonical_jobs.csv — independent of
    whatever the real committed dataset happens to contain."""
    csv_path = tmp_path / "canonical_jobs.csv"
    csv_path.write_text(
        "source,job_id,title,company,location,country,remote,description,"
        "skills,min_salary,max_salary,currency,experience_level,"
        "employment_type,posted_date\n"
        "test,1,Data Scientist,Acme,Remote,us,True,desc,python,80000,100000,"
        "USD,mid,full_time,2026-01-01\n"
        "test,2,Data Analyst,Acme,Remote,us,True,desc,sql,60000,75000,"
        "USD,entry,full_time,2026-01-01\n"
        "test,3,ML Engineer,Acme,Remote,us,True,desc,python,110000,140000,"
        "USD,senior,full_time,2026-01-01\n"
    )
    return csv_path


@pytest.fixture
def tmp_artifact_path(tmp_path: Path) -> Path:
    """Path to a .joblib artifact that deliberately does not exist, for
    testing SalaryModel's heuristic-fallback path without touching the
    real committed model file."""
    return tmp_path / "artifacts" / "salary_model.joblib"


class _FakePipeline:
    """Minimal stand-in for a trained sklearn Pipeline. Returns a fixed,
    caller-controlled prediction so clamp logic can be tested without a
    real model, lightgbm, or the committed artifact."""

    def __init__(self, fixed_prediction: float) -> None:
        self.fixed_prediction = fixed_prediction

    def predict(self, _row):  # noqa: ANN001 - matches sklearn's predict(X) signature
        return [self.fixed_prediction]


@pytest.fixture
def fake_pipeline() -> Callable[[float], _FakePipeline]:
    """Factory: fake_pipeline(150000) -> a stub with .predict() -> [150000]."""
    return _FakePipeline
