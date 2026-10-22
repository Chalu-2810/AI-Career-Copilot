"""
Adapter for O*NET occupation/skills data
(e.g. O*NET "Skills.txt" or "Occupation Data.txt" exports).

Expected raw columns (best effort, mirrors real O*NET exports):
    O*NET-SOC Code, Title, Element Name, Data Value

This dataset does not contain salary or posting info, so the canonical
rows it produces represent *occupation/skill reference data*, with
salary fields left null. It is still mapped to the canonical schema so
it can be joined/used for skill taxonomy enrichment downstream.

If the raw file is not present, a synthetic sample is generated.
"""
from __future__ import annotations

import os
import random
from datetime import date

from typing import Optional

import pandas as pd

from config import get_settings
from data_pipeline.schemas import CANONICAL_COLUMNS


_OCCUPATIONS = [
    ("15-1252.00", "Software Developers"),
    ("15-2051.00", "Data Scientists"),
    ("15-1242.00", "Database Administrators"),
    ("13-1111.00", "Management Analysts"),
    ("15-1232.00", "Computer User Support Specialists"),
]
_SKILLS = [
    "Programming", "Critical Thinking", "Systems Analysis",
    "Mathematics", "Active Learning", "Complex Problem Solving",
    "Quality Control Analysis", "Operations Analysis",
]


def _generate_synthetic(n: int = 40) -> pd.DataFrame:
    random.seed(3)
    rows = []
    for _ in range(n):
        code, title = random.choice(_OCCUPATIONS)
        rows.append(
            {
                "O*NET-SOC Code": code,
                "Title": title,
                "Element Name": random.choice(_SKILLS),
                "Data Value": round(random.uniform(1.0, 5.0), 2),
            }
        )
    return pd.DataFrame(rows)


def load(raw_path: Optional[str] = None) -> pd.DataFrame:
    if raw_path is None:
        raw_path = str(get_settings().pipeline.raw_onet_skills_path)
    if os.path.exists(raw_path):
        sep = "\t" if raw_path.endswith(".txt") else ","
        df = pd.read_csv(raw_path, sep=sep)
    else:
        df = _generate_synthetic()

    # Aggregate skills per occupation so each occupation becomes one canonical row
    grouped = (
        df.groupby(["O*NET-SOC Code", "Title"])["Element Name"]
        .apply(lambda s: sorted(set(x.strip().lower() for x in s)))
        .reset_index()
    )

    out = pd.DataFrame(index=range(len(grouped)))
    out["source"] = "onet"
    out["job_id"] = "onet_" + grouped["O*NET-SOC Code"].astype(str)
    out["title"] = grouped["Title"].astype(str)
    out["company"] = "Unknown"
    out["location"] = "Unknown"
    out["country"] = "USA"
    out["remote"] = False
    out["description"] = "O*NET reference occupation profile."
    out["skills"] = grouped["Element Name"]
    out["min_salary"] = pd.NA
    out["max_salary"] = pd.NA
    out["currency"] = "USD"
    out["experience_level"] = "unknown"
    out["employment_type"] = "full_time"
    out["posted_date"] = date.today()

    out["min_salary"] = pd.to_numeric(out["min_salary"], errors="coerce")
    out["max_salary"] = pd.to_numeric(out["max_salary"], errors="coerce")

    return out[CANONICAL_COLUMNS]


if __name__ == "__main__":
    print(load().head())
