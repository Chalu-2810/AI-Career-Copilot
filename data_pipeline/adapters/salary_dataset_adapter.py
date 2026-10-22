"""
Adapter for a generic salary-survey dataset
(e.g. "Data Science Salaries" / "Levels.fyi"-style CSV).

Expected raw columns (best effort):
    job_title, experience_level, company_location, employment_type,
    salary, salary_currency, work_year, remote_ratio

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


_TITLES = [
    "Data Scientist", "Data Engineer", "ML Engineer", "Data Analyst",
    "Research Scientist", "Analytics Manager",
]
_LEVELS = ["entry", "mid", "senior", "lead"]
_COUNTRIES = ["US", "IN", "GB", "DE", "CA"]


def _generate_synthetic(n: int = 60) -> pd.DataFrame:
    random.seed(7)
    rows = []
    for i in range(n):
        level = random.choice(_LEVELS)
        base = {"entry": 45000, "mid": 75000, "senior": 110000, "lead": 150000}[level]
        rows.append(
            {
                "job_title": random.choice(_TITLES),
                "experience_level": level,
                "company_location": random.choice(_COUNTRIES),
                "employment_type": "FT",
                "salary": base + random.randint(-10000, 20000),
                "salary_currency": "USD",
                "work_year": 2024,
                "remote_ratio": random.choice([0, 50, 100]),
            }
        )
    return pd.DataFrame(rows)


def load(raw_path: Optional[str] = None) -> pd.DataFrame:
    if raw_path is None:
        raw_path = str(get_settings().pipeline.raw_salary_survey_path)
    if os.path.exists(raw_path):
        df = pd.read_csv(raw_path)
    else:
        df = _generate_synthetic()

    out = pd.DataFrame(index=range(len(df)))
    out["source"] = "salary_survey"
    out["job_id"] = ["salary_" + str(i) for i in range(len(df))]
    out["title"] = df.get("job_title", "Unknown").astype(str)
    out["company"] = "Unknown"
    out["location"] = df.get("company_location", "Unknown").astype(str)
    out["country"] = df.get("company_location", "Unknown").astype(str)
    out["remote"] = pd.to_numeric(df.get("remote_ratio", 0), errors="coerce").fillna(0) >= 50
    out["description"] = ""
    out["skills"] = [[]] * len(df)
    salary = pd.to_numeric(df.get("salary"), errors="coerce")
    out["min_salary"] = salary
    out["max_salary"] = salary
    out["currency"] = df.get("salary_currency", "USD").astype(str)
    out["experience_level"] = df.get("experience_level", "unknown").astype(str).str.lower()
    out["employment_type"] = (
        df.get("employment_type", "FT")
        .astype(str)
        .map({"FT": "full_time", "PT": "part_time", "CT": "contract", "FL": "freelance"})
        .fillna("full_time")
    )
    out["posted_date"] = date.today()

    return out[CANONICAL_COLUMNS]


if __name__ == "__main__":
    print(load().head())
