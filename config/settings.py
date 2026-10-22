"""Pydantic-backed implementation of the configuration interface.

This is the ONLY file in this project allowed to import `pydantic` or
`pydantic_settings` for configuration purposes. Every class here exists
solely to satisfy the Protocols defined in `config/base.py`. If this
implementation is ever replaced (YAML, Vault, AWS Secrets Manager, Azure
Key Vault, ...), only this file and `config/loader.py` need to change —
no business module imports anything from here directly; they go through
`config.get_settings()` in `config/loader.py`.

Fields exist for the `app`, `auth`, `cors`, `ml`, `paths` and `pipeline`
groups. `database`, `logging` and `feature_flags` remain empty
placeholders so later stories add fields to an already-established group
instead of restructuring the tree.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ApplicationSettingsImpl(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    environment: Literal["development", "testing", "production"] = Field(
        default="development",
        description=(
            "Deployment profile. Selects which .env file loader.py loads "
            "and, in later stories, which behavior profile applies."
        ),
        examples=["development", "testing", "production"],
    )
    title: str = Field(
        default="AI Career Copilot API",
        description="Title shown in FastAPI's OpenAPI docs (/docs).",
        examples=["AI Career Copilot API"],
    )
    version: str = Field(
        default="1.1.0",
        description="Version string shown in FastAPI's OpenAPI docs (/docs).",
        examples=["1.1.0", "1.2.0-beta"],
    )


class AuthSettingsImpl(BaseModel):
    api_key: Optional[str] = Field(
        default=None,
        description=(
            "Shared secret required in the X-API-Key header on protected "
            "routes. If unset, authentication is disabled and a startup "
            "warning is logged (see docs/adr/ADR-001). Never hardcode a "
            "real value here — set it via the API_KEY environment "
            "variable or an untracked .env file."
        ),
        examples=["dev-local-key-change-me"],
    )


class CORSSettingsImpl(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    allow_origins: List[str] = Field(
        default=["*"],
        description=(
            "Allowed CORS origins. Must be non-empty. Paired with "
            "allow_credentials=False in backend/main.py, so a wildcard "
            "here remains spec-compliant (see the CORS fix in Story 1)."
        ),
        examples=[["*"], ["https://app.example.com", "https://staging.example.com"]],
        min_length=1,
    )


class DatabaseSettingsImpl(BaseModel):
    """Reserved — no fields yet. See config/base.py::DatabaseSettings."""


class MLSettingsImpl(BaseModel):
    """See config/base.py::MLSettings and docs/adr/ADR-002."""

    model_config = ConfigDict(validate_assignment=True)

    training_outlier_floor: float = Field(
        default=5_000.0,
        description="Floor for the IQR outlier filter on the avg_salary training target.",
        examples=[5_000.0],
    )
    prediction_min_salary: float = Field(
        default=10_000.0,
        description="Lower clamp on the model's raw prediction.",
        examples=[10_000.0],
    )
    prediction_max_salary: float = Field(
        default=1_000_000.0,
        description="Upper clamp on the model's raw prediction.",
        examples=[1_000_000.0],
    )


class PipelineSettingsImpl(BaseModel):
    """See config/base.py::PipelineSettings."""

    model_config = ConfigDict(validate_assignment=True)

    raw_kaggle_jobs_path: Path = Field(
        default=_PROJECT_ROOT / "data" / "raw" / "kaggle_job_postings.csv",
        description="Raw Kaggle job postings CSV.",
    )
    raw_onet_skills_path: Path = Field(
        default=_PROJECT_ROOT / "data" / "raw" / "onet_skills.txt",
        description="Raw O*NET skills file.",
    )
    raw_salary_survey_path: Path = Field(
        default=_PROJECT_ROOT / "data" / "raw" / "salary_survey.csv",
        description="Raw salary survey CSV.",
    )
    raw_stackoverflow_path: Path = Field(
        default=_PROJECT_ROOT / "data" / "raw" / "stackoverflow_survey.csv",
        description="Raw Stack Overflow survey CSV.",
    )


class PathSettingsImpl(BaseModel):
    """See config/base.py::PathSettings."""

    model_config = ConfigDict(validate_assignment=True)

    model_artifact_path: Path = Field(
        default=_PROJECT_ROOT / "models" / "artifacts" / "salary_model.joblib",
        description="Trained salary model artifact (.joblib).",
    )
    canonical_jobs_path: Path = Field(
        default=_PROJECT_ROOT / "data" / "processed" / "canonical_jobs.csv",
        description="Processed canonical jobs dataset.",
    )


class LoggingSettingsImpl(BaseModel):
    """Reserved for a future story. See config/base.py::LoggingSettings."""


class FeatureFlagSettingsImpl(BaseModel):
    """Reserved for a future story. See config/base.py::FeatureFlagSettings."""


class PydanticAppSettings(BaseSettings):
    """Concrete settings provider. Satisfies config.base.AppSettings
    structurally (duck typing) — it does not inherit from that Protocol,
    and doesn't need to.

    Env var mapping (flat, unprefixed, backward-compatible with Story 1):
        APP_ENV                -> app.environment
        APP_TITLE              -> app.title
        APP_VERSION             -> app.version
        API_KEY                 -> auth.api_key
        CORS_ALLOW_ORIGINS      -> cors.allow_origins (comma-separated)
        ML_TRAINING_OUTLIER_FLOOR -> ml.training_outlier_floor
        ML_PREDICTION_MIN_SALARY  -> ml.prediction_min_salary
        ML_PREDICTION_MAX_SALARY  -> ml.prediction_max_salary
        MODEL_ARTIFACT_PATH       -> paths.model_artifact_path
        CANONICAL_JOBS_PATH       -> paths.canonical_jobs_path
        RAW_KAGGLE_JOBS_PATH      -> pipeline.raw_kaggle_jobs_path
        RAW_ONET_SKILLS_PATH      -> pipeline.raw_onet_skills_path
        RAW_SALARY_SURVEY_PATH    -> pipeline.raw_salary_survey_path
        RAW_STACKOVERFLOW_PATH    -> pipeline.raw_stackoverflow_path
    """

    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        env_file=None,  # loader.py decides which .env file to pass in
        case_sensitive=False,
        extra="ignore",
    )

    app: ApplicationSettingsImpl = Field(default_factory=ApplicationSettingsImpl)
    auth: AuthSettingsImpl = Field(default_factory=AuthSettingsImpl)
    cors: CORSSettingsImpl = Field(default_factory=CORSSettingsImpl)
    database: DatabaseSettingsImpl = Field(default_factory=DatabaseSettingsImpl)
    ml: MLSettingsImpl = Field(default_factory=MLSettingsImpl)
    pipeline: PipelineSettingsImpl = Field(default_factory=PipelineSettingsImpl)
    paths: PathSettingsImpl = Field(default_factory=PathSettingsImpl)
    logging: LoggingSettingsImpl = Field(default_factory=LoggingSettingsImpl)
    feature_flags: FeatureFlagSettingsImpl = Field(default_factory=FeatureFlagSettingsImpl)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        # Flat, unprefixed env var overrides (kept backward-compatible
        # with Story 1's documented `API_KEY` and CORS behavior) applied
        # after nested model construction, since these variable names
        # don't follow the `GROUP__FIELD` nested-delimiter convention.
        env_key = os.getenv("API_KEY")
        if env_key is not None:
            self.auth.api_key = env_key

        env_environment = os.getenv("APP_ENV")
        if env_environment is not None:
            self.app.environment = env_environment  # type: ignore[assignment]

        env_title = os.getenv("APP_TITLE")
        if env_title is not None:
            self.app.title = env_title

        env_version = os.getenv("APP_VERSION")
        if env_version is not None:
            self.app.version = env_version

        env_origins = os.getenv("CORS_ALLOW_ORIGINS")
        if env_origins is not None:
            self.cors.allow_origins = [o.strip() for o in env_origins.split(",") if o.strip()]

        # Story 2b/2c/2d overrides. Assignment goes through
        # validate_assignment, which coerces str -> float / Path.
        for var, group, field in (
            ("ML_TRAINING_OUTLIER_FLOOR", self.ml, "training_outlier_floor"),
            ("ML_PREDICTION_MIN_SALARY", self.ml, "prediction_min_salary"),
            ("ML_PREDICTION_MAX_SALARY", self.ml, "prediction_max_salary"),
            ("MODEL_ARTIFACT_PATH", self.paths, "model_artifact_path"),
            ("CANONICAL_JOBS_PATH", self.paths, "canonical_jobs_path"),
            ("RAW_KAGGLE_JOBS_PATH", self.pipeline, "raw_kaggle_jobs_path"),
            ("RAW_ONET_SKILLS_PATH", self.pipeline, "raw_onet_skills_path"),
            ("RAW_SALARY_SURVEY_PATH", self.pipeline, "raw_salary_survey_path"),
            ("RAW_STACKOVERFLOW_PATH", self.pipeline, "raw_stackoverflow_path"),
        ):
            value = os.getenv(var)
            if value is not None:
                setattr(group, field, value)
