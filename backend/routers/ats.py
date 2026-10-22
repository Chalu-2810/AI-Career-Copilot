"""ATS scoring API.

Fixes (v2):
- Proper HTTPException wrapping
- high_impact_missing field propagated
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException

from backend.auth import verify_api_key
from backend.schemas import ATSScoreRequest, ATSScoreResponse
from models.ats_scoring import score_resume

router = APIRouter(prefix="/ats", tags=["ats"])

logger = logging.getLogger(__name__)

if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


@router.post("/score", response_model=ATSScoreResponse)
def score(
    request: ATSScoreRequest,
    _: None = Depends(verify_api_key),
) -> ATSScoreResponse:
    try:
        result = score_resume(request.resume_text, request.job_description)
        return ATSScoreResponse(**result.to_dict())
    except Exception:
        # See TD-ERR-02: generic client message, full detail logged
        # server-side only.
        logger.exception("ATS scoring failed")
        raise HTTPException(status_code=500, detail="ATS scoring failed.")
