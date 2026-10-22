"""AI Career Copilot — Streamlit Cloud entry point."""
from __future__ import annotations

import logging
import os
import sys

# ── Path fix: works on Streamlit Cloud AND locally ────────────────────────────
# __file__ = .../frontend_streamlit/app.py
# We need the project root = parent of frontend_streamlit/
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import streamlit as st

from config import get_settings  # noqa: E402

logger = logging.getLogger(__name__)

# Uses the same guarded-handler pattern established in backend/auth.py,
# backend/main.py, and backend/routers/*.py, applied here for
# consistency. Note on actual runtime behavior: because Streamlit
# executes this file (and frontend_streamlit/pages/salary.py and
# ats.py) as a top-level script, __name__ is "__main__" in each case —
# so all three end up referencing the SAME "__main__" logger at
# runtime, not three independent per-file loggers. The `if not
# logger.handlers` guard below correctly prevents duplicate handlers
# from being attached; logging still functions correctly (the right
# messages are captured at the right level), it's just one shared
# logger/handler across the three files rather than three distinct
# ones. Server-side here means the terminal/log output of the process
# running `streamlit run` — visible to whoever operates the app, never
# to the browser client.
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

st.set_page_config(
    page_title="AI Career Copilot",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    [data-testid="stSidebar"] { background-color: #1a1f36; }
    [data-testid="stSidebar"] * { color: #e8eaf6 !important; }
    .nav-card {
        background: #f8f9fa;
        border-radius: 10px;
        padding: 20px;
        border-left: 4px solid #4f8ef7;
        height: 100%;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("# 🧭 AI Career Copilot")
st.markdown("**Job Market Intelligence & Resume Analysis Platform**")
st.divider()

# ── System Status ──────────────────────────────────────────────────────────────
DATA_PATH = str(get_settings().paths.canonical_jobs_path)

col1, col2, col3 = st.columns(3)

with col1:
    if os.path.exists(DATA_PATH):
        st.success("✅ Pipeline Data: Available")
    else:
        st.warning("⚠️ Pipeline Data: Missing")

with col2:
    try:
        from models.salary_model import get_model
        m = get_model()
        label = "LightGBM" if m.is_trained else "Heuristic fallback"
        st.info(f"ℹ️ Salary Model: {label}")
    except Exception:
        # Client-facing (Streamlit UI) message is intentionally generic —
        # see the new frontend exception-disclosure debt item recorded
        # for this fix. Full detail is logged server-side only.
        logger.exception("Salary model status check failed")
        st.error("❌ Salary Model: unavailable")

with col3:
    try:
        from models.ats_scoring import score_resume  # noqa: F401
        st.success("✅ ATS Engine: Ready")
    except Exception:
        logger.exception("ATS engine status check failed")
        st.error("❌ ATS Engine: unavailable")

st.divider()

# ── Navigation Cards ───────────────────────────────────────────────────────────
st.markdown("### 🗺️ Navigate to a Module")
nav1, nav2, nav3 = st.columns(3)

with nav1:
    st.markdown("""
    <div class="nav-card">
    <h4>📊 Job Market Dashboard</h4>
    Explore aggregated job postings — salary distributions, top titles,
    in-demand skills, and experience level breakdown.
    <br/><br/>
    👉 <b>Select 'Dashboard' from the sidebar</b>
    </div>
    """, unsafe_allow_html=True)

with nav2:
    st.markdown("""
    <div class="nav-card">
    <h4>📝 ATS Resume Scorer</h4>
    Upload or paste your resume and a job description.
    Get a keyword match score, formatting feedback, and improvement tips.
    <br/><br/>
    👉 <b>Select 'Ats' from the sidebar</b>
    </div>
    """, unsafe_allow_html=True)

with nav3:
    st.markdown("""
    <div class="nav-card">
    <h4>💰 Salary Predictor</h4>
    Predict an annual salary range for any role, location, and experience level.
    <br/><br/>
    👉 <b>Select 'Salary' from the sidebar</b>
    </div>
    """, unsafe_allow_html=True)

st.divider()
st.caption("AI Career Copilot v1.1.0 · Powered by Streamlit")
