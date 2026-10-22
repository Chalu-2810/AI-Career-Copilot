# Modernization Backlog

> **Reconstruction note (2026-10-12).** Git history for these stories was lost in
> sandbox resets. Statuses below describe the current reconstructed tree. Stories
> 2b, 2c and 2d are **freshly reimplemented**, not recovered originals. Test counts
> from the original stories are labeled historical.

## Epic: API Hardening
| Story | Status |
|---|---|
| Story 1 — API Key Authentication | ✅ Complete |
| TD-ERR-01 / TD-ERR-02 / TD-ERR-03 — Exception-detail leaks (global handler, routers, Streamlit pages) | ✅ Resolved (Stories 6–8), evidenced by current code and `tests/integration/test_*error_handling.py`; original story history not recoverable |

## Epic: Quality & Testing Infrastructure
| Story | Status |
|---|---|
| Story 3 — Automated Pytest Regression Suite (`tests/`) | ✅ Complete — 60 tests at the time of Story 3 (historical); the suite is now 128 tests (107 fast), see `tests/README.md` |
| Story 4 — DevOps Baseline (Dockerfile + GitHub Actions CI) | ⚠️ Files present (`Dockerfile` restored from a surviving artifact; `.dockerignore` and `ci.yml` recreated 2026-10-12) — **Docker build and CI run both unverified**; see `docs/TECHNICAL_DEBT_REGISTER.md` (TD-DEVOPS-01) |

## Epic: Centralized Configuration & Environment Management
| Story | Status |
|---|---|
| Story 2a — Config package (`config/`), wired to `backend/auth.py` + `backend/main.py` (auth, CORS, app metadata) | ✅ Complete |
| Story 2b — Configuration Migration: Models and Shared Paths (`models/salary_model.py`, `models/train_salary_model.py`, `backend/routers/health.py`) | ✅ Complete — **freshly reimplemented 2026-10-12** (original lost); see reconstructed `docs/adr/ADR-002` for the salary-floor independence record |
| Story 2c — Configuration Migration: Data Pipeline (adapter raw-input paths, pipeline output path) | ✅ Complete — freshly implemented 2026-10-12. `data_pipeline/cleaning.py`'s salary bounds deliberately not migrated |
| Story 2d — Configuration Migration: Frontend (Streamlit) | ✅ Complete — freshly implemented 2026-10-12 (`frontend_streamlit/app.py`, `pages/dashboard.py` dataset path) |
| Candidate — Configuration Migration: ATS Scoring weights (`models/ats_scoring.py`, TD-ATS-01) | Newly identified during Story 2b's audit, not scoped yet |

## Open items identified during reconstruction (not scheduled)
| Item | Notes |
|---|---|
| Build the Docker image and run CI for real | Both unverified; see TD-DEVOPS-01 |
| Scikit-learn version skew | Artifact pickled with 1.9.0; installed 1.9.1; `requirements.txt` allows `>=1.4.0` (TD-DEP-03) |
| `.env` not loaded for flat variable names | Documented, behavior unchanged (TD-ENV-01) |
| Untrack the committed `venv/` | Not done (TD-GITREPO-01) |
| Commit the reconstructed work | Not done; awaiting an explicit decision on how to record it honestly (TD-REPO-02) |

## Future design considerations (recorded, not scheduled)
- **Dependency injection for configuration access** — if this project evolves into a larger multi-service architecture, evaluate replacing the `config.get_settings()` singleton-factory pattern with proper DI (e.g. FastAPI's `Depends(get_settings)` used consistently, or a DI container) so settings can be swapped per-request/per-test without module-level caching. Not implemented — recorded for future evaluation only, per explicit instruction not to build this now.
