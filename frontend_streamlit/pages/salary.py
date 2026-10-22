"""Salary Predictor page."""
from __future__ import annotations
import logging
import os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import streamlit as st

logger = logging.getLogger(__name__)

if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

try:
    import plotly.graph_objects as go
    _PLOTLY = True
except ImportError:
    _PLOTLY = False

st.set_page_config(page_title="Salary Predictor", page_icon="💰", layout="wide")

st.markdown("""
<style>
    .salary-card{background:linear-gradient(135deg,#f0f8ff,#e8f5e9);border-radius:12px;
        padding:24px 28px;text-align:center;border:1px solid #c8e6c9;margin:12px 0;}
    .salary-main {font-size:2.4rem;font-weight:800;color:#2e7d32;}
    .salary-range{font-size:1rem;color:#555;margin-top:4px;}
    .model-badge {background:#e3f2fd;color:#1565c0;border-radius:8px;padding:2px 10px;font-size:.8rem;}
</style>
""", unsafe_allow_html=True)

st.title("💰 Salary Predictor")
st.caption("Get an estimated annual salary range based on role, location, and experience.")

_COUNTRIES = ["US","GB","DE","CA","IN","AU","FR","NL","SG","Remote"]

with st.form("salary_form"):
    c1, c2 = st.columns(2)
    with c1:
        title = st.text_input("Job Title", value="Data Scientist")
        experience_level = st.selectbox("Experience Level", ["entry","mid","senior","lead"], index=1)
    with c2:
        country = st.selectbox("Country / Region", _COUNTRIES)
        employment_type = st.selectbox("Employment Type", ["full_time","part_time","contract","freelance"])
    remote = st.checkbox("🌐 Remote role", value=False)
    submitted = st.form_submit_button("📊 Predict Salary", type="primary", use_container_width=True)

if submitted:
    with st.spinner("Calculating salary estimate…"):
        try:
            from models.salary_model import get_model
            result = get_model().predict(title, country, experience_level, employment_type, remote)
        except Exception:
            logger.exception("Salary prediction failed")
            st.error("Something went wrong while calculating this estimate. Please try again.")
            st.stop()

    pred  = result["predicted_salary"]
    low   = result.get("salary_range_low")  or pred * 0.88
    high  = result.get("salary_range_high") or pred * 1.12
    mtype = result.get("model_used", "unknown")

    st.markdown(f"""
    <div class="salary-card">
        <div class="salary-main">${pred:,.0f} / yr</div>
        <div class="salary-range">Range: ${low:,.0f} – ${high:,.0f}</div>
        <br/><span class="model-badge">Model: {mtype}</span>
    </div>
    """, unsafe_allow_html=True)

    if _PLOTLY:
        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=["Low","Predicted","High"], y=[low, pred, high],
            marker_color=["#90caf9","#1565c0","#90caf9"],
            text=[f"${v:,.0f}" for v in [low, pred, high]],
            textposition="outside",
        ))
        fig.update_layout(title=f"{title} · {experience_level.title()} · {country}",
                          yaxis_title="Annual Salary (USD)", height=300,
                          margin=dict(t=40,b=20), showlegend=False)
        st.plotly_chart(fig, use_container_width=True)

    if mtype == "heuristic_fallback":
        st.info("ℹ️ Using heuristic estimate. Add real salary data and retrain for higher accuracy.")
    st.caption("⚠️ Estimates are based on aggregated market data. Actual compensation varies.")
