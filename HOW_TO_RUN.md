# AI Career Copilot — Run & Deploy Guide

---

## Prerequisites

- Python 3.12 (`runtime.txt`; the test suite and CI commands were run locally on 3.12.3 and 3.13 — other versions are untested)
- Git (optional)
- ~500 MB disk space

---

## 1. Install Dependencies

```bash
cd ai-career-copilot
pip install -r requirements.txt
```

If LightGBM fails on Apple Silicon or older Linux, install it separately:
```bash
pip install lightgbm --prefer-binary
```

---

## 2. Run the Data Pipeline

This generates the processed dataset all modules depend on.

```bash
python data_pipeline/main.py
```

Expected output:
```
[pipeline] extracting from adapters...
  - kaggle_job_postings: 60 rows
  - salary_survey: 60 rows
  - stackoverflow_survey: 60 rows
  - onet: 5 rows
[pipeline] total raw rows: 185
[pipeline] after cleaning: 185
[pipeline] after dedup: 157
[pipeline] after validation: 157
[pipeline] wrote 157 rows to data/processed/canonical_jobs.csv
```

> Tip: Drop real CSVs into `data/raw/` first for accurate predictions.
> Supported filenames: `kaggle_job_postings.csv`, `salary_survey.csv`,
> `stackoverflow_survey.csv`, `onet_skills.txt`. Input locations can be
> overridden with `RAW_KAGGLE_JOBS_PATH`, `RAW_SALARY_SURVEY_PATH`,
> `RAW_STACKOVERFLOW_PATH`, `RAW_ONET_SKILLS_PATH`, and the output file with
> `CANONICAL_JOBS_PATH` (see `config/README.md`). This step rewrites the
> committed `data/processed/canonical_jobs.csv`; the model/dataset
> checksums recorded during reconstruction apply to the committed copy only.

---

## 3. Train the Salary Model

```bash
python models/train_salary_model.py
```

Expected output:
```
[train] training on N rows
[train] Test MAE: $12,000
[train] Test R²:  0.82
[train] saved model to models/artifacts/salary_model.joblib
```

> If you skip this step the API uses a heuristic fallback automatically.

---

## 4. Start the FastAPI Backend

```bash
uvicorn backend.main:app --reload --port 8000
```

Verify it's running:
```
http://localhost:8000/          → API info
http://localhost:8000/health    → system health JSON
http://localhost:8000/docs      → Swagger UI (interactive)
```

---

## 5. Start the Streamlit Frontend

Open a **second terminal**:

```bash
streamlit run frontend_streamlit/app.py
```

Opens at: `http://localhost:8501`

Use the sidebar to navigate between:
- **Dashboard** — job market charts
- **Ats** — ATS resume scorer
- **Salary** — salary predictor

---

## Quick Start (all-in-one)

```bash
# Terminal 1
pip install -r requirements.txt
python data_pipeline/main.py
python models/train_salary_model.py
uvicorn backend.main:app --port 8000

# Terminal 2
streamlit run frontend_streamlit/app.py
```

---

## Docker Deployment

A `Dockerfile` exists at the repo root for the FastAPI backend. **It has
never been built or run** (no Docker daemon was available when this
documentation was reconciled), so nothing below is verified end to end. There is no Streamlit frontend container — `frontend_streamlit/`
calls `models/` directly in-process rather than over HTTP (see
`docs/ARCHITECTURE.md`), so containerizing it is a separate, unscoped
concern.

The image installs from `requirements.txt` and copies `backend/`,
`config/`, `models/` (including the already-trained
`models/artifacts/salary_model.joblib`), and the already-processed
`data/processed/canonical_jobs.csv`. It does **not** run the data
pipeline or retrain the model at build time — `data/raw/` is empty in
this repository, so that step cannot succeed; the API serves from what's
already committed, exactly as it does outside Docker.

```bash
docker build -t ai-career-copilot-api .
docker run -p 8000:8000 ai-career-copilot-api

# with authentication enabled:
docker run -p 8000:8000 -e API_KEY=your-key-here ai-career-copilot-api
```

Verify it's working:
```bash
curl http://localhost:8000/health
```

