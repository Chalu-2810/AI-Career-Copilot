# AI Career Copilot
DEMO : https://ai-career-copilot-5ur5aqkifbp8al3luvbq5r.streamlit.app/

An end-to-end ML application for job seekers: salary prediction, ATS resume scoring, and resume upload, served through a FastAPI backend with a Streamlit UI. Originally built as a data pipeline + ML + web app demo, then taken through a deliberate, incrementally-reviewed modernization effort (documented in full in [`docs/ENGINEERING_JOURNAL.md`](docs/ENGINEERING_JOURNAL.md)) covering authentication, configuration architecture, automated testing, and container/CI hardening.

> **Project provenance (read this first).** The original Git history for the modernization
> stories and several working files were lost in repeated sandbox resets. The current tree was
> rebuilt on 2026-10-12 from the original upload plus surviving artifacts; **Stories 2b–2d
> (configuration migration of models, data pipeline and frontend paths) were freshly
> reimplemented from their documented requirements, not recovered**, and `.gitignore`,
> `.dockerignore`, `.env.example`, `.github/workflows/ci.yml` and ADR-002 were recreated.
> Nothing here has been committed since the rebuild. Details: the Engineering Journal and
> `docs/TECHNICAL_DEBT_REGISTER.md` (TD-REPO-02).

## Problem → Solution

Job seekers lack quick, data-driven feedback on two questions: *"Is my resume going to pass an ATS filter?"* and *"Is this salary offer/range reasonable for my role, location, and experience?"* This project answers both from a single API and UI: a rule-based ATS scorer with skill-gap detection, and a trained regression model (LightGBM, with a heuristic fallback) for salary estimation.

## Architecture

```
frontend_streamlit/   Streamlit UI — imports models/ directly in-process
                       (does not call the HTTP API — see Limitations below)

backend/               FastAPI HTTP API
    main.py             App factory, CORS, startup config validation
    auth.py              X-API-Key dependency (constant-time compare)
    routers/              health (public), resume, ats, salary (API-key protected)

config/                 Centralized configuration package
    base.py               Framework-agnostic Protocol interface
    settings.py             Pydantic implementation (the only file that imports Pydantic)
    loader.py                 Cached settings factory, environment-file selection
    validators.py               Startup validation (fails closed on invalid config)

models/                 ML layer: salary regression model + trainer, ATS scorer, skill extractor
data_pipeline/          ETL: raw data adapters -> cleaning -> dedup -> validation -> canonical dataset
```

The backend depends on `config/`; `models/`, `data_pipeline/` and `frontend_streamlit/` also read their file paths (and, for `models/`, salary thresholds) from `config/`. Not migrated: `data_pipeline/cleaning.py`'s salary bounds, the ATS scoring weights, and the `sys.path` bootstraps in standalone scripts — see Limitations.

## Features

- **Salary prediction** — LightGBM regression over title, country, experience level, employment type, and remote status, with a heuristic fallback when no trained artifact is available.
- **ATS resume scoring** — rule-based keyword coverage, formatting checks, and high-impact skill-gap detection.
- **Resume upload** — `.txt`/`.pdf` parsing with per-page error isolation.
- **API key authentication** on all state-changing endpoints, with `/health` intentionally public.
- **Centralized, validated configuration** — a Protocol-based settings system with environment-variable overrides and fail-closed startup validation for structurally invalid config.

## Engineering highlights

- **Authentication design, documented as a decision, not just code** — [`ADR-001`](docs/adr/ADR-001-api-key-authentication.md) explains why a static API key was chosen over JWT/OAuth2 at this stage, including the explicit fail-open policy when no key is configured (a deliberate development-convenience trade-off, not an oversight).
- **Salary floors kept independent, with measurements** — two salary-floor constants (5,000 vs 10,000) look alike but act on different values at different times. [`ADR-002`](docs/adr/ADR-002-salary-floor-independence.md) documents that separation. It is a *reconstructed* ADR: the original decision record is lost, so it states what the current code and committed data/model verifiably show and lists what is unknown.
- **A persisted automated test suite** — 128 `pytest` tests (107 in the fast subset), split into unit and integration layers, with documented fixture-isolation bugs found and fixed during construction (see `tests/README.md` and the Engineering Journal). Last run 2026-10-12 against the reconstructed tree, locally on Python 3.12.3 and 3.13: all pass. Not yet run in CI or from a fresh clone.
- **Docker hardening with honest limits** — a non-root container user, a trimmed dependency set (excluding UI-only packages not needed by the API image), an explicitly-documented `libgomp1` system dependency for LightGBM, and a `HEALTHCHECK`. **The image has never been built or run** (no Docker daemon was available) — that distinction is preserved throughout this repository's documentation rather than glossed over.

