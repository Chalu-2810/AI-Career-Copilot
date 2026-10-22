# FastAPI backend image only. No Streamlit frontend container — the
# existing frontend_streamlit/ imports models/ in-process rather than
# calling this API over HTTP (see docs/ARCHITECTURE.md), so containerizing
# it is a separate, unscoped concern, not part of Story 4.
FROM python:3.12-slim

# libgomp1 provides the GNU OpenMP runtime (libgomp.so.1) that compiled
# LightGBM wheels link against for parallel tree building. Debian's
# "-slim" variants strip most non-essential packages, and libgomp1 is not
# guaranteed present; without it, `import lightgbm` can fail at runtime
# with an ImportError/OSError about a missing shared library. This is a
# well-documented LightGBM-on-slim-Docker requirement (added proactively,
# based on that documented dependency — not confirmed against this exact
# image, since Docker is unavailable in this development environment;
# see Story 4's Final Review for what remains unverified).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Dedicated, unprivileged application user/group. Created before COPY so
# the --chown flags below can reference it directly.
RUN groupadd --system appuser && useradd --system --gid appuser --no-create-home appuser

WORKDIR /app

# Install dependencies first (better layer caching on rebuilds when only
# source code changes). requirements-dev.txt (pytest, etc.) is
# deliberately NOT installed here — it's test tooling, not a runtime
# dependency of the served API.
#
# Excludes streamlit, plotly, and pandera: verified (via grep across
# backend/, config/, models/) that none of the three are imported
# anywhere this image's code runs — they exist solely for
# frontend_streamlit/ and data_pipeline/, neither of which is in this
# image. Derived at build time from requirements.txt (not a second
# tracked file) so it can't silently drift out of sync with it.
COPY requirements.txt .
RUN grep -vE '^(streamlit|plotly|pandera)([><=~!].*)?$' requirements.txt > requirements-api.txt \
    && pip install --no-cache-dir -r requirements-api.txt

# Only what backend/ actually imports at runtime: its own code, the
# config package, and the models package (which includes the already-
# trained models/artifacts/salary_model.joblib checked into this repo).
# The processed dataset backend/routers/health.py checks for freshness
# is copied too. Raw data regeneration (data_pipeline/, data/raw/) is
# NOT performed at build time — data/raw/ is empty in this repository,
# so that step could not succeed; the API serves from what's already
# committed, exactly as it does when run outside Docker.
COPY --chown=appuser:appuser backend/ backend/
COPY --chown=appuser:appuser config/ config/
COPY --chown=appuser:appuser models/ models/
COPY --chown=appuser:appuser data/processed/canonical_jobs.csv data/processed/canonical_jobs.csv

USER appuser

EXPOSE 8000

# Targets the existing /health endpoint (unmodified — this only adds a
# check, it doesn't touch backend/routers/health.py or its response
# shape). Uses Python's stdlib urllib rather than curl/wget, neither of
# which is installed in this slim image and both of which would add
# another package just for this check.
# start-period=10s: gives the app time to finish its startup event
# (config validation + model pre-warm) before failed checks count against
# it. interval/timeout/retries are standard practical defaults for a
# lightweight HTTP check.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=4)" || exit 1

# No API_KEY is baked in here — per docs/adr/ADR-001, authentication is
# fail-open when API_KEY is unset. Set it via `docker run -e API_KEY=...`
# before exposing this container beyond local use.
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
