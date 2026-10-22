# Engineering Journal: Modernizing AI Career Copilot

This is a case study of a four-story modernization effort applied to an existing FastAPI + Streamlit ML application. It's written as a narrative of the engineering decisions made, the evidence behind them, and — deliberately — the mistakes caught along the way, because catching and fixing them was part of the actual process, not something to hide from a case study about process.

> **Reconstruction note (2026-10-13).** This journal is a *historical narrative*; its text was
> written as each story finished and is preserved as that record. Afterwards the Git history and
> some working files were lost in sandbox resets, and the tree was rebuilt (see
> `docs/TECHNICAL_DEBT_REGISTER.md`, TD-REPO-02). Where a passage below states a figure, a
> verification, or a status that has since changed or could not be re-established, a bracketed
> *Reconstruction note* follows it. For current status, read the **Addendum** at the end.

## Starting point

Before this effort began, the project had a working data pipeline, a trained (or heuristically-backed) salary model, an ATS scorer, a FastAPI backend, and a Streamlit UI — captured in `SYSTEM_STATUS_REPORT.md`, preserved as a historical snapshot. At that point: no authentication on the API, no centralized configuration (values were hardcoded and, in a couple of cases, silently duplicated across files), no automated tests, and no containerization or CI. The code itself was reasonably clean; the gaps were entirely in the areas a production readiness review would flag first.

## Story 1: Authentication

The backend had zero access control — anyone reaching the host could call every endpoint. The obvious question was *which* authentication scheme, and the answer was deliberately conservative: a single static API key checked via constant-time comparison (`secrets.compare_digest`), rather than JWT or OAuth2. That choice is recorded in **ADR-001**, along with the reasoning: this is a single-service backend with no user model or database-backed identity system at all, so building JWT infrastructure would have meant inventing a user concept solely to support the auth layer — backwards from how the rest of the codebase evolved.

The design also made a specific, non-obvious call: **authentication fails open** when no key is configured, rather than refusing to start. That's a real trade-off, and it's documented as one — a portfolio project needs to run out of the box for a reviewer without requiring them to set an environment variable first, and the alternative (failing closed) would break that on first run. ADR-001 states plainly that this should be revisited before any real public deployment.

While implementing the CORS middleware alongside auth, a second, independent bug surfaced: the existing configuration combined `allow_origins=["*"]` with `allow_credentials=True` — a combination the Fetch/CORS specification forbids, since a wildcard origin cannot legally be paired with credentialed requests. Because nothing in the codebase actually used cookie-based credentials, the fix was straightforward: turn `allow_credentials` off. Story 1 also added a `.gitignore` — one didn't exist previously, meaning secrets or local artifacts had no structural protection from being committed by accident.

## Story 2: Centralized configuration

Story 2a introduced a `config/` package built around a **Protocol**, not a concrete Pydantic class, as the interface every other module depends on. The reasoning: if the underlying implementation is ever swapped (a YAML file, a secrets manager), the business modules that call `config.get_settings()` shouldn't need to change, because they never depended on Pydantic in the first place — they depended on a typed attribute contract. The concrete implementation lives in one file; every other file in the package has a single, separate responsibility (loading/caching, validation, exceptions).

Story 2b migrated model artifact paths and dataset paths into this system — mechanical work, mostly. But it also surfaced a real inconsistency: two hardcoded "salary floor" constants, one at 5,000 and one at 10,000, that looked like the same value having drifted apart. The instinct would be to pick one and move on. Instead, the investigation in **ADR-002** actually queried the dataset (minimum real salary: $27,476) and ran the trained model across every realistic input combination (minimum output: $32,147) — and found that *neither* constant was ever actually binding. They turned out to represent two genuinely different responsibilities — a training-time statistical outlier filter, and a serving-time output safety net — that happened to use similar round numbers by what looks like coincidence, not shared intent. The conclusion was to keep them independent, documented, and named for what they actually do, rather than merge them into a single value that would hide that distinction from the next person who touches this code.

