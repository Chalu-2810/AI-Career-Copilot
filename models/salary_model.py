"""Salary prediction model wrapper."""
from __future__ import annotations

import os
import re
from typing import Optional

import joblib
import pandas as pd

from config import get_settings

CATEGORICAL_FEATURES = ["title_normalized", "country", "experience_level", "employment_type"]
BOOLEAN_FEATURES = ["remote"]

_HEURISTIC_BASE = {
    "entry": 50000, "mid": 80000, "senior": 120000,
    "lead": 160000, "unknown": 70000,
}

_TITLE_MAP = {
    "data scientist": "data_scientist",
    "data analyst": "data_analyst",
    "data engineer": "data_engineer",
    "ml engineer": "ml_engineer",
    "machine learning engineer": "ml_engineer",
    "software engineer": "software_engineer",
    "backend engineer": "software_engineer",
    "frontend developer": "software_engineer",
    "frontend engineer": "software_engineer",
    "fullstack engineer": "software_engineer",
    "full stack engineer": "software_engineer",
    "devops engineer": "devops",
    "cloud architect": "cloud_engineer",
    "solutions architect": "cloud_engineer",
    "product manager": "product_manager",
    "qa engineer": "qa_engineer",
    "research scientist": "research_scientist",
    "analytics manager": "data_scientist",
}

_COUNTRY_MULTIPLIER = {
    "us": 1.0, "usa": 1.0, "united states": 1.0,
    "gb": 0.9, "uk": 0.9,
    "de": 0.85, "germany": 0.85,
    "ca": 0.88, "canada": 0.88,
    "in": 0.35, "india": 0.35,
    "au": 0.92, "australia": 0.92,
    "fr": 0.82, "nl": 0.88,
    "sg": 0.9,  "remote": 1.0,
}


def _normalize_title(title: str) -> str:
    key = re.sub(r"\s+", " ", str(title).lower().strip())
    return _TITLE_MAP.get(key, "other")


def _heuristic_predict(title, country, experience_level, employment_type, remote) -> float:
    base = _HEURISTIC_BASE.get((experience_level or "unknown").lower(), 70000)
    base *= _COUNTRY_MULTIPLIER.get((country or "us").lower(), 1.0)
    if remote:
        base *= 1.05
    if (employment_type or "").lower() in ("contract", "freelance"):
        base *= 0.9
    return round(base, 2)


class SalaryModel:
    def __init__(self, artifact_path: Optional[str] = None):
        # Resolved lazily (never at import time) from configuration;
        # an explicit path is used verbatim.
        if artifact_path is None:
            artifact_path = str(get_settings().paths.model_artifact_path)
        self.artifact_path = artifact_path
        self.pipeline = None
        if os.path.exists(artifact_path):
            try:
                self.pipeline = joblib.load(artifact_path)
            except Exception as exc:
                print(f"[salary_model] WARNING: could not load artifact: {exc}")

    @property
    def is_trained(self) -> bool:
        return self.pipeline is not None

    def predict(self, title: str, country: str, experience_level: str,
                employment_type: str = "full_time", remote: bool = False) -> dict:
        title = str(title or "").strip()[:100]
        country = str(country or "US").strip()[:50]
        experience_level = str(experience_level or "unknown").strip().lower()
        employment_type = str(employment_type or "full_time").strip().lower()
        remote = bool(remote)
        title_norm = _normalize_title(title)

        if self.pipeline is not None:
            try:
                row = pd.DataFrame([{
                    "title_normalized": title_norm,
                    "country": country.lower(),
                    "experience_level": experience_level,
                    "employment_type": employment_type,
                    "remote": remote,
                }])
                pred = float(self.pipeline.predict(row)[0])
                ml = get_settings().ml
                pred = max(ml.prediction_min_salary, min(pred, ml.prediction_max_salary))
                return {
                    "predicted_salary": round(pred, 2),
                    "salary_range_low": round(pred * 0.88, 0),
                    "salary_range_high": round(pred * 1.12, 0),
                    "model_used": "lightgbm",
                }
            except Exception as exc:
                print(f"[salary_model] prediction error, falling back: {exc}")

        pred = _heuristic_predict(title, country, experience_level, employment_type, remote)
        return {
            "predicted_salary": pred,
            "salary_range_low": round(pred * 0.85, 0),
            "salary_range_high": round(pred * 1.15, 0),
            "model_used": "heuristic_fallback",
        }


_model_singleton: SalaryModel | None = None


def get_model() -> SalaryModel:
    global _model_singleton
    if _model_singleton is None:
        _model_singleton = SalaryModel()
    return _model_singleton
