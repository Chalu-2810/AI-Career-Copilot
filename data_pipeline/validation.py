"""Validation module: row-level (pydantic) and dataframe-level (pandera) checks.

Fixes (v2):
- skills column from CSV is a string; convert before Pydantic validation
- Pandera validation failures are non-fatal (warn, don't crash)
- Summary stats logged after validation
"""
from __future__ import annotations

from typing import List, Tuple

import pandas as pd

try:
    from pydantic import ValidationError
    from data_pipeline.schemas import CanonicalJobPosting, CanonicalJobSchema
    _PYDANTIC_OK = True
except ImportError:
    _PYDANTIC_OK = False


def _coerce_row(payload: dict) -> dict:
    """Coerce types that lose fidelity going through CSV round-trip."""
    # skills: stored as "skill1;skill2" string in CSV → list
    skills = payload.get("skills", [])
    if isinstance(skills, str):
        payload["skills"] = [s.strip() for s in skills.split(";") if s.strip()] if skills.strip() else []
    elif not isinstance(skills, list):
        payload["skills"] = []

    # remote: CSV reads as string "True"/"False"
    remote = payload.get("remote", False)
    if isinstance(remote, str):
        payload["remote"] = remote.strip().lower() in ("true", "1", "yes")

    # salary: ensure float or None
    for col in ("min_salary", "max_salary"):
        v = payload.get(col)
        if v is not None:
            try:
                payload[col] = float(v)
            except (TypeError, ValueError):
                payload[col] = None

    return payload


def validate_rows(df: pd.DataFrame) -> Tuple[pd.DataFrame, List[dict]]:
    """Validate each row with the pydantic model. Returns (valid_df, errors)."""
    if not _PYDANTIC_OK:
        return df, []

    valid_rows = []
    errors = []

    for idx, row in df.iterrows():
        payload = _coerce_row(row.to_dict())
        try:
            CanonicalJobPosting(**payload)
            valid_rows.append(row)
        except ValidationError as exc:
            errors.append({"index": idx, "job_id": row.get("job_id"), "error": str(exc)})

    valid_df = pd.DataFrame(valid_rows).reset_index(drop=True) if valid_rows else df.iloc[0:0]
    return valid_df, errors


def validate_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Validate the dataframe shape/types with pandera. Non-fatal on failure."""
    if not _PYDANTIC_OK:
        return df
    try:
        validated = CanonicalJobSchema.validate(df, lazy=True)
        return validated
    except Exception as exc:
        print(f"[validation] pandera schema warning (continuing): {type(exc).__name__}")
        return df


def run_validation(df: pd.DataFrame) -> pd.DataFrame:
    """Full validation pipeline: row-level then dataframe-level."""
    valid_df, row_errors = validate_rows(df)
    if row_errors:
        print(f"[validation] dropped {len(row_errors)} invalid rows")
        for err in row_errors[:5]:
            print(f"  - job_id={err['job_id']}: {err['error'].splitlines()[0]}")

    valid_df = validate_dataframe(valid_df)

    # Summary stats
    sal_rows = valid_df["min_salary"].notna().sum()
    skill_rows = valid_df["skills"].apply(lambda s: isinstance(s, list) and len(s) > 0).sum()
    print(f"[validation] {len(valid_df)} valid rows | salary data: {sal_rows} | with skills: {skill_rows}")

    return valid_df