*[Reconstruction note: the original investigation's outputs are not recoverable. Stories 2b–2d were later freshly reimplemented and ADR-002 was rewritten as a reconstructed record. Re-measured on 2026-10-12: minimum dataset salary $27,476 (reproduced); model sweeps gave a $26,477.55 minimum over all 13 encoder country categories and $32,147.11 over nine of them, so the "$32,147" figure above is reproducible only for that nine-country set. See ADR-002 sections 1.3 and 4.]*

A concrete bug was also caught and fixed during this story: a constructor check (`os.path.exists(artifact_path)`) was accidentally checking the raw, possibly-`None` parameter instead of the resolved instance attribute — a mistake that would have raised a `TypeError` the first time the model was instantiated with its default path. It was caught by actually running the code, not by review alone.

## Story 3: Automated testing

Before this story, every verification performed across Stories 1 and 2 had been manual — real, but ephemeral, run once during review and never persisted. Story 3 built a genuine `pytest` suite (60 tests at the time of Story 3; see the Addendum for the current count) specifically prioritizing regression protection for the work already done, with two explicit design constraints: tests should be deterministic and isolated, with no reliance on external services or shared mutable state, and pinning exact floating-point predictions from the trained model artifact was deliberately avoided — that's a well-known source of CI flakiness across library patch versions, so the clamp logic that Story 2b actually changed is tested against a controlled stub prediction instead.

Two real bugs were found while building the suite itself, not before it:

- A fixture that eagerly constructed and entered the FastAPI test client — which runs the app's startup event, which reads configuration — **before** a test's `monkeypatch.setenv()` call could take effect. Tests that set a custom API key were silently testing against the *previous* cached value. The fix was to make client construction lazy: set environment variables first, then build the client.
- A separate fixture, built around `importlib.reload` to force `backend/main.py`'s module-level app construction to run again (needed to test startup-time config validation), was found to leak its state into *later* tests via Python's module cache — one test's reloaded configuration would silently become the "default" for every subsequent test using the plain client fixture. The fix restores a pristine, pre-test-session snapshot of the app after every such test.

Both are documented in `tests/README.md`, in enough detail that a future contributor can recognize the same failure mode before reintroducing it.

The suite was then verified in a genuinely fresh environment — a clean virtual environment, a clean clone, with all inherited environment variables scrubbed — and that verification immediately caught something the sandbox development environment had been silently masking: **`fastapi` itself was never declared in `requirements.txt`**. The whole backend had been relying on it being present via some other installation path in every environment the project had run in so far. That's exactly the value of testing "from scratch" rather than "in the environment I already have" — a missing declaration like that is invisible until you actually remove every assumption. It was corrected with a properly bounded version constraint (`fastapi~=0.140.13`, not an unbounded floor), and the same clean-environment method also caught a second, smaller gap: `httpx2`, required by FastAPI's test client, was missing from the test-only dependency file.

## Story 4: Docker and CI

A Dockerfile and CI workflow were built with one explicit design constraint from the audit that preceded them: the existing documentation already contained full Docker Compose examples, but they were markdown text, not real files — and closer inspection showed they wouldn't have worked (they ran the data pipeline at *build time*, against a raw-data directory that's empty in this repository). The goal for Story 4 was that everything claimed would actually exist and be checked, not repeat that pattern with new content.

A follow-up hardening pass, prompted by a Principal Engineer-style review of the first draft, closed four concrete gaps: the image was installing the *entire* `requirements.txt`, including Streamlit and Plotly — packages never imported anywhere in the backend's own code, confirmed by direct search — so the install list was trimmed to only what `backend/`, `config/`, and `models/` actually use. The container ran as root, so a dedicated non-root user was added. LightGBM's compiled wheel depends on the GNU OpenMP runtime library, which Debian's minimal `-slim` base images don't include by default — `libgomp1` was added with a comment explaining the mechanism, not just the fix. And a `HEALTHCHECK` targeting the existing `/health` endpoint was added, using Python's own standard library rather than pulling in `curl` just for one check.

Trimming the dependency list immediately surfaced a second hidden dependency, the same way the Story 3 clean-environment check had: **`python-multipart`**, required by the resume-upload endpoint's file handling, had never been declared either — it had been silently supplied by Streamlit's own dependency tree the entire time. Removing Streamlit removed that safety net and the gap became visible on the very first test of the trimmed image. It was added to `requirements.txt` directly, as a genuine backend dependency, not a Docker-only fix.

