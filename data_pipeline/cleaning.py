"""Data cleaning module: normalizes text, fills defaults, fixes salary ranges.

Fixes applied (v2):
- Use proper fillna chains instead of replace("") which misses NaN
- Guard against NaN leakage into salary columns after swap
- Stricter outlier filtering for salary values
- Consistent role mapping for experience_level
- Skills list normalization hardened against non-list inputs
"""
from __future__ import annotations

import re
from typing import Any

import pandas as pd

_WHITESPACE_RE = re.compile(r"\s+")

# Map raw experience strings to canonical 4 levels
_EXPERIENCE_MAP = {
    "en": "entry", "entry": "entry", "entry level": "entry", "junior": "entry",
    "mid": "mid", "mi": "mid", "intermediate": "mid", "mid level": "mid",
    "se": "senior", "senior": "senior", "sr": "senior", "sr.": "senior",
    "lead": "lead", "ex": "lead", "executive": "lead", "principal": "lead",
    "staff": "lead", "director": "lead",
}

# Reasonable annual salary bounds (USD)
_SALARY_MIN_BOUND = 5_000
_SALARY_MAX_BOUND = 1_000_000


def _clean_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    value = value.strip()
    value = _WHITESPACE_RE.sub(" ", value)
    return value


def _normalize_experience(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return "unknown"
    key = value.strip().lower()
    return _EXPERIENCE_MAP.get(key, "unknown")


def _norm_skills(skills: Any) -> list:
    """Normalize skills to a clean, deduplicated list of lowercase strings."""
    if isinstance(skills, list):
        return sorted({str(s).strip().lower() for s in skills if str(s).strip()})
    if isinstance(skills, str) and skills.strip():
        # Handle semicolon-separated string (from CSV round-trip)
        parts = skills.split(";")
        return sorted({p.strip().lower() for p in parts if p.strip()})
    return []


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Apply cleaning rules to a canonical-schema DataFrame and return a copy."""
    df = df.copy()

    # ── Text columns ─────────────────────────────────────────────────────────
    text_cols = ["title", "company", "location", "country", "description"]
    for col in text_cols:
        if col in df.columns:
            df[col] = df[col].apply(_clean_text)

    # Fill empty strings AND NaN with placeholder
    df["title"] = df["title"].replace("", "Unknown Title").fillna("Unknown Title")
    df["company"] = df["company"].replace("", "Unknown").fillna("Unknown")
    df["location"] = df["location"].replace("", "Unknown").fillna("Unknown")
    df["country"] = df["country"].replace("", "Unknown").fillna("Unknown")
    df["description"] = df["description"].fillna("")

    # ── Currency / categorical ────────────────────────────────────────────────
    df["currency"] = df["currency"].fillna("USD").replace("", "USD").str.upper().str.strip()

    df["experience_level"] = df["experience_level"].fillna("").apply(_normalize_experience)

    df["employment_type"] = (
        df["employment_type"]
        .fillna("full_time")
        .astype(str)
        .str.lower()
        .str.strip()
        .str.replace("-", "_", regex=False)
        .str.replace(" ", "_", regex=False)
        .replace("", "full_time")
    )

    # ── Remote flag ───────────────────────────────────────────────────────────
    if "remote" in df.columns:
        df["remote"] = df["remote"].astype(str).str.lower().isin(["true", "1", "yes", "remote"])

    # ── Skills ────────────────────────────────────────────────────────────────
    df["skills"] = df["skills"].apply(_norm_skills)

    # ── Salary ───────────────────────────────────────────────────────────────
    for col in ["min_salary", "max_salary"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        # Remove clearly out-of-range values
        df.loc[df[col] < _SALARY_MIN_BOUND, col] = pd.NA
        df.loc[df[col] > _SALARY_MAX_BOUND, col] = pd.NA

    # Swap if min > max
    swap_mask = (
        df["min_salary"].notna()
        & df["max_salary"].notna()
        & (df["min_salary"] > df["max_salary"])
    )
    df.loc[swap_mask, ["min_salary", "max_salary"]] = (
        df.loc[swap_mask, ["max_salary", "min_salary"]].values
    )

    # ── Drop degenerate rows ──────────────────────────────────────────────────
    df = df[df["title"].str.strip().str.len() > 0].reset_index(drop=True)

    return df
