# Test suite

This is a real, persisted `pytest` suite covering the modernization work
done in Stories 1 (API key auth), 2a (config package), 2b–2d (models,
data-pipeline and frontend path/config migration), and 6–8 (error-message
disclosure fixes). It replaces the ad-hoc, manual verification performed
live during each story's review — that verification was real at the time
but left nothing behind; this suite is what makes it repeatable.

> **Provenance (reconstruction, 2026-10-12).** Test files from Stories 3 and
> 6–8 were restored from surviving artifacts. The tests for Stories 2c/2d
> (`test_config_pipeline_settings.py`, `test_pipeline_adapters.py`,
> `test_pipeline_main.py`, `test_frontend_data_paths.py`, 37 tests) were
> **freshly written** after the originals were lost, and the Story 2b/2c/2d
> code they exercise was freshly reimplemented. The narrative sections below
> about fixtures (written during Story 3) are historical and kept as such;
> the counts and file inventory are current as of the 2026-10-12 local run.

## Running it

```bash
pip install -r requirements.txt -r requirements-dev.txt

pytest                    # everything: 128 tests, ~6-7s warm (2026-10-12 local runs)
pytest -m "not slow"      # the fast subset: 107 tests (21 are marked slow) —
                          # excludes artifact-loading, importlib.reload-based
                          # and Streamlit AppTest tests
pytest -m integration     # tests carrying the `integration` marker (47 tests)
pytest tests/unit         # only tests/unit (74 tests), no app assembly
```

No network access, no database, and no external services are used
anywhere in this suite. The only filesystem writes are inside pytest's
own `tmp_path` fixture — nothing here modifies a real committed file
(Story 3 verified this directly; re-checked on 2026-10-12: the SHA-256 of
`data/processed/canonical_jobs.csv` and `models/artifacts/salary_model.joblib`
matched the original upload after the full runs, and
`tests/integration/test_pipeline_main.py` asserts the committed CSV is not
touched when the pipeline output path is overridden).

## Structure

```
tests/                                                    tests  slow
    conftest.py                       shared fixtures (see below)
    unit/
        test_config_settings.py         13   0  field defaults, env overrides (app/auth/cors/ml/paths), validation failures
        test_config_pipeline_settings.py 10  0  pipeline.raw_* defaults, env overrides, Path coercion, caching   [fresh 2c]
        test_config_loader.py            6   0  singleton caching, immutability, env-file selection
        test_config_validators.py        5   0  validate_startup() report logic, fail-open policy
        test_auth.py                     7   0  verify_api_key in isolation (no app assembly)
        test_salary_model.py             8   2  SalaryModel clamp logic, path resolution, fallback
        test_train_salary_model.py       5   0  outlier floor wiring, data-loading path resolution
        test_pipeline_adapters.py       20   0  adapter raw-path resolution (default/env/explicit/missing)   [fresh 2c]
    integration/
        test_app_auth_matrix.py         10   0  full auth matrix across all routers, via TestClient
        test_app_startup_validation.py   6   6  module-level construction, fail-closed startup
        test_error_handling.py           9   0  global 500 handler does not leak exception detail (Story 6)
        test_router_error_handling.py   12   0  router-level error responses are generic (Story 7)
        test_frontend_error_handling.py 10   6  Streamlit pages/app do not leak exception text (Story 8, AppTest)
        test_pipeline_main.py            3   3  pipeline writes to the configured output path               [fresh 2d-prereq]
        test_frontend_data_paths.py      4   4  Streamlit app/dashboard read the configured dataset path    [fresh 2d]
```

Totals: 128 tests (74 unit + 54 integration), 21 slow, 107 fast. Files tagged
`[fresh ...]` were written during the 2026-10-12 reconstruction.

`unit/` tests import and call functions/classes directly — no FastAPI
app is assembled. `integration/` tests go through `TestClient` and
therefore exercise routing, middleware, and dependency injection
together. This split is deliberate: a failure in `unit/` points at one
function; a failure in `integration/` means something about how pieces
fit together broke, even if each piece works alone.

## Fixture philosophy

Real, non-obvious test-isolation problems (documented below) shaped this suite's
fixtures — they were caught empirically while writing it, not
anticipated in the abstract:

**1. `config.get_settings()` is a process-wide `lru_cache` singleton.**
Left alone, whichever test runs first would decide the configuration
every later test sees. `conftest.py`'s `_reset_caches` fixture (autouse)
clears it before and after every test.

