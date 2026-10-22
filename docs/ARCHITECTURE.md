# Architecture Documentation

For the narrative story behind these decisions, see
[`docs/ENGINEERING_JOURNAL.md`](ENGINEERING_JOURNAL.md).

> **Reconstruction note.** After repeated sandbox resets, this tree was rebuilt on
> 2026-10-12. Stories 2b, 2c and 2d (configuration migration of models, data
> pipeline and frontend paths) were **freshly reimplemented** from their documented
> requirements; they are not the original code. `.dockerignore`, `.gitignore`,
> `.env.example`, `ci.yml` and ADR-002 were recreated. Test counts below are from the
> 2026-10-12 local run.

## Current architecture (Stories 1, 2a; 2b–2d freshly reimplemented)

```
frontend_streamlit/          Streamlit UI — calls models/ directly in-process,
    app.py, pages/*.py        does NOT call the HTTP API today (see note below)
                               (dataset path now read from config: paths.canonical_jobs_path)

backend/                     FastAPI HTTP surface
    main.py                  App factory, CORS, startup validation, routers
    auth.py                  verify_api_key dependency (reads config, not os.getenv)
    routers/{health,resume,ats,salary}.py
        health.py             now reads config.get_settings().paths.canonical_jobs_path
    schemas.py                Pydantic request/response models

config/                       Centralized, framework-agnostic configuration
    base.py                   AppSettings Protocol (read-only @property members for
                               correct nested structural typing) — app/auth/cors/
                               ml/paths/pipeline groups have real fields; database/
                               logging/feature_flags remain empty placeholders
    settings.py                Pydantic implementation (only file that imports pydantic)
    loader.py                  get_settings() factory + singleton caching + env-file selection
    validators.py               validate_startup() — startup validation report
    exceptions.py                ConfigurationError / InvalidConfigurationError
    README.md                    Full settings reference, incl. ml.*, paths.* and pipeline.* fields

models/                       ML layer
    salary_model.py            artifact path + prediction clamp bounds now sourced from config
    train_salary_model.py       artifact/data paths + training outlier floor now sourced from config
    ats_scoring.py, skill_extraction.py — untouched; scoring weights still hardcoded (TD-ATS-01)

data_pipeline/                ETL: adapters -> cleaning -> dedup -> validation -> canonical_jobs.csv
                               (adapters read raw paths from config pipeline.*; main.py writes
                               paths.canonical_jobs_path; cleaning.py's salary bounds remain
                               hardcoded and unconfigured by design)
```

**Request flow (protected route):** client → `X-API-Key` header → FastAPI `Depends(verify_api_key)` → `config.get_settings().auth.api_key` (cached singleton) → `secrets.compare_digest` → route handler → model/service layer → response.

**Configuration flow:** `APP_ENV` (read directly from `os.environ`, since it must be known before `Settings` can be constructed) → `config/loader.py` selects `.env` / `.env.test` / no file → `PydanticAppSettings` constructed → flat env var overrides applied from the real process environment via `os.getenv` (a `.env` file is **not** consulted for these flat names — verified by experiment; pydantic reads only nested `GROUP__FIELD` names from it) (`API_KEY`, `CORS_ALLOW_ORIGINS`, `APP_TITLE`, `APP_VERSION`, and as of Story 2b: `MODEL_ARTIFACT_PATH`, `CANONICAL_JOBS_PATH`, `ML_TRAINING_OUTLIER_FLOOR`, `ML_PREDICTION_MIN_SALARY`, `ML_PREDICTION_MAX_SALARY`, and the four `RAW_*_PATH` pipeline inputs) → cached via `lru_cache` → `config.validate_startup()` runs once in `backend/main.py`'s startup event, printing a report and refusing to start on any `ERROR`-level issue (invalid `APP_ENV` value, empty `CORS_ALLOW_ORIGINS`); a missing `API_KEY` is a `WARNING`, not an `ERROR` (deliberate fail-open — see `docs/adr/ADR-001`).

**Model training/inference flow:** `models/train_salary_model.py` (standalone script) reads `config.get_settings().paths.canonical_jobs_path` for training data and `.ml.training_outlier_floor` for outlier removal, then writes to `.paths.model_artifact_path`. `models/salary_model.py` reads the same artifact path at serve time and clamps predictions using `.ml.prediction_min_salary` / `.ml.prediction_max_salary` — two settings kept independent per `docs/adr/ADR-002` (a reconstructed ADR): they act on different values at different times (training-time outlier filter vs. serving-time clamp), and neither is wired to `data_pipeline/cleaning.py`'s own bound. Whether the original author intended them as one rule or two is unknown.

**Important existing note:** `frontend_streamlit/` calls `models/` directly via Python import, not over HTTP — the FastAPI backend is a separate surface (external clients, `/docs`, future refactor). This means changes to `backend/` configuration or auth do not affect the Streamlit UI's behavior today.

## Deployment & CI

`Dockerfile` builds the FastAPI backend only (no frontend container —
see the in-process-import note above). It installs from
`requirements.txt` and copies `backend/`, `config/`, `models/` (with the
already-trained artifact), and `data/processed/canonical_jobs.csv` —
no build-time data pipeline or retraining, since `data/raw/` is empty in
this repo. **The image has never been built** (no Docker daemon was
available), and `.dockerignore` was recreated and only simulation-checked.
`.github/workflows/ci.yml` (recreated; **never run on a runner**) is
configured to run lint (pyflakes), style (pycodestyle), type-check (mypy),
and the fast test subset on every push/PR; a second job runs the full suite
(including `slow` tests). Its commands passed locally on Python 3.12.3 and
3.13.
Whether that second job's result blocks a merge depends on this
repository's GitHub branch protection / required-status-check settings,
configured outside this file — the workflow YAML itself does not
determine that. `mypy.ini` explicitly excludes two modules
(`models.ats_scoring`, `models.salary_model`) with pre-existing type
errors that predate this modernization work, rather than letting the CI
gate silently skip `models/` wholesale or fail on unrelated debt.

## Testing

A persisted `pytest` suite (`tests/`, 128 tests as of the 2026-10-12 local
run: 107 fast + 21 `slow`) covers auth, config, the model/path migration,
error-handling (backend and Streamlit) and the data-pipeline/frontend path
migration — see `tests/README.md` for structure, fixture philosophy
(including two real test-isolation bugs found and fixed while building it),
and marker usage. Run `pytest -m "not slow"` for the fast default subset or
plain `pytest` for everything. Coverage of `data_pipeline/` and
`frontend_streamlit/` is limited to path configuration and error handling —
the pipeline's cleaning/dedup/validation logic and the ATS scorer have no
dedicated tests.

## Architectural decision records
See `docs/adr/`:
- `ADR-001-api-key-authentication.md` — why API key over JWT/OAuth2 at this stage, and the migration path.
- `ADR-002-salary-floor-independence.md` — **reconstructed** record: what the current code and committed data/model show about the independent salary-floor settings, separating verified facts from unknown history.

## Future design considerations (recorded, not scheduled)

**Dependency injection for configuration access.** The current pattern — a module-level `get_settings()` factory cached with `lru_cache`, imported directly wherever configuration is needed — is appropriate for this project's current size (a single-service backend). If the application evolves into a larger multi-service architecture, this should be re-evaluated in favor of proper dependency injection: e.g., consistently using FastAPI's `Depends(get_settings)` at the route level instead of a module-level singleton, or a DI container, so that settings can be swapped per-request or per-test without relying on a process-wide cached object. This is **not implemented now** — recorded here as a future consideration only, per explicit instruction.