Every environment variable in the Environment Variables section below
can be passed via `-e` the same way. See `Dockerfile` for the exact
build steps and `.dockerignore` for what's excluded from the build
context. `.dockerignore` was recreated after the original was lost; its
rules were checked by simulation against the files the Dockerfile copies,
not by a real build.

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `API_KEY` | *(unset)* | Shared secret required in the `X-API-Key` header on `/resume/upload`, `/ats/score`, `/salary/predict`. If unset, auth is disabled (dev-only). |
| `APP_ENV`, `APP_TITLE`, `APP_VERSION`, `CORS_ALLOW_ORIGINS` | see `config/README.md` | Application and CORS settings |
| `ML_TRAINING_OUTLIER_FLOOR`, `ML_PREDICTION_MIN_SALARY`, `ML_PREDICTION_MAX_SALARY` | `5000` / `10000` / `1000000` | Salary thresholds (see ADR-002) |
| `MODEL_ARTIFACT_PATH`, `CANONICAL_JOBS_PATH`, `RAW_KAGGLE_JOBS_PATH`, `RAW_ONET_SKILLS_PATH`, `RAW_SALARY_SURVEY_PATH`, `RAW_STACKOVERFLOW_PATH` | project-root-relative defaults | File locations |

`BACKEND_URL` and `PORT` appeared in earlier versions of this table but are
**not read by any code in this repository** (the Docker Compose setup they
referred to no longer exists); `uvicorn --port` is what sets the port.

Set in shell:
```bash
export API_KEY=dev-local-key-change-me
uvicorn backend.main:app --port 8000
```

> Note: the current `frontend_streamlit/` pages call the ML modules
> in-process (direct Python imports) rather than over HTTP, so `API_KEY`
> doesn't affect the Streamlit UI itself — it applies to direct callers of
> the FastAPI backend (`/docs`, curl, external clients, or a future
> Streamlit-over-HTTP refactor). The Streamlit pages do read the dataset
> location from `CANONICAL_JOBS_PATH` (default
> `data/processed/canonical_jobs.csv`).

---

## API Endpoints

| Method | Endpoint | Auth required | Description |
|--------|----------|----------------|-------------|
| GET | `/health` | No | System health check |
| POST | `/ats/score` | Yes | ATS resume scoring |
| POST | `/salary/predict` | Yes | Salary prediction |
| POST | `/resume/upload` | Yes | Upload .pdf or .txt resume |

---

## Authentication (API Key)

All endpoints except `/health` require an `X-API-Key` header matching the
`API_KEY` environment variable.

### Configure it

Configuration is centralized in the `config/` package (see
`config/README.md` for the full reference and `docs/adr/` for why it's
built this way). Copy the template to get started:
```bash
cp .env.example .env
```
Then edit `.env` (already covered by `.gitignore`, never commit it).
`.env.example` ships with only `APP_ENV=development` active and every other
variable commented out (including a placeholder `API_KEY`).

**Important — `.env` is not loaded for the flat variable names.** Verified by
experiment on the reconstructed tree: values such as `API_KEY`, `APP_TITLE`
or `ML_PREDICTION_MIN_SALARY` in a `.env` file are **ignored**; those names are
read from the real process environment only. (Pydantic does read nested
`GROUP__FIELD` names such as `AUTH__API_KEY` from `.env` — checked once by
hand on 2026-10-13, not covered by the test suite; see `config/README.md`.) Export the variables, then start the API:
```bash
set -a; source .env; set +a      # or: export API_KEY=...
uvicorn backend.main:app --reload --port 8000
```
`direnv` or a similar loader works too. Auto-loading these variables from
`.env` is not built into the project; changing that is a settings-behavior
change and has not been made.

Other settings available (all optional, all overridable via environment
variable — see `config/README.md` for defaults and validation rules):
`APP_ENV` (development/testing/production), `CORS_ALLOW_ORIGINS`
(comma-separated), `APP_TITLE`, `APP_VERSION`, plus the model-threshold and
file-path variables listed in the Environment Variables table. An invalid `APP_ENV` value
or an empty `CORS_ALLOW_ORIGINS` will cause the API to refuse to start,
with a clear error listing exactly what's wrong — this is deliberate
fail-closed behavior for structurally invalid configuration, distinct
from the fail-open behavior when `API_KEY` alone is simply unset.

### Example request and response