Two smaller inconsistencies were also caught and corrected during review: a `runtime.txt` file (a Heroku-era convention, unrelated to anything built during this effort) declared Python 3.11, while the Dockerfile and CI had already standardized on 3.12 — reconciled to 3.12 rather than left as a silent contradiction. And an earlier description of the CI workflow's second job as "non-blocking" was corrected once it became clear that a GitHub Actions workflow file cannot, by itself, determine whether a job blocks a merge — that depends on branch protection settings configured in the repository, outside this file entirely. Saying otherwise would have been a small but real overclaim.

**What Story 4 does not claim**: Docker itself was never available in the environment this work was done in. Every Dockerfile instruction was manually replicated step by step — the exact `pip install`, the exact file copies, the exact `uvicorn` command, run and hit with real HTTP requests — but that is not the same thing as an actual `docker build`. That distinction is preserved deliberately throughout this project's documentation rather than rounded up to "verified."

*[Reconstruction note: the step-by-step replication described here is a historical claim; its evidence did not survive. After the reconstruction, `.dockerignore` and `.github/workflows/ci.yml` were recreated, and the `Dockerfile` was restored from an artifact. As of 2026-10-13 no `docker build` has been run (no Docker daemon is available) and the CI workflow has never run on GitHub Actions; both remain unverified. The CI commands were run locally on Python 3.12.3 and 3.13.]*

## What this process was actually optimizing for

Across all four stories, the pattern was the same: propose a change and its reasoning before writing code, implement the smallest version of it, verify by actually running things rather than asserting they'd work, and treat a discovered gap — a missing dependency, a fixture bug, a spec violation — as a normal, expected output of doing the verification properly, not a failure to hide. The two ADRs exist because two decisions (the auth model, the salary-floor split) had real trade-offs worth writing down for whoever reads this code next. The technical debt register and modernization backlog exist so that what's *deliberately* deferred (a second config-migration pass, an exception-handler fix, `venv/` accidentally being tracked in git) stays visible and prioritized rather than forgotten.

## What's next (as written at the end of Story 4 — historical; superseded by the Addendum)

The centralized configuration work is roughly half done — `backend/` and `models/` are migrated; `data_pipeline/` and `frontend_streamlit/` still hold their own hardcoded paths and constants, tracked as future stories. A global exception handler still returns more implementation detail in error responses than it should. And the Streamlit frontend, notably, doesn't call the hardened API at all — it imports the ML modules directly, a pre-existing architectural choice that predates this effort and remains an open item rather than an assumed non-issue. Full detail on all of the above: `docs/TECHNICAL_DEBT_REGISTER.md` and `docs/MODERNIZATION_BACKLOG.md`.

## Addendum (2026-10-13): current status after the reconstruction

Facts below were re-checked against the current tree on 2026-10-12/13.

- **What happened.** The Git history of Stories 1–10B and several working files were lost in repeated sandbox resets. The tree was rebuilt from the original upload plus surviving artifacts; nothing has been committed since (TD-REPO-02). A verified backup lives outside the repository.
- **Freshly reimplemented, not recovered:** the Story 2b, 2c and 2d configuration migration (models, data pipeline, frontend dataset path), their tests (37 new tests), and the `.gitignore`, `.dockerignore`, `.env.example`, `.github/workflows/ci.yml` and ADR-002 files. Restored from surviving artifacts: the auth work, the `config/` package of Story 2a, the Story 3 and 6–8 tests, the Dockerfile, and the documentation.
- **Configuration migration** is complete for data/artifact paths, the in-scope ML thresholds and the pipeline raw-input paths. Still hardcoded: `data_pipeline/cleaning.py` salary bounds, `models/ats_scoring.py` weights (TD-ATS-01), and the `sys.path` bootstraps.
- **The exception-handler leaks** mentioned under "What's next" were resolved in Stories 6–8 (TD-ERR-01/02/03). The Streamlit frontend still imports the ML modules directly rather than calling the API.
- **Tests:** 128 passing (107 fast, 21 slow) in local runs on Python 3.12.3 and 3.13; mypy, pyflakes and pycodestyle clean on the CI scope. The earlier "60 tests" figure is the Story 3 count.
- **Not verified:** Docker build/run, CI on a real runner, and any deployment. No production-readiness claim is made.
- **Open items:** `venv/` still tracked in Git (TD-GITREPO-01), scikit-learn 1.9.0-vs-1.9.1 artifact skew (TD-DEP-03), `.env` not applied to flat variable names (TD-ENV-01), and how to commit the reconstruction (TD-REPO-02).
