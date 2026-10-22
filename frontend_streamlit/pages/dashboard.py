"""Dashboard page."""
from __future__ import annotations
import os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pandas as pd
import streamlit as st

from config import get_settings  # noqa: E402

try:
    import plotly.express as px
    _PLOTLY = True
except ImportError:
    _PLOTLY = False

st.set_page_config(page_title="Job Market Dashboard", page_icon="📊", layout="wide")

st.markdown("""
<style>
    .section-header { font-size:1.1rem; font-weight:600; color:#2c3e50;
        margin-top:24px; margin-bottom:8px; border-bottom:2px solid #e9ecef; padding-bottom:4px; }
</style>
""", unsafe_allow_html=True)

st.title("📊 Job Market Intelligence Dashboard")

DATA_PATH = str(get_settings().paths.canonical_jobs_path)


@st.cache_data(show_spinner=False)
def load_data(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["skills"] = df["skills"].fillna("").apply(
        lambda s: [x.strip() for x in s.split(";") if x.strip()] if isinstance(s, str) else []
    )
    df["avg_salary"] = df[["min_salary", "max_salary"]].mean(axis=1)
    return df


if not os.path.exists(DATA_PATH):
    st.warning("⚠️ No processed dataset found. The data file is missing from the repository.")
    st.info("To fix: run `python data_pipeline/main.py` locally, commit `data/processed/canonical_jobs.csv` to git, and redeploy.")
    st.stop()

with st.spinner("Loading job market data…"):
    df = load_data(DATA_PATH)

# ── KPIs ──────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-header">📈 Key Metrics</div>', unsafe_allow_html=True)
k1, k2, k3, k4 = st.columns(4)
k1.metric("Total Postings",   f"{len(df):,}")
k2.metric("Unique Titles",    f"{df['title'].nunique():,}")
k3.metric("Data Sources",     f"{df['source'].nunique()}")
sal_df = df.dropna(subset=["avg_salary"])
k4.metric("Median Salary (USD)", f"${sal_df['avg_salary'].median():,.0f}" if not sal_df.empty else "N/A")

st.divider()

# ── Charts Row 1 ──────────────────────────────────────────────────────────────
col_a, col_b = st.columns(2)

with col_a:
    st.markdown('<div class="section-header">Postings by Source</div>', unsafe_allow_html=True)
    src = df["source"].value_counts().reset_index()
    src.columns = ["source", "count"]
    if _PLOTLY:
        fig = px.bar(src, x="source", y="count", color="source",
                     color_discrete_sequence=px.colors.qualitative.Set2,
                     labels={"count": "# Postings", "source": "Source"})
        fig.update_layout(showlegend=False, margin=dict(t=20,b=0), height=280)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.bar_chart(src.set_index("source"))

with col_b:
    st.markdown('<div class="section-header">Top 10 Job Titles</div>', unsafe_allow_html=True)
    tc = df["title"].value_counts().head(10).reset_index()
    tc.columns = ["title", "count"]
    if _PLOTLY:
        fig = px.bar(tc, x="count", y="title", orientation="h",
                     color_discrete_sequence=["#4f8ef7"],
                     labels={"count": "# Postings", "title": ""})
        fig.update_layout(margin=dict(t=20,b=0), height=280, yaxis={"categoryorder":"total ascending"})
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.bar_chart(tc.set_index("title"))

# ── Charts Row 2 ──────────────────────────────────────────────────────────────
col_c, col_d = st.columns(2)

with col_c:
    st.markdown('<div class="section-header">Avg Salary by Experience Level</div>', unsafe_allow_html=True)
    sal = df.dropna(subset=["avg_salary"])
    if not sal.empty:
        order = [l for l in ["entry","mid","senior","lead","unknown"] if l in sal["experience_level"].values]
        sg = sal.groupby("experience_level")["avg_salary"].mean().reindex(order).reset_index()
        sg.columns = ["level", "avg_salary"]
        if _PLOTLY:
            fig = px.bar(sg, x="level", y="avg_salary", color="level",
                         color_discrete_sequence=px.colors.sequential.Blues_r,
                         labels={"avg_salary":"Avg Salary (USD)","level":"Level"})
            fig.update_layout(showlegend=False, margin=dict(t=20,b=0), height=280)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.bar_chart(sg.set_index("level"))
    else:
        st.info("No salary data available.")

with col_d:
    st.markdown('<div class="section-header">Top 15 In-Demand Skills</div>', unsafe_allow_html=True)
    all_skills = [s for sl in df["skills"] for s in sl]
    if all_skills:
        sk = pd.Series(all_skills).value_counts().head(15).reset_index()
        sk.columns = ["skill", "count"]
        if _PLOTLY:
            fig = px.bar(sk, x="count", y="skill", orientation="h",
                         color_discrete_sequence=["#2ecc71"],
                         labels={"count":"Mentions","skill":""})
            fig.update_layout(margin=dict(t=20,b=0), height=320, yaxis={"categoryorder":"total ascending"})
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.bar_chart(sk.set_index("skill"))
    else:
        st.info("No skills data extracted yet.")

# ── Experience Distribution ───────────────────────────────────────────────────
st.markdown('<div class="section-header">Experience Level Distribution</div>', unsafe_allow_html=True)
ec = df["experience_level"].value_counts().reset_index()
ec.columns = ["level", "count"]
if _PLOTLY:
    fig = px.pie(ec, names="level", values="count",
                 color_discrete_sequence=px.colors.qualitative.Pastel, hole=0.4)
    fig.update_layout(margin=dict(t=20,b=0), height=260)
    st.plotly_chart(fig, use_container_width=True)
else:
    st.bar_chart(ec.set_index("level"))

# ── Raw Data ──────────────────────────────────────────────────────────────────
with st.expander("🗃️ View Raw Dataset"):
    disp = df.copy()
    disp["skills"] = disp["skills"].apply(lambda s: "; ".join(s) if isinstance(s, list) else "")
    st.dataframe(disp.drop(columns=["avg_salary"], errors="ignore"), use_container_width=True)