```bash
curl -X POST http://localhost:8000/ats/score \
  -H "X-API-Key: dev-local-key-change-me" \
  -H "Content-Type: application/json" \
  -d '{"resume_text": "Python, SQL, machine learning", "job_description": "Looking for Python and SQL skills"}'
```
```json
{"overall_score": 70.0, "keyword_score": 100.0, "formatting_score": 0.0, "experience_score": 100.0, "matched_skills": ["python", "sql"], "missing_skills": [], "suggestions": ["Add a professional email address.", "Add a phone number."], "high_impact_missing": []}
```
*(field list is fixed in `backend/schemas.py::ATSScoreResponse` — shown here verified against a live response, not illustrative)*

### Common authentication errors

| Response | Meaning | Fix |
|---|---|---|
| `401 {"detail": "Missing or invalid API key."}`, no header sent | You forgot the `X-API-Key` header | Add `-H "X-API-Key: <your key>"` to the request |
| `401 {"detail": "Missing or invalid API key."}`, header sent | Key doesn't match `API_KEY` on the server | Confirm you're using the same value the server was started with; check for typos/whitespace |
| Requests succeed with **no** key at all | `API_KEY` was never set on the server | Expected in local dev (auth intentionally disabled); set `API_KEY` before deploying anywhere reachable |
| `422 Unprocessable Entity` | Auth passed but the request body doesn't match the schema | Not an auth error — check the JSON body against `backend/schemas.py` |

### Troubleshooting

- **"It worked without a key, is that a bug?"** — No. If `API_KEY` isn't set in the server's environment, auth is disabled by design (see `backend/auth.py` docstring) and a `WARNING` is printed at startup. Check the server logs for that line.
- **"I set API_KEY but still get 401."** — Make sure you exported it in the *same shell/process* that runs `uvicorn`, not a different terminal. Restart uvicorn after changing it — settings are read once per process and cached (changing the environment of a running server has no effect), and a `.env` file is not auto-loaded for `API_KEY` (see above).
- **Streamlit pages don't need a key** — as of this build, `frontend_streamlit/` calls the ML modules directly in Python, not over HTTP, so nothing there is affected by `API_KEY`.
- **CORS preflight fails from a browser-based client** — `allow_origins` is currently `"*"` with `allow_credentials=False`; if you need cookie-based credentials later, you'll need an explicit origin list instead of the wildcard.

Example curl:
```bash
curl -X POST http://localhost:8000/salary/predict \
  -H "Content-Type: application/json" \
  -d '{"title":"Data Scientist","country":"US","experience_level":"senior","remote":true}'
```

---

## Running Tests

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest                    # full suite: 128 tests (2026-10-12 local run)
pytest -m "not slow"      # fast subset: 107 tests, excludes artifact-loading/reload/AppTest tests
```
See `tests/README.md` for the suite's structure and fixture design.

## Continuous Integration

`.github/workflows/ci.yml` (recreated after the original was lost) is
configured to run on every push/PR to `main` on Python 3.12: dependency
install (pip-cached), pyflakes, pycodestyle, mypy, and the fast test
subset in one job; a second job runs the full suite (including `slow`
tests). **It has never run on a GitHub Actions runner.** Its commands were
run locally on Python 3.12.3 and 3.13 and passed, which does not verify the
workflow itself (action versions, caching, runner behavior). Whether either job's result blocks a merge depends on this
repository's GitHub branch protection / required-status-check settings
(configured outside this file, not something the workflow YAML itself
controls). pyflakes and pycodestyle are scoped to `backend/auth.py`,
`backend/main.py`, `backend/routers`, `config/` and `tests/`; mypy runs over
`backend config models frontend_streamlit tests data_pipeline` (54 files).
Two modules with pre-existing type errors (`models.ats_scoring`,
`models.salary_model`) are excluded explicitly in `mypy.ini`, not silently.

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `ModuleNotFoundError: pydantic` | Run `pip install -r requirements.txt` |
| `ModuleNotFoundError: lightgbm` | Run `pip install lightgbm --prefer-binary` |
| `Cannot reach backend` from an external client | Start `uvicorn` first (step 4); the Streamlit UI itself does not call the backend |
| Dashboard shows "No data" | Run `python data_pipeline/main.py` first |
| Salary model shows "heuristic_fallback" | Run `python models/train_salary_model.py` |
| Port 8000 in use | `uvicorn backend.main:app --port 8001` |
