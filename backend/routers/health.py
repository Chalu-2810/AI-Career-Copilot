"""Health check endpoint.

Fixes (v2):
- Reports salary_model_type (lightgbm vs heuristic_fallback)
- Catches import errors gracefully
"""
from __future__ import annotations

import os

from fastapi import APIRouter

from backend.schemas import HealthResponse
from config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    pipeline_data_available = os.path.exists(get_settings().paths.canonical_jobs_path)

    salary_model_trained = False
    salary_model_type = "none"
    try:
        from models.salary_model import get_model
        m = get_model()
        salary_model_trained = m.is_trained
        salary_model_type = "lightgbm" if m.is_trained else "heuristic_fallback"
    except Exception:
        pass

    return HealthResponse(
        status="ok",
        pipeline_data_available=pipeline_data_available,
        salary_model_trained=salary_model_trained,
        salary_model_type=salary_model_type,
    )
