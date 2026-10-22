"""
Pipeline runner. Orchestrates: extract (adapters) -> clean -> dedup -> validate
-> load (write canonical_jobs.csv).

Run with:
    python data_pipeline/main.py
"""
from __future__ import annotations

import os
import sys

import pandas as pd

# Allow running as a script (python data_pipeline/main.py) from project root
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from data_pipeline.adapters import (  # noqa: E402
    kaggle_jobs_adapter,
    onet_adapter,
    salary_dataset_adapter,
    stackoverflow_adapter,
)
from data_pipeline.cleaning import clean  # noqa: E402
from data_pipeline.dedup import deduplicate  # noqa: E402
from data_pipeline.validation import run_validation  # noqa: E402
from config import get_settings  # noqa: E402


def extract() -> pd.DataFrame:
    print("[pipeline] extracting from adapters...")
    frames = []
    for name, adapter in [
        ("kaggle_job_postings", kaggle_jobs_adapter),
        ("salary_survey", salary_dataset_adapter),
        ("stackoverflow_survey", stackoverflow_adapter),
        ("onet", onet_adapter),
    ]:
        df = adapter.load()
        print(f"  - {name}: {len(df)} rows")
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def run() -> pd.DataFrame:
    raw = extract()
    print(f"[pipeline] total raw rows: {len(raw)}")

    cleaned = clean(raw)
    print(f"[pipeline] after cleaning: {len(cleaned)}")

    deduped = deduplicate(cleaned)
    print(f"[pipeline] after dedup: {len(deduped)}")

    validated = run_validation(deduped)
    print(f"[pipeline] after validation: {len(validated)}")

    output_path = get_settings().paths.canonical_jobs_path
    output_path.parent.mkdir(parents=True, exist_ok=True)
    out = validated.copy()
    out["skills"] = out["skills"].apply(lambda s: ";".join(s) if isinstance(s, list) else "")
    out.to_csv(output_path, index=False)
    print(f"[pipeline] wrote {len(out)} rows to {output_path}")

    return validated


if __name__ == "__main__":
    run()
