"""
Adapter for a "Kaggle job postings" style CSV
(e.g. LinkedIn / Indeed job postings dumps commonly found on Kaggle).

Expected raw columns (best effort, varies by dataset):
    job_title, company_name, location, description, job_type,
    salary_min, salary_max, posted_at

If the raw file is not present at the given path, a small synthetic
sample is generated so the pipeline always runs end-to-end.
"""
from __future__ import annotations

import os
import random
from datetime import date, timedelta

from typing import Optional

import pandas as pd

from config import get_settings
from data_pipeline.schemas import CANONICAL_COLUMNS


_TITLES = [
    "Data Scientist", "Backend Engineer", "Frontend Developer",
    "Machine Learning Engineer", "DevOps Engineer", "Product Manager",
    "Data Analyst", "Software Engineer", "QA Engineer", "Cloud Architect",
]
_LOCATIONS = [
    ("Bengaluru", "India"), ("New York", "USA"), ("London", "UK"),
    ("Berlin", "Germany"), ("Remote", "Remote"), ("Toronto", "Canada"),
]
_SKILLS_POOL = [
    "python", "sql", "aws", "docker", "kubernetes", "react", "java",
    "spark", "tensorflow", "pytorch", "excel", "tableau", "git", "linux",
]


def _generate_synthetic(n: int = 60) -> pd.DataFrame:
    random.seed(42)
    rows = []
    for i in range(n):
        loc, country = random.choice(_LOCATIONS)
        min_sal = random.randint(40, 120) * 1000
        rows.append(
            {
                "job_title": random.choice(_TITLES),
                "company_name": f"Company_{i % 20}",
                "location": loc,
                "description": "Responsibilities include building and shipping "
                f"products using {', '.join(random.sample(_SKILLS_POOL, 4))}.",
                "job_type": random.choice(["Full-time", "Contract", "Part-time"]),
                "salary_min": min_sal,
                "salary_max": min_sal + random.randint(10, 60) * 1000,
                "posted_at": (date.today() - timedelta(days=random.randint(0, 90))).isoformat(),
                "_country": country,
            }
        )
    return pd.DataFrame(rows)


def load(raw_path: Optional[str] = None) -> pd.DataFrame:
    """Load and transform Kaggle job postings into canonical schema."""
    if raw_path is None:
        raw_path = str(get_settings().pipeline.raw_kaggle_jobs_path)
    if os.path.exists(raw_path):
        df = pd.read_csv(raw_path)
    else:
        df = _generate_synthetic()

    def split_location(loc: str):
        if isinstance(loc, str) and "," in loc:
            parts = [p.strip() for p in loc.split(",")]
            return parts[0], parts[-1]
        return loc, df.get("_country", pd.Series(["Unknown"])).iloc[0] if "_country" in df.columns else "Unknown"

    out = pd.DataFrame(index=range(len(df)))
    out["source"] = "kaggle_job_postings"
    out["job_id"] = ["kaggle_" + str(i) for i in range(len(df))]
    out["title"] = df.get("job_title", "Unknown").astype(str)
    out["company"] = df.get("company_name", "Unknown").astype(str)
    out["location"] = df.get("location", "Unknown").astype(str)
    out["country"] = df["_country"] if "_country" in df.columns else "Unknown"
    out["remote"] = out["location"].str.lower().str.contains("remote", na=False)
    out["description"] = df.get("description", "").astype(str)
    out["skills"] = [[]] * len(df)
    out["min_salary"] = pd.to_numeric(df.get("salary_min"), errors="coerce")
    out["max_salary"] = pd.to_numeric(df.get("salary_max"), errors="coerce")
    out["currency"] = "USD"
    out["experience_level"] = "unknown"
    out["employment_type"] = (
        df.get("job_type", "full_time").astype(str).str.lower().str.replace("-", "_")
    )
    out["posted_date"] = pd.to_datetime(df.get("posted_at"), errors="coerce").dt.date

    return out[CANONICAL_COLUMNS]


if __name__ == "__main__":
    print(load().head())
