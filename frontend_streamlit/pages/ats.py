"""ATS Resume Scorer page."""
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

st.set_page_config(page_title="ATS Resume Scorer", page_icon="📝", layout="wide")

st.markdown("""
<style>
    .score-badge-high{background:#27ae60;color:white;padding:4px 14px;border-radius:20px;font-weight:700;font-size:1.1rem;}
    .score-badge-mid {background:#f39c12;color:white;padding:4px 14px;border-radius:20px;font-weight:700;font-size:1.1rem;}
    .score-badge-low {background:#e74c3c;color:white;padding:4px 14px;border-radius:20px;font-weight:700;font-size:1.1rem;}
    .tip-box  {background:#eaf4ff;border-left:4px solid #4f8ef7;padding:10px 14px;border-radius:6px;margin:4px 0;}
    .skill-chip{display:inline-block;background:#e8f5e9;color:#2e7d32;border-radius:12px;padding:2px 10px;margin:2px;font-size:.85rem;}
    .miss-chip {display:inline-block;background:#fff3e0;color:#e65100;border-radius:12px;padding:2px 10px;margin:2px;font-size:.85rem;}
</style>
""", unsafe_allow_html=True)

st.title("📝 ATS Resume Scorer")
st.caption("Score your resume against a job description across keyword match, formatting, and experience.")

col1, col2 = st.columns(2)
with col1:
    st.subheader("Your Resume")
    upload_tab, paste_tab = st.tabs(["📎 Upload .txt", "✏️ Paste text"])
    resume_text = ""
    with upload_tab:
        uploaded = st.file_uploader("Upload resume (.txt)", type=["txt"], label_visibility="collapsed")
        if uploaded:
            resume_text = uploaded.read().decode("utf-8", errors="ignore")
            st.success(f"Loaded: {uploaded.name} ({len(resume_text):,} chars)")
    with paste_tab:
        pasted = st.text_area("Resume text", height=260, placeholder="Paste your resume here…", label_visibility="collapsed")
        if pasted.strip():
            resume_text = pasted

with col2:
    st.subheader("Job Description")
    job_description = st.text_area("Job description", height=300, placeholder="Paste the job posting here…", label_visibility="collapsed")

if st.button("🚀 Score My Resume", type="primary", use_container_width=True):
    if not resume_text.strip():
        st.error("Please provide resume text (upload or paste).")
    elif not job_description.strip():
        st.error("Please paste a job description.")
    else:
        with st.spinner("Analyzing resume…"):
            try:
                from models.ats_scoring import score_resume
                result = score_resume(resume_text, job_description)
            except Exception:
                logger.exception("ATS scoring failed")
                st.error("Something went wrong while scoring this resume. Please try again.")
                st.stop()

        overall = result.overall_score
        badge = "score-badge-high" if overall >= 70 else ("score-badge-mid" if overall >= 45 else "score-badge-low")
        label  = "Strong Match 🟢" if overall >= 70 else ("Partial Match 🟡" if overall >= 45 else "Weak Match 🔴")

        st.divider()
        cs, cl = st.columns([1,3])
        cs.markdown(f'<span class="{badge}">{overall:.0f} / 100</span>', unsafe_allow_html=True)
        cl.markdown(f"**{label}**")

        if _PLOTLY:
            fig = go.Figure(go.Indicator(
                mode="gauge+number", value=overall,
                domain={"x":[0,1],"y":[0,1]},
                gauge={"axis":{"range":[0,100]},
                       "bar":{"color":"#27ae60" if overall>=70 else ("#f39c12" if overall>=45 else "#e74c3c")},
                       "steps":[{"range":[0,45],"color":"#fdecea"},{"range":[45,70],"color":"#fff8e1"},{"range":[70,100],"color":"#e8f5e9"}]},
            ))
            fig.update_layout(height=220, margin=dict(t=10,b=10,l=20,r=20))
            st.plotly_chart(fig, use_container_width=True)

        c1, c2, c3 = st.columns(3)
        c1.metric("🔑 Keyword Match",    f"{result.keyword_score:.0f}/100")
        c2.metric("📐 Formatting",       f"{result.formatting_score:.0f}/100")
        c3.metric("🕐 Experience Match", f"{result.experience_score:.0f}/100")

        cm, cmiss = st.columns(2)
        with cm:
            st.markdown("**✅ Matched Skills**")
            if result.matched_skills:
                st.markdown(" ".join(f'<span class="skill-chip">{s}</span>' for s in result.matched_skills), unsafe_allow_html=True)
            else:
                st.caption("None found.")
        with cmiss:
            st.markdown("**⚠️ Missing Skills**")
            hi = set(result.high_impact_missing)
            if result.missing_skills:
                st.markdown(" ".join(f'<span class="miss-chip">{"🔥 " if s in hi else ""}{s}</span>' for s in result.missing_skills), unsafe_allow_html=True)
                if hi:
                    st.caption("🔥 = high-demand skill")
            else:
                st.success("No critical skills missing!")

        if result.suggestions:
            st.markdown("**💡 Improvement Suggestions**")
            for tip in result.suggestions:
                st.markdown(f'<div class="tip-box">{tip}</div>', unsafe_allow_html=True)
