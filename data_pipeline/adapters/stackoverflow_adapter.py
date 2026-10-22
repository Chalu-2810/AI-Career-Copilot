"""
Adapter for a StackOverflow Developer Survey style CSV.

Expected raw columns (best effort, mirrors real SO survey naming):
    DevType, Country, Employment, YearsCodePro, ConvertedCompYearly,
    LanguageHaveWorkedWith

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


_DEV_TYPES = [
    "Backend Developer", "Frontend Developer", "Full-stack Developer",
    "Data Scientist", "DevOps Specialist", "Mobile Developer",
]
_COUNTRIES = ["United States", "India", "Germany", "United Kingdom", "Canada"]
_LANGS = ["Python", "JavaScript", "TypeScript", "Java", "C#", "Go", "SQL", "Rust"]


def _generate_synthetic(n: int = 60) -> pd.DataFrame:
    random.seed(99)
    rows = []
    for i in range(n):
        years = random.randint(0, 20)
        rows.append(
            {
                "DevType": random.choice(_DEV_TYPES),
                "Country": random.choice(_COUNTRIES),
                "Employment": "Employed, full-time",
                "YearsCodePro": years,
                "ConvertedCompYearly": 30000 + years * 4000 + random.randint(-5000, 15000),
                "LanguageHaveWorkedWith": ";".join(random.sample(_LANGS, 3)),
            }
        )
    return pd.DataFrame(rows)


def _experience_bucket(years) -> str:
    try:
        years = float(years)
    except (TypeError, ValueError):
        return "unknown"
    if years < 2:
        return "entry"
    if years < 5:
        return "mid"
    if years < 10:
        return "senior"
    return "lead"


def load(raw_path: Optional[str] = None) -> pd.DataFrame:
    if raw_path is None:
        raw_path = str(get_settings().pipeline.raw_stackoverflow_path)
    if os.path.exists(raw_path):
        df = pd.read_csv(raw_path)
    else:
        df = _generate_synthetic()

    out = pd.DataFrame(index=range(len(df)))
    out["source"] = "stackoverflow_survey"
    out["job_id"] = ["so_" + str(i) for i in range(len(df))]
    out["title"] = df.get("DevType", "Unknown").astype(str)
    out["company"] = "Unknown"
    out["location"] = df.get("Country", "Unknown").astype(str)
    out["country"] = df.get("Country", "Unknown").astype(str)
    out["remote"] = False
    out["description"] = ""
    out["skills"] = (
        df.get("LanguageHaveWorkedWith", "")
        .astype(str)
        .apply(lambda s: [x.strip().lower() for x in s.split(";") if x.strip()])
    )
    salary = pd.to_numeric(df.get("ConvertedCompYearly"), errors="coerce")
    out["min_salary"] = salary
    out["max_salary"] = salary
    out["currency"] = "USD"
    out["experience_level"] = df.get("YearsCodePro", "unknown").apply(_experience_bucket)
    out["employment_type"] = "full_time"
    out["posted_date"] = date.today()

    return out[CANONICAL_COLUMNS]


if __name__ == "__main__":
    print(load().head())
