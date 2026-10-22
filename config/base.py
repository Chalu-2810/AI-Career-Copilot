"""Configuration interface.

Business modules (backend/auth.py, backend/main.py, and anything added
later) should type-hint against `AppSettings` from this file, and ONLY
this file, for configuration. They must never import `pydantic` or
`pydantic_settings` directly, and never import the concrete
`PydanticAppSettings` class from settings.py by name.

This is a `typing.Protocol`, not an abstract base class: the concrete
implementation in settings.py does not need to inherit from anything
here — it satisfies this contract structurally, by having the right
attributes with the right types. That is what lets a future
implementation (YAML file, HashiCorp Vault, AWS Secrets Manager, Azure
Key Vault, ...) be swapped in later by changing only settings.py and
loader.py: as long as the replacement object has these same attributes,
every business module keeps working unmodified.

Attributes are declared as read-only `@property` methods rather than
plain annotations. Two reasons: (1) configuration should be read, not
mutated, by business code — that's a real intent, not just a mypy
workaround; and (2) `typing.Protocol` checks plain mutable attributes
invariantly, which makes mypy refuse structurally-nested matches (e.g.
`Settings.app: ApplicationSettingsImpl` satisfying `AppSettings.app:
ApplicationSettings`) even when they're compatible. Read-only protocol
members are checked covariantly, which is both more correct here and
what makes the nested match type-check cleanly.

Each attribute is documented once here — the single place a reader goes
to see "what configuration does this app have" without needing to know
anything about the current implementation.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Literal, Optional, Protocol


class ApplicationSettings(Protocol):
    """Application-level metadata, shown in FastAPI's /docs page."""

    @property
    def environment(self) -> Literal["development", "testing", "production"]:
        """Deployment profile. Determines which .env file loader.py
        selects and, in later stories, which behavior profile (e.g.
        logging verbosity) applies. Default: "development"."""
        ...

    @property
    def title(self) -> str:
        """Title shown in FastAPI's OpenAPI docs. Default: "AI Career Copilot API"."""
        ...

    @property
    def version(self) -> str:
        """Version string shown in FastAPI's OpenAPI docs. Default: "1.1.0"."""
        ...


class AuthSettings(Protocol):
    """Authentication configuration. See docs/adr/ADR-001 for the
    fail-open-when-unset design decision."""

    @property
    def api_key(self) -> Optional[str]:
        """Shared secret required in the X-API-Key header on protected
        routes. None means authentication is disabled (dev-only
        fallback). Default: None (unset)."""
        ...


class CORSSettings(Protocol):
    """CORS middleware configuration."""

    @property
    def allow_origins(self) -> List[str]:
        """Allowed origins for CORS requests. Must be non-empty.
        Default: ["*"]."""
        ...


class DatabaseSettings(Protocol):
    """Reserved for a future story — no fields yet. Establishes the
    group's place in the tree now so later stories add fields here
    instead of restructuring."""


class MLSettings(Protocol):
    """Model thresholds. The training-time outlier floor and the
    prediction-time clamp bounds are independent settings with different
    responsibilities (see docs/adr/ADR-002)."""

    @property
    def training_outlier_floor(self) -> float:
        """Lower floor applied to the IQR-based outlier filter on the
        derived avg_salary training target. Default: 5_000.0."""
        ...

    @property
    def prediction_min_salary(self) -> float:
        """Lower clamp on the trained model's raw prediction.
        Default: 10_000.0."""
        ...

    @property
    def prediction_max_salary(self) -> float:
        """Upper clamp on the trained model's raw prediction.
        Default: 1_000_000.0."""
        ...


class PipelineSettings(Protocol):
    """Raw input file locations for the data pipeline adapters."""

    @property
    def raw_kaggle_jobs_path(self) -> Path:
        """Default: <project root>/data/raw/kaggle_job_postings.csv."""
        ...

    @property
    def raw_onet_skills_path(self) -> Path:
        """Default: <project root>/data/raw/onet_skills.txt."""
        ...

    @property
    def raw_salary_survey_path(self) -> Path:
        """Default: <project root>/data/raw/salary_survey.csv."""
        ...

    @property
    def raw_stackoverflow_path(self) -> Path:
        """Default: <project root>/data/raw/stackoverflow_survey.csv."""
        ...


class PathSettings(Protocol):
    """Project-root-relative locations shared across domains."""

    @property
    def model_artifact_path(self) -> Path:
        """Trained salary model artifact (.joblib).
        Default: <project root>/models/artifacts/salary_model.joblib."""
        ...

    @property
    def canonical_jobs_path(self) -> Path:
        """Processed canonical jobs dataset.
        Default: <project root>/data/processed/canonical_jobs.csv."""
        ...


class LoggingSettings(Protocol):
    """Reserved for a future story (log level, log format)."""


class FeatureFlagSettings(Protocol):
    """Reserved for a future story (feature toggles)."""


class AppSettings(Protocol):
    """Top-level configuration contract. `config.get_settings()` returns
    an object satisfying this Protocol — that return type, not any
    concrete class, is what business modules should annotate against.
    """

    @property
    def app(self) -> ApplicationSettings: ...

    @property
    def auth(self) -> AuthSettings: ...

    @property
    def cors(self) -> CORSSettings: ...

    @property
    def database(self) -> DatabaseSettings: ...

    @property
    def ml(self) -> MLSettings: ...

    @property
    def pipeline(self) -> PipelineSettings: ...

    @property
    def paths(self) -> PathSettings: ...

    @property
    def logging(self) -> LoggingSettings: ...

    @property
    def feature_flags(self) -> FeatureFlagSettings: ...
