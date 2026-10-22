"""
Canonical schema definitions for the job-market data pipeline.

Every adapter must transform its source data into a DataFrame that
conforms to CANONICAL_COLUMNS / CanonicalJobPosting, so downstream
cleaning, dedup, validation and ML modules can rely on one shape.

Fix (v2): pydantic and pandera imports are guarded so the pipeline
can still run (adapters, cleaning, dedup) even if those packages are
not yet installed. Validation simply skips when unavailable.
"""
from __future__ import annotations

import os
from datetime import date
from typing import List, Optional

os.environ.setdefault("DISABLE_PANDERA_IMPORT_WARNING", "True")

CANONICAL_COLUMNS = [
    "source",
    "job_id",
    "title",
    "company",
    "location",
    "country",
    "remote",
    "description",
    "skills",
    "min_salary",
    "max_salary",
    "currency",
    "experience_level",
    "employment_type",
    "posted_date",
]

# ── Pydantic model (optional) ─────────────────────────────────────────────────
try:
    from pydantic import BaseModel, Field, field_validator

    class CanonicalJobPosting(BaseModel):
        """Pydantic model for row-level validation of a single job posting."""

        source: str
        job_id: str
        title: str
        company: Optional[str] = "Unknown"
        location: Optional[str] = "Unknown"
        country: Optional[str] = "Unknown"
        remote: bool = False
        description: Optional[str] = ""
        skills: List[str] = Field(default_factory=list)
        min_salary: Optional[float] = None
        max_salary: Optional[float] = None
        currency: str = "USD"
        experience_level: str = "unknown"
        employment_type: str = "full_time"
        posted_date: Optional[date] = None

        @field_validator("title")
        @classmethod
        def title_not_empty(cls, v: str) -> str:
            if not v or not v.strip():
                raise ValueError("title must not be empty")
            return v.strip()

        @field_validator("min_salary", "max_salary")
        @classmethod
        def salary_non_negative(cls, v: Optional[float]) -> Optional[float]:
            if v is not None and v < 0:
                raise ValueError("salary must be non-negative")
            return v

    _PYDANTIC_AVAILABLE = True

except ImportError:
    _PYDANTIC_AVAILABLE = False
    CanonicalJobPosting = None  # type: ignore[assignment,misc]


# ── Pandera schema (optional) ─────────────────────────────────────────────────
try:
    import pandera as pa
    from pandera.typing import Series

    class CanonicalJobSchema(pa.DataFrameModel):
        """Pandera schema for bulk / dataframe-level validation."""

        source: Series[str]
        job_id: Series[str]
        title: Series[str]
        company: Series[str] = pa.Field(nullable=True)
        location: Series[str] = pa.Field(nullable=True)
        country: Series[str] = pa.Field(nullable=True)
        remote: Series[bool]
        description: Series[str] = pa.Field(nullable=True)
        skills: Series[object]
        min_salary: Series[float] = pa.Field(nullable=True, ge=0)
        max_salary: Series[float] = pa.Field(nullable=True, ge=0)
        currency: Series[str]
        experience_level: Series[str]
        employment_type: Series[str]
        posted_date: Series[object] = pa.Field(nullable=True)

        class Config:
            coerce = True
            strict = False

    _PANDERA_AVAILABLE = True

except ImportError:
    _PANDERA_AVAILABLE = False
    CanonicalJobSchema = None  # type: ignore[assignment,misc]
