# 🟢 AI Career Copilot — System Status Report
**Hardening Sprint v2 | June 2026**

> **📌 Historical snapshot.** This report reflects the project's state as of the sprint above, *before* the Stories 1–4 modernization effort (API authentication, centralized configuration, automated testing, Docker/CI hardening). Several items below — notably "No authentication on FastAPI," the "no automated tests" note under Integration Integrity, and the 68/100 readiness score — are now out of date. Apart from this banner, the file is preserved unedited as a record of that point in time; it also predates the 2026-10-12 reconstruction of the project tree. For current status, see [`docs/ENGINEERING_JOURNAL.md`](docs/ENGINEERING_JOURNAL.md) and [`docs/TECHNICAL_DEBT_REGISTER.md`](docs/TECHNICAL_DEBT_REGISTER.md).

---

## ✅ What Is Stable (Pre-existing)

| Module | Status |
|--------|--------|
| Data pipeline orchestration (`data_pipeline/main.py`) | ✅ Stable |
| Canonical schema definition (`schemas.py`) | ✅ Stable |
| FastAPI entrypoint + CORS | ✅ Stable |
| Salary model wrapper + heuristic fallback | ✅ Stable |
| ATS scoring engine (rule-based) | ✅ Stable |
| All 4 data adapters (kaggle, salary, stackoverflow, onet) | ✅ Stable |
| Streamlit page routing | ✅ Stable |

---

## 🔧 Issues Found & Fixed

### Data Pipeline
| Issue | Fix Applied |
|-------|-------------|
| `replace("")` didn't catch NaN values in text columns | Replaced with `fillna().replace()` chains |
| `experience_level` raw values (e.g. `"SE"`, `"EN"`) passed through uncanonicalized | Added `_EXPERIENCE_MAP` dict in `cleaning.py` |
| Salary bounds not enforced (values of $0 or $999M could enter ML) | Added `_SALARY_MIN_BOUND` / `_SALARY_MAX_BOUND` hard clamps |
| Skills in CSV were serialized as `"python;sql"` string but Pydantic expected `list` | Fixed `_coerce_row()` in `validation.py` — splits on `;` before validation |
| Dedup fingerprint only used title+company+location — country/experience ignored | Added country + experience_level to fingerprint; completeness score expanded |

### ML Models
| Issue | Fix Applied |
|-------|-------------|
| `salary_model.py` response key named `"model"` — shadows Pydantic `BaseModel.model` | Renamed to `"model_used"` throughout model + schema + router |
| Salary model features didn't include country multipliers (all countries treated equally) | Added `_COUNTRY_MULTIPLIER` to heuristic; `title_normalized` feature replaces raw title |
| `min_child_samples=2` caused severe overfitting on small dataset | Increased to `10`; added `reg_alpha`, `reg_lambda` regularization |
| No outlier removal before training — extreme salaries skewed predictions | Added IQR-based (p5–p95) outlier removal in `train_salary_model.py` |
| ATS keyword score used raw coverage — all skills treated equally | Switched to `weighted_coverage` (high-demand skills count 2x) |
| ATS suggestions could contain duplicates | Added deduplication pass before returning |
| ATS result missing explainability tier | Added `high_impact_missing` field — flags high-demand skills specifically |
| Skill extraction used substring match — "cv" matched inside "coverage" | Replaced with word-boundary regex match |

### Backend / API
| Issue | Fix Applied |
|-------|-------------|
| No HTTP 500 global handler — unhandled exceptions returned cryptic ASGI errors | Added `@app.exception_handler(Exception)` global handler |
| No request body size validation | Added `max_length` constraints on all string fields in `schemas.py` |
| No MIME/size check on file upload | Added 2MB size limit + per-page PDF error isolation in `resume.py` |
| `SalaryPredictResponse` missing range fields | Added `salary_range_low` / `salary_range_high` to response model |
| `ATSScoreResponse` missing high-impact field | Added `high_impact_missing: List[str]` field |
| Health endpoint didn't report model type | Added `salary_model_type` field to `HealthResponse` |
| Startup cold-load of model could silently fail | Added `@app.on_event("startup")` model pre-warm with logged warning |

### Streamlit UI
| Issue | Fix Applied |
|-------|-------------|
| Dashboard showed raw NaN in skills column | Skills column parsed from `;`-separated string on load |
| KPI cards had no 4th metric (median salary) | Added median salary KPI card |
| All charts used basic `st.bar_chart` — low readability | Upgraded to Plotly charts with color, labels, sorted axes |
| No skills chart in dashboard | Added Top 15 In-Demand Skills bar chart |
| No experience level distribution | Added donut chart for experience level breakdown |
| ATS page had no file upload | Added `.txt` upload tab alongside paste tab |
| ATS page had no visual score indicator | Added Plotly gauge chart + color-coded badge |
| ATS missing skills had no priority differentiation | High-impact skills shown with 🔥 indicator |
| Salary page showed only single number | Now shows range card + plotly bar (low/mid/high) |
| No backend health status on landing page | `app.py` now pings `/health` and shows live status indicators |
| No loading spinners | `st.spinner()` added on all API calls |
| Error messages were generic | Specific errors for ConnectionError vs HTTPError |

---

## ⚠️ Remaining Risks

| Risk | Severity | Note |
|------|----------|------|
| LightGBM not installed in production env | Medium | Heuristic fallback active; salary predictions less accurate. Install: `pip install lightgbm` |
| Dataset is 100% synthetic (118 rows) | Medium | Real CSVs should be placed at `data/raw/`. Model accuracy improves significantly with real data. |
| No authentication on FastAPI | Low-Medium | Acceptable for staging/internal; add API key middleware before public exposure |
| Streamlit `set_page_config` called in each page file | Low | Works in Streamlit ≥1.10 multi-page apps; safe to leave |
| No persistent storage for resume scoring history | Low | Sessions are stateless — acceptable for MVP |

---

## 🎯 Production Readiness Score

**68 / 100**

| Dimension | Score |
|-----------|-------|
| Data quality | 72/100 (synthetic only; pipeline logic solid) |
| ML model quality | 60/100 (heuristic fallback; needs real data + LightGBM) |
| API stability | 80/100 (error handling, validation, no auth yet) |
| UI/UX | 75/100 (SaaS-grade charts; mobile not tested) |
| Integration integrity | 70/100 (end-to-end chain verified; no automated tests) |

---

## 🚀 Next Phase Recommendation

### → **Deployment Hardening**

Rationale: The code is now stable and the architecture is clean. The most impactful next step is:
1. Add real training data (Kaggle salary datasets → `data/raw/`)
2. Install LightGBM and retrain the model
3. Add API key authentication
4. Containerize with Docker Compose (FastAPI + Streamlit)
5. Set up GitHub Actions CI with a basic pytest smoke test suite

This converts the staging MVP into a deployable product without touching the ML architecture.
