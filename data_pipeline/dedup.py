"""Deduplication module: removes exact and near-duplicate job postings.

Improvements (v2):
- Fingerprint now includes country + experience_level to reduce false negatives
- Completeness score also counts skills and description presence
- Explicit sort stability for deterministic output
"""
from __future__ import annotations

import hashlib

import pandas as pd


def _completeness_score(row: pd.Series) -> int:
    """Higher is more complete. Used to pick the best record when deduping."""
    score = 0
    score += int(pd.notna(row.get("min_salary")) and row.get("min_salary", None) is not None)
    score += int(pd.notna(row.get("max_salary")) and row.get("max_salary", None) is not None)
    skills = row.get("skills", [])
    score += int(isinstance(skills, list) and len(skills) > 0)
    score += int(bool(str(row.get("description", "")).strip()))
    score += int(str(row.get("experience_level", "unknown")) != "unknown")
    return score


def _fingerprint(row: pd.Series) -> str:
    """Build a normalized fingerprint to catch near-duplicates across sources."""
    key = "|".join([
        str(row.get("title", "")).strip().lower(),
        str(row.get("company", "")).strip().lower(),
        str(row.get("location", "")).strip().lower(),
        str(row.get("country", "")).strip().lower(),
        str(row.get("experience_level", "")).strip().lower(),
    ])
    return hashlib.md5(key.encode("utf-8")).hexdigest()


def deduplicate(df: pd.DataFrame) -> pd.DataFrame:
    """Drop exact duplicate rows, then near-duplicates based on a fingerprint,
    keeping the row with the most complete information."""
    df = df.copy()

    # Step 1: exact dedup by (source, job_id)
    before = len(df)
    df = df.drop_duplicates(subset=["source", "job_id"]).reset_index(drop=True)

    # Step 2: near-dedup by fingerprint — keep most complete record
    df["_fingerprint"] = df.apply(_fingerprint, axis=1)
    df["_completeness"] = df.apply(_completeness_score, axis=1)

    df = (
        df.sort_values("_completeness", ascending=False, kind="stable")
        .drop_duplicates(subset=["_fingerprint"], keep="first")
        .drop(columns=["_fingerprint", "_completeness"])
        .reset_index(drop=True)
    )

    after = len(df)
    if before != after:
        print(f"  [dedup] removed {before - after} duplicates ({before} → {after})")

    return df
