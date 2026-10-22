"""Salary prediction API.

Fixes (v2):
- Uses model_used (not model) to match updated schema
- Returns salary range fields
- HTTPException on prediction failure
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException

from backend.auth import verify_api_key
from backend.schemas import SalaryPredictRequest, SalaryPredictResponse
from models.salary_model import get_model

router = APIRouter(prefix="/salary", tags=["salary"])

logger = logging.getLogger(__name__)

# Matches the pattern established in backend/auth.py and backend/main.py:
# a dedicated, timestamped handler so server-side error logs are
# traceable and consistent across the codebase. Guarded against
# duplicate handlers on re-import (tests, autoreload).
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


@router.post("/predict", response_model=SalaryPredictResponse)
def predict(
    request: SalaryPredictRequest,
    _: None = Depends(verify_api_key),
) -> SalaryPredictResponse:
    try:
        model = get_model()
        result = model.predict(
            title=request.title,
            country=request.country,
            experience_level=request.experience_level,
            employment_type=request.employment_type,
            remote=request.remote,
        )
        return SalaryPredictResponse(
            predicted_salary=result["predicted_salary"],
            salary_range_low=result.get("salary_range_low"),
            salary_range_high=result.get("salary_range_high"),
            model_used=result.get("model_used", "unknown"),
        )
    except Exception:
        # Client-facing message is intentionally generic (see TD-ERR-02):
        # the exception type/message could contain implementation
        # details (paths, internal values) and must not reach the
        # caller. Full detail, including traceback, is preserved
        # server-side via logger.exception().
        logger.exception("Salary prediction failed")
        raise HTTPException(status_code=500, detail="Salary prediction failed.")