**2. `client` fixture ordering bug, found and fixed during this story.**
An early version of the `client` fixture eagerly entered
`TestClient(app)` as a plain fixture. That triggers `backend.main`'s
startup event immediately — which calls `get_model()`, which calls
`get_settings()` — **before** a test body's `monkeypatch.setenv(...)`
call could possibly run. The result: tests that set `API_KEY` via
monkeypatch were silently testing against the *previous* (usually
unset) value, because the settings cache had already been populated by
the time the env var was set. Two tests failed with unexpected 200/422
responses instead of 401, which is what surfaced the bug.

The fix: `client_factory` is a **lazy** fixture — it returns a builder
function, not an already-entered client. Tests that need custom env
vars call `monkeypatch.setenv(...)` first, then call `client_factory()`
themselves, so cache-clearing and app startup happen *after* the env is
configured:

```python
def test_x(self, client_factory, monkeypatch):
    monkeypatch.setenv("API_KEY", "k")
    with client_factory() as client:
        ...
```

The plain `client` fixture (built on top of `client_factory` with no
env customization) remains for the common case — tests that don't care
about auth/CORS configuration and just want a working app.

**3. `reload_app` — the one place `importlib.reload` is used.**
`backend.main`'s `app`, `settings`, and CORS middleware are all
constructed once at *module import time*, not per-request (see
`backend/main.py`). Testing "an invalid `APP_ENV` refuses to start" or
"a custom `CORS_ALLOW_ORIGINS` is baked into the real preflight
response" requires forcing that module-level code to run again.
`reload_app` does exactly that, and restores `backend.main.app` to a
pristine, pre-test-session snapshot on teardown — without that restore,
one test's `importlib.reload` would leak its configuration into every
later test that uses the plain `client`/`client_factory` fixtures,
since Python caches the module object. `reload_app` is used in exactly
6 tests, all in `test_app_startup_validation.py`, all marked `slow`.

**4. `models.salary_model._model_singleton`** is the same kind of
process-wide cache as `get_settings()`, for a different reason
(avoiding reloading the model artifact on every `get_model()` call in
production). `_reset_caches` resets this too, for the same reason.

Everything else in `conftest.py` (`tmp_jobs_csv`, `tmp_artifact_path`,
`fake_pipeline`) is small, inert test data — not application logic, and
not a "framework": each is a handful of lines producing one deterministic
value.

## Markers

- **`slow`** — exercises real I/O: the committed model artifact, or
  `importlib.reload`. Excluded by `pytest -m "not slow"`. Included by a
  plain `pytest` run. Nothing here is slow in absolute terms (the whole
  suite, slow tests included, runs in roughly 6-7 seconds warm on the
  2026-10-12 local runs, ~22 seconds on a cold first run) — the marker exists
  so a future CI job can choose to run only the fast subset on every
  push and the full suite on a schedule or pre-merge, not because
  anything here is actually a bottleneck today.
- **`integration`** — goes through the assembled FastAPI app via
  `TestClient`, as opposed to calling a function/class directly.

Both markers are registered in `pytest.ini` with `--strict-markers`, so
a typo'd marker name fails the run instead of silently doing nothing.

## What's deliberately not tested here (and why)

- **Exact prediction values from the real trained artifact.** Pinning a
  specific dollar figure from a binary sklearn/lightgbm model is a
  classic source of CI flakiness across library patch versions (a
  `scikit-learn` point release can shift floating-point output in the
  last decimal place). Instead, `test_salary_model.py` uses a
  `fake_pipeline` stub to test the *clamp logic* — the actual contract
  Story 2b changed — independent of any real model file.
- **A full retraining run as a default test.** `train()` is fast here
  (~1s on this 157-row dataset) but isn't included by default; as the
  dataset grows this could become a real bottleneck, so it's treated as
  out of scope for this story rather than added and marked `slow`
  preemptively for something that doesn't exist yet.
- **Most of `data_pipeline/` and `frontend_streamlit/`** — only their
  *configuration/path wiring* (Stories 2c/2d) and the frontend error-disclosure
  fixes (Story 8) are tested. The cleaning, dedup and validation logic, the
  ATS scoring and the Streamlit page layouts have no tests here.
- **That `secrets.compare_digest` is actually constant-time.** That
  would be testing the standard library, not this codebase. The tests
  here confirm it's the function being called and that both failure
  modes (`missing` vs. `wrong` key) produce byte-identical responses —
  the property that actually matters for us.

## CI readiness

A GitHub Actions workflow (`.github/workflows/ci.yml`) was recreated on
2026-10-12 to run this suite; **it has never run on a GitHub Actions runner**,
so CI is unverified. Its commands were run locally on Python 3.12.3 and 3.13
only. The suite was written to run unmodified there: no network calls, no database, no dependency on machine state
outside `tmp_path`, and `pytest -m "not slow"` gives any future CI job a
fast default subset to gate on without waiting on artifact-loading
tests.
