# Configuration subsystem

Centralized, framework-agnostic configuration for the backend. See
`docs/adr/` for the decision record on *why* this exists (Story 2 series).

> **Provenance (reconstruction, 2026-10-12).** The original Git history and the
> Story 2b–2d source were lost in sandbox resets. The `ml`, `paths` and `pipeline`
> groups described below were **freshly reimplemented** from their documented
> requirements, not recovered; the Story 2a package (base/loader/validators/
> exceptions) was restored from a surviving artifact. ADR-002 is likewise a
> reconstructed document. Behavior is covered by the current test suite
> (128 tests, 2026-10-12 local run).

## Structure

```
config/
    __init__.py     Public API — the only import path business modules use
    base.py          Protocol (interface) — what configuration looks like
    settings.py      Pydantic implementation — the ONLY file that imports pydantic
    loader.py        get_settings() factory, singleton caching, .env selection
    validators.py    Startup validation — framework-agnostic, only depends on base.py
    exceptions.py    ConfigurationError / InvalidConfigurationError
    README.md        This file
```

## The rule

**Business modules (`backend/`, and later `models/`, `data_pipeline/`,
`frontend_streamlit/`) import only from `config` (this package's
`__init__.py`).** Never `pydantic`, never `pydantic_settings`, never
`config.settings.PydanticAppSettings` by name.

```python
# Correct
from config import get_settings
settings = get_settings()
key = settings.auth.api_key

# Wrong — couples business code to the current implementation
from config.settings import PydanticAppSettings
from pydantic_settings import BaseSettings
```

This is what lets the implementation be swapped later (a YAML file,
HashiCorp Vault, AWS Secrets Manager, Azure Key Vault, ...) by changing
only `settings.py` and `loader.py` — every other file keeps working
unmodified, because they only ever depended on the `AppSettings` Protocol
in `base.py`, not on Pydantic.

## Adding a new setting (for future stories)

