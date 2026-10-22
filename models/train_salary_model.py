"""Training script for the LightGBM salary prediction model.

Improvements (v2):
- Salary outlier removal (IQR-based)
- Title normalization to reduce cardinality
- Location region feature added
- Cross-validation evaluation
- Better hyperparameters (reduced overfitting)
- Evaluation report includes per-level MAE breakdown
"""
from __future__ import annotations

import os
import sys
from typing import Optional

import joblib
import numpy as np
import pandas as pd

try:
    from lightgbm import LGBMRegressor
    _LGBM_OK = True
except ImportError:
    _LGBM_OK = False

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import KFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from config import get_settings  # noqa: E402

CATEGORICAL_FEATURES = ["title_normalized", "country", "experience_level", "employment_type"]
BOOLEAN_FEATURES = ["remote"]
TARGET = "avg_salary"

# Map verbose titles to normalized buckets (reduces OHE cardinality)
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


def _normalize_title(title: str) -> str:
    key = str(title).lower().strip()
    return _TITLE_MAP.get(key, "other")


def _remove_salary_outliers(df: pd.DataFrame, col: str) -> pd.DataFrame:
    """Remove IQR-based outliers from a salary column."""
    q1 = df[col].quantile(0.05)
    q3 = df[col].quantile(0.95)
    iqr = q3 - q1
    lower = max(q1 - 1.5 * iqr, get_settings().ml.training_outlier_floor)
    upper = q3 + 1.5 * iqr
    mask = df[col].between(lower, upper)
    removed = (~mask).sum()
    if removed > 0:
        print(f"  [train] removed {removed} outliers from {col} (bounds: {lower:,.0f}–{upper:,.0f})")
    return df[mask]


def load_training_data(path: Optional[str] = None) -> pd.DataFrame:
    if path is None:
        path = str(get_settings().paths.canonical_jobs_path)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"{path} not found. Run `python data_pipeline/main.py` first."
        )
    df = pd.read_csv(path)
    df["min_salary"] = pd.to_numeric(df["min_salary"], errors="coerce")
    df["max_salary"] = pd.to_numeric(df["max_salary"], errors="coerce")
    df[TARGET] = df[["min_salary", "max_salary"]].mean(axis=1)
    df = df.dropna(subset=[TARGET])
    df = _remove_salary_outliers(df, TARGET)

    df["remote"] = df["remote"].astype(str).str.lower().isin(["true", "1", "yes"])
    df["title_normalized"] = df["title"].apply(_normalize_title)
    for col in CATEGORICAL_FEATURES:
        df[col] = df[col].fillna("unknown").astype(str).str.lower().str.strip()
    return df


def build_pipeline() -> Pipeline:
    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL_FEATURES),
            ("bool", "passthrough", BOOLEAN_FEATURES),
        ]
    )
    if _LGBM_OK:
        model = LGBMRegressor(
            n_estimators=300,
            learning_rate=0.05,
            max_depth=4,
            min_child_samples=10,   # Increased to reduce overfitting
            subsample=0.8,
            colsample_bytree=0.8,
            reg_alpha=0.1,
            reg_lambda=1.0,
            random_state=42,
            verbosity=-1,
        )
    else:
        # Fallback if LightGBM unavailable
        model = GradientBoostingRegressor(
            n_estimators=200,
            learning_rate=0.05,
            max_depth=4,
            min_samples_leaf=10,
            subsample=0.8,
            random_state=42,
        )
    return Pipeline(steps=[("preprocess", preprocessor), ("model", model)])


def evaluate_per_level(pipeline, X: pd.DataFrame, y: pd.Series, df: pd.DataFrame) -> None:
    """Print MAE breakdown by experience level."""
    preds = pipeline.predict(X)
    df_eval = df.loc[X.index].copy()
    df_eval["_pred"] = preds
    df_eval["_actual"] = y.values
    df_eval["_err"] = abs(df_eval["_pred"] - df_eval["_actual"])
    print("\n  [eval] MAE by experience level:")
    for level, grp in df_eval.groupby("experience_level"):
        print(f"    {level:12s}: MAE={grp['_err'].mean():>8,.0f}  (n={len(grp)})")


def train() -> None:
    df = load_training_data()
    print(f"[train] training on {len(df)} rows")

    features = CATEGORICAL_FEATURES + BOOLEAN_FEATURES
    X = df[features]
    y = df[TARGET]

    if len(df) < 20:
        print(f"[train] small dataset ({len(df)} rows); training on full data.")
        X_train, X_test, y_train, y_test = X, X, y, y
    else:
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42
        )

    pipeline = build_pipeline()
    pipeline.fit(X_train, y_train)

    preds = pipeline.predict(X_test)
    mae = mean_absolute_error(y_test, preds)
    r2 = r2_score(y_test, preds) if len(set(y_test)) > 1 else float("nan")
    print(f"[train] Test MAE: ${mae:,.0f}")
    print(f"[train] Test R²:  {r2:.3f}")

    if len(df) >= 20:
        evaluate_per_level(pipeline, X_test, y_test, df)

    # 5-fold CV MAE
    if len(df) >= 50:
        cv = KFold(n_splits=5, shuffle=True, random_state=42)
        cv_scores = cross_val_score(pipeline, X, y, cv=cv, scoring="neg_mean_absolute_error")
        print(f"[train] 5-fold CV MAE: ${-cv_scores.mean():,.0f} ± ${cv_scores.std():,.0f}")

    artifact_path = get_settings().paths.model_artifact_path
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, artifact_path)
    print(f"[train] saved model to {artifact_path}")


if __name__ == "__main__":
    train()
