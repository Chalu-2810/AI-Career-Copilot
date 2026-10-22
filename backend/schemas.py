"""Pydantic request/response models for the FastAPI backend.

Fixes (v2):
- SalaryPredictResponse: renamed `model` to `model_used` (avoids Pydantic BaseModel clash)
- Added salary_range_low / salary_range_high fields
- ATSScoreResponse: added high_impact_missing field
- Input validation: length limits, strip whitespace
"""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class ATSScoreRequest(BaseModel):
    resume_text: str = Field(..., description="Plain text content of the resume.", max_length=50_000)
    job_description: str = Field(..., description="Plain text job description to score against.", max_length=20_000)

    @field_validator("resume_text", "job_description")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Field must not be blank.")
        return v


class ATSScoreResponse(BaseModel):
    overall_score: float
    keyword_score: float
    formatting_score: float
    experience_score: float
    matched_skills: List[str]
    missing_skills: List[str]
    suggestions: List[str]
    high_impact_missing: List[str] = Field(default_factory=list)


class SalaryPredictRequest(BaseModel):
    title: str = Field(..., max_length=100)
    country: str = Field("US", max_length=50)
    experience_level: str = Field("mid", pattern="^(entry|mid|senior|lead|unknown)$")
    employment_type: str = Field("full_time", pattern="^(full_time|part_time|contract|freelance)$")
    remote: bool = False

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("title must not be blank")
        return v


class SalaryPredictResponse(BaseModel):
    predicted_salary: float
    salary_range_low: Optional[float] = None
    salary_range_high: Optional[float] = None
    model_used: str  # renamed from `model` to avoid Pydantic BaseModel conflict


class ResumeUploadResponse(BaseModel):
    filename: str
    char_count: int
    extracted_text_preview: str
    extracted_skills: List[str]


class HealthResponse(BaseModel):
    status: str
    pipeline_data_available: bool
    salary_model_trained: bool
    salary_model_type: str = "unknown"