1. Add the field to the relevant Protocol in `base.py` (or a new group,
   if it doesn't fit an existing one).
2. Add the same field, with `description`, `default`, and `examples`, to
   the matching `*Impl` class in `settings.py`.
3. If it needs a startup check (must exist, must be non-empty, etc.), add
   an `Issue` to `validate_startup()` in `validators.py`.
4. Document it in the table below.

Do not add fields to a group outside the current story's approved scope.
`app`, `auth`, `cors`, `ml`, `paths` and `pipeline` have fields;
`database`, `logging` and `feature_flags` are intentionally empty
placeholders.

## Environment profiles

> **`.env` loading limitation (verified 2026-10-12, behavior unchanged).**
> The flat variable names documented below (`API_KEY`, `APP_ENV`, `ML_*`,
> `*_PATH`, ...) are read with `os.getenv`, i.e. from the **real process
> environment only**. Putting `API_KEY=...` in `.env` does **not** set it
> (tested: it stayed unset). Values placed in `.env` / `.env.test` are only
> honored under the nested `GROUP__FIELD` names (for example
> `AUTH__API_KEY`, `ML__PREDICTION_MIN_SALARY`, `PATHS__CANONICAL_JOBS_PATH`),
> which is a different spelling from the one in `.env.example`. Export the
> flat names (or use a tool such as direnv) before starting the app. Tracked
> as TD-ENV-01.

| `APP_ENV` value | File loaded | Use case |
|---|---|---|
| unset / `development` | `.env` (gitignored) | local development |
| `testing` | `.env.test` | test suite |
| `production` | none — real env vars only | any real deployment |

## Settings reference (Stories 2b–2d — models, shared paths, pipeline; freshly reimplemented)

See `docs/adr/ADR-002` (a reconstructed record) for why the two salary-floor
settings below are independent rather than merged.

### `MODEL_ARTIFACT_PATH` (`paths.model_artifact_path`)
- **Purpose:** location of the trained salary model artifact (`.joblib`).
- **Owner:** ML/models domain.
- **Used by:** `models/salary_model.py` (reads, to serve predictions), `models/train_salary_model.py` (writes, after training).
- **Why it exists:** previously two independent `os.path.dirname(__file__)`-based hardcodes of the same path (TD-CFG-03) — a single source of truth prevents them drifting apart if the artifact location ever changes.
- **Default:** `<project root>/models/artifacts/salary_model.joblib`.
- **Future considerations:** if artifacts are ever versioned (e.g. `salary_model_v2.joblib`) or moved to remote storage (S3, GCS), this is the one setting that changes.

### `CANONICAL_JOBS_PATH` (`paths.canonical_jobs_path`)
- **Purpose:** location of the processed training/dashboard dataset.
- **Owner:** shared between ML and data-pipeline domains.
- **Used by:** `backend/routers/health.py` (data-freshness check), `models/train_salary_model.py` (training data source), `data_pipeline/main.py` (writes this file; parent directory is created if missing), `frontend_streamlit/app.py` and `frontend_streamlit/pages/dashboard.py` (dashboard / status check).
- **Why it exists:** previously five independent hardcodes of the same path (TD-CFG-02). All five now read this setting (verified by grep of the current code on 2026-10-12; the only remaining literals are the default in `config/settings.py` and the Dockerfile `COPY`).
- **Default:** `<project root>/data/processed/canonical_jobs.csv`.
- **Future considerations:** the setting is read once per process (cached); a relative override resolves against the working directory, so prefer absolute paths.

### `ML_TRAINING_OUTLIER_FLOOR` (`ml.training_outlier_floor`)
- **Purpose:** floor for the IQR-based outlier filter applied to the derived `avg_salary` training target.
- **Owner:** ML training domain.
- **Used by:** `models/train_salary_model.py::_remove_salary_outliers()`.
- **Why it exists:** previously a bare literal (`5_000`) with no documentation of intent.
- **Why it is intentionally separate from `prediction_min_salary`:** operates on training data at training time, for statistical outlier suspicion — a different question from "is this live prediction sane to show a user." See ADR-002. Measured on the committed dataset (2026-10-12): the minimum `avg_salary` is $27,476 and the computed IQR lower bound is negative, so the 5,000 floor *is* the lower bound used, yet it removes **0** rows.
- **Default:** `5_000`.
- **Future considerations:** if the model is retrained on a dataset that includes legitimate very-low salaries (e.g. internships, stipends), this floor may need lowering or removing — re-run the empirical check in ADR-002 before assuming it's still safe.

### `ML_PREDICTION_MIN_SALARY` / `ML_PREDICTION_MAX_SALARY` (`ml.prediction_min_salary` / `ml.prediction_max_salary`)
- **Purpose:** defensive lower/upper clamp on the trained model's raw output before it's returned to an API caller.
- **Owner:** prediction-serving domain.
- **Used by:** `models/salary_model.py::SalaryModel.predict()`.
- **Why it exists:** previously bare literals (`10_000` / `1_000_000`) with no documentation of intent.
- **Why it is intentionally separate from `training_outlier_floor`:** protects live API output from a degenerate value, regardless of what happened during training — a different responsibility from statistical outlier removal on historical data. See ADR-002. In the sweeps re-run on 2026-10-12 against the committed artifact, no raw prediction fell outside `[10,000, 1,000,000]`, so the clamp is currently inert; it is kept as a safety net for a future model. Two sweeps give different ranges because they use different input sets: all 13 country categories the encoder knows (4,290 combinations) gave $26,477.55–$151,255.74; the 9 country categories `ca, de, gb, in, remote, uk, united kingdom, united states, us` (2,970 combinations) gave $32,147.11–$150,958.40. An earlier version of this document quoted "2,970 combinations, $32,147–$150,758"; the count and minimum reproduce with the 9-country set, but the maximum does not ($150,958.40 here, and no country subset yields $150,758), and the original sweep's inputs are unrecoverable. See ADR-002 section 1.3.
- **Default:** `10_000` / `1_000_000`.
- **Future considerations:** if the model is ever retrained and starts producing predictions near these bounds for legitimate inputs, that's a signal to re-run ADR-002's investigation, not to silently widen the clamp.

### `RAW_KAGGLE_JOBS_PATH`, `RAW_ONET_SKILLS_PATH`, `RAW_SALARY_SURVEY_PATH`, `RAW_STACKOVERFLOW_PATH` (`pipeline.raw_*_path`)
- **Purpose:** location of each raw input file read by the data-pipeline adapters.
- **Owner:** data-pipeline domain.
- **Used by:** `load()` in `data_pipeline/adapters/{kaggle_jobs,onet,salary_dataset,stackoverflow}_adapter.py`. An explicit `raw_path` argument to `load()` is used verbatim; otherwise the setting is resolved lazily at call time (never at import).
- **Defaults:** `<project root>/data/raw/{kaggle_job_postings.csv, onet_skills.txt, salary_survey.csv, stackoverflow_survey.csv}`.
- **Behavior note:** if the file does not exist, the adapter generates synthetic data (pre-existing behavior, unchanged). `data/raw/` is empty in this repository.
- **Not migrated (deliberately):** `data_pipeline/cleaning.py`'s `_SALARY_MIN_BOUND` / `_SALARY_MAX_BOUND` (5,000 / 1,000,000) remain module constants, and `models/ats_scoring.py` weights remain hardcoded (TD-ATS-01). The `sys.path.insert` / `ROOT` bootstraps in standalone-executable files also remain by design — they are what makes `config` importable.

## Settings reference (Story 2a)

| Name | Group | Description | Default | Required | Example | Used by | Security |
|---|---|---|---|---|---|---|---|
| `APP_ENV` | `app.environment` | Deployment profile; also selects which `.env.*` file loads | `development` | No | `production` | `config/loader.py` | None |
| `APP_TITLE` | `app.title` | FastAPI docs title | `AI Career Copilot API` | No | — | `backend/main.py` | None |
| `APP_VERSION` | `app.version` | FastAPI docs version | `1.1.0` | No | — | `backend/main.py` | None |
| `API_KEY` | `auth.api_key` | Shared secret for `X-API-Key` auth | *(unset — fail-open)* | No | `dev-local-key-change-me` | `backend/auth.py` | **Secret — never commit, never log** |
| `CORS_ALLOW_ORIGINS` | `cors.allow_origins` | Comma-separated allowed origins | `*` | No | `https://app.example.com,https://staging.example.com` | `backend/main.py` | Low — public info |

## Startup validation

`backend/main.py`'s startup event calls `config.validate_startup(settings)`
once, logs the full report, and raises `InvalidConfigurationError` (refusing
to start) if any `ERROR`-level issue is found. A missing `API_KEY` is a
`WARNING`, not an `ERROR` — see `docs/adr/ADR-001` for why authentication
is deliberately fail-open in this project.

## Status

Story 2a (this package, wired into `backend/auth.py` and `backend/main.py`
for auth/CORS/app-metadata) is complete. Stories 2b (models + shared paths),
2c (data pipeline) and 2d (frontend dataset path) are complete as **freshly
reimplemented** code (2026-10-12), covered by the current tests. The
`database`, `logging` and `feature_flags` groups remain empty placeholders —
see `docs/MODERNIZATION_BACKLOG.md`.

## Future design consideration (not scheduled)

The current `get_settings()` module-level singleton (cached with
`lru_cache`) fits this project's size today. If this evolves into a
larger multi-service architecture, evaluate replacing it with proper
dependency injection — e.g. FastAPI's `Depends(get_settings)` used
consistently at the route level, or a DI container — so settings can be
swapped per-request or per-test without a process-wide cache. Recorded
here for future evaluation only; not implemented.