## Tech stack

FastAPI, Pydantic / Pydantic Settings, scikit-learn, LightGBM, pandas, Streamlit, pytest, Docker, GitHub Actions.

## Quick start

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

uvicorn backend.main:app --reload --port 8000   # API: http://localhost:8000/docs
streamlit run frontend_streamlit/app.py          # UI (separate terminal)
```

Full setup, environment variables, and Docker instructions: [`HOW_TO_RUN.md`](HOW_TO_RUN.md).

## Testing

```bash
pip install -r requirements-dev.txt
pytest                    # full suite
pytest -m "not slow"      # fast subset (excludes real-artifact-loading tests)
```

128 tests (107 fast, 21 `slow`), passing on 2026-10-12 in local virtual environments on Python 3.12.3 and 3.13 (not CI, not a fresh clone). Of these, 37 tests covering the data-pipeline and frontend path migration were freshly written during the reconstruction. Suite structure and fixture design: [`tests/README.md`](tests/README.md).

## Docker & CI

A `Dockerfile`, a `.dockerignore` and `.github/workflows/ci.yml` exist. **Neither has been run**: no `docker build`/`docker run` has ever been executed (the sandbox has a Docker CLI but no daemon), and the CI workflow has never run on a GitHub Actions runner. What *was* checked locally: the workflow's YAML parses, and every command in it (pyflakes, pycodestyle, mypy, `pytest -m "not slow"`, `pytest`) passes on Python 3.12.3 and 3.13; the `.dockerignore` rules were simulated (not a build) and do not exclude any file the Dockerfile copies. `.dockerignore` and `ci.yml` are recreations — the originals were lost. Earlier records describing a manual step-by-step replication of the Docker install/run sequence could not be re-verified after the reconstruction. Not claimed: that the image builds, that CI is green, or that the project is production- or deployment-ready.

## Limitations

- **Synthetic data only.** The training dataset is small and synthetic; `data/raw/` (for real datasets) is currently empty.
- **Single shared API key**, no per-user identity or revocation (see ADR-001) — appropriate for the current single-service scope, not for a multi-tenant product.
- **Docker and CI are unverified** — never built, never run (see above).
- **Environment files:** the flat variable names in `.env.example` (e.g. `API_KEY`) are read from the real process environment only; a `.env` file is not auto-loaded for them (see `config/README.md`).
- **Scikit-learn version skew:** the committed model artifact was pickled with scikit-learn 1.9.0 while `requirements.txt` allows `>=1.4.0` (1.9.1 was installed in the test environments); loading emits `InconsistentVersionWarning`. Unresolved (TD-DEP-03).
- **The repository's history tracks a Windows `venv/`** (about 20,084 files in the original upload's index). `.gitignore` now lists `venv/` but that does not untrack it; no `git rm --cached` has been performed (TD-GITREPO-01).
- **The Streamlit frontend calls the ML modules directly, in-process** — it does not go through the hardened FastAPI backend, so the auth/CORS/config work described above doesn't apply to traffic through the UI today.
- The exception-detail disclosure issues (global handler, routers, Streamlit pages) were addressed in Stories 6–8 (generic client messages, details logged server-side); regression tests exist in `tests/integration/test_*error_handling.py`. The history of those stories could not be recovered, so this is evidenced by the current code and tests only.

## Future work

Migrating the remaining hardcoded values (`data_pipeline/cleaning.py` salary bounds, ATS scoring weights) onto the configuration system only with explicit approval; resolving the scikit-learn version skew; untracking the committed `venv/`; actually building the Docker image and running CI; evaluating dependency injection for configuration access if the project grows into a multi-service architecture. Full backlog: [`docs/MODERNIZATION_BACKLOG.md`](docs/MODERNIZATION_BACKLOG.md) and [`docs/TECHNICAL_DEBT_REGISTER.md`](docs/TECHNICAL_DEBT_REGISTER.md).

## Engineering decisions I can discuss in an interview

1. **Why FastAPI?** — async-native, automatic OpenAPI docs, and a dependency-injection system that made the auth design (see below) clean to implement and later swap out.
2. **Why cache configuration in a process-wide singleton?** — configuration is read constantly (every request touches auth, some touch ML thresholds); re-parsing environment variables per call would be wasteful, and the trade-off (a restart is needed to pick up env changes) is documented as an intentional operational decision, not a limitation discovered by accident.
3. **Why fail-open authentication?** — this is a single-service backend without a deployment pipeline that guarantees a key is always injected; failing closed would mean the API refuses all requests the moment someone runs it locally without setting one. The trade-off is explicit in ADR-001, not silent.
4. **Why keep the two salary-floor settings independent instead of merging them?** — they govern different responsibilities (training-time outlier removal vs. serving-time output safety) acting on different values at different times (see the reconstructed ADR-002 for what is verifiable and what is unknown, including why the original rationale is not claimed). Merging them would hide that distinction from future maintainers.
5. **Why a fake model pipeline in tests instead of the real trained artifact?** — pinning exact floating-point predictions from a binary scikit-learn/LightGBM artifact is a classic source of CI flakiness across library patch versions. A stub with a controlled return value tests the actual logic that changed (clamping) without that fragility.
6. **Why does one test fixture use `importlib.reload`?** — `backend/main.py` builds its FastAPI app, CORS middleware, and settings once at import time. Testing "invalid config refuses to start" requires forcing that module-level code to run again; `importlib.reload` is used in exactly the handful of tests that need it, not as a general pattern.
7. **How was test isolation actually guaranteed, not just assumed?** — by finding and fixing two real bugs during construction: a fixture that eagerly started the app (and therefore cached settings) before a test could set its own environment variables, and `importlib.reload` state leaking into later tests via Python's module cache. Both are documented in `tests/README.md`.
8. **Why exclude Streamlit and Plotly from the API's Docker image?** — neither is imported anywhere in `backend/`, `config/`, or `models/` (verified by direct search); they exist solely for the separate frontend, which isn't in this image.
9. **Why does the image need `libgomp1`?** — LightGBM's compiled wheel links against the GNU OpenMP runtime for parallel tree building, which Debian's `-slim` base images don't include by default. Documented as a proactive, well-established fix — not confirmed against this exact image, since Docker itself wasn't available to build it.
10. **Why isn't Docker described as "verified" or "production-ready"?** — because it hasn't been built. Everything checkable without Docker was checked; claiming more than that would be inaccurate.
11. **Why do two files stay excluded from the mypy CI gate?** — they carry type errors that predate this modernization work entirely; gating CI on unrelated, pre-existing debt would make every future PR's CI status meaningless. The exclusion is explicit and documented in `mypy.ini`, not silent.
12. **Why does the Streamlit frontend call `models/` directly instead of the API?** — an architectural choice made before this modernization effort began; migrating it to call the now-hardened API is explicitly scoped as future work, not something assumed to already be true.

## Project structure

```
ai-career-copilot/
├── backend/               FastAPI app: auth, routers, schemas
├── config/                Centralized configuration package
├── models/                Salary model + trainer, ATS scorer, skill extractor
├── data_pipeline/         ETL: adapters, cleaning, dedup, validation
├── frontend_streamlit/    Streamlit UI
├── tests/                 pytest suite (unit + integration)
├── docs/                  Architecture, ADRs, engineering journal, backlog, debt register
├── Dockerfile, .dockerignore          (never built)
├── .gitignore, .env.example
├── .github/workflows/ci.yml           (never run on a runner)
└── scripts/run_all.sh     One-shot local startup (pipeline -> train -> backend -> frontend)
```
