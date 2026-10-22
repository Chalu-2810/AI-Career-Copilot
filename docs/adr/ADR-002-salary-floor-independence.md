# ADR-002: Independent Salary-Floor Settings (Not Merged)

> **RECONSTRUCTED DOCUMENT — not the original.**
> The original ADR-002 file was lost in a sandbox reset. This file was
> **freshly written on 2026-10-12** from the current code, the current tests,
> the committed data/model, and the surviving documentation. An earlier
> version of this ADR exists only as text inside a session transcript; it was
> read as *reference material only*, its contents were **not** restored
> verbatim, and none of its claims are treated as verified unless re-checked
> below. The date above is the date of *this reconstruction*, **not** a
> decision date.
>
> *Amended 2026-10-13:* section 1.3 and section 4 now record the investigation of
> the discrepancy between the sweep figures quoted in an older document and the
> 2026-10-12 measurements.

**Status:** Reconstructed. Describes what the current implementation does. The
original acceptance record (who decided, when, after what discussion) is
unavailable.

## 1. Verified facts (checked against the current tree)

### 1.1 Three separate salary bounds exist, in three places

| Setting / constant | Where | Value | What it does |
|---|---|---|---|
| `ml.training_outlier_floor` (env `ML_TRAINING_OUTLIER_FLOOR`) | `models/train_salary_model.py::_remove_salary_outliers()` | default `5_000.0` | Lower limit of the outlier filter on the derived `avg_salary` training target: `lower = max(q05 - 1.5*IQR, floor)` where `q05`/`q95` are the 5th/95th percentiles. Rows outside `[lower, upper]` are dropped. The floor affects only the lower bound. |
| `ml.prediction_min_salary` / `ml.prediction_max_salary` (env `ML_PREDICTION_MIN_SALARY` / `ML_PREDICTION_MAX_SALARY`) | `models/salary_model.py::SalaryModel.predict()` | defaults `10_000.0` / `1_000_000.0` | Clamps the **trained** model's raw output: `max(min_salary, min(pred, max_salary))`. Read from settings at call time. |
| `_SALARY_MIN_BOUND` / `_SALARY_MAX_BOUND` | `data_pipeline/cleaning.py` (module constants, **not** configurable) | `5_000` / `1_000_000` | Per-column data-quality gate in `clean()`: `min_salary` / `max_salary` values below/above these bounds are set to missing. |

- The two `ml.*` groups are separate fields in `config/base.py::MLSettings` /
  `config/settings.py::MLSettingsImpl`, each independently overridable by its own
  environment variable. No code derives one from another.
- `cleaning.py`'s constants are **not** wired to configuration. They are
  protected from change in this project and are outside the scope of this ADR's
  settings.
- The heuristic fallback path in `SalaryModel.predict()` (used when no trained
  pipeline loads or prediction raises) returns its value **without** applying the
  prediction clamp. Only the trained-model path is clamped.
- `models/ats_scoring.py` contains no reference to salary; the ATS scoring logic
  is unrelated to these bounds.

### 1.2 Tests that pin this behavior

- `tests/unit/test_train_salary_model.py::TestOutlierFloorFromConfig`
  (default floor 5,000; a custom floor from the environment is respected).
- `tests/unit/test_salary_model.py::TestPredictionClamping`
  (clamp up, clamp down, in-range unchanged, custom bounds respected).
- `tests/unit/test_config_settings.py` (`test_ml_defaults_match_original_hardcoded_values`,
  `test_ml_threshold_overrides_coerce_to_float`).

### 1.3 Measurements taken on 2026-10-12 against the committed files

Method: the committed `data/processed/canonical_jobs.csv` and
`models/artifacts/salary_model.joblib` (checksums unchanged from the original
upload). The artifact was pickled with scikit-learn 1.9.0. The prediction
sweeps below were run under scikit-learn 1.9.1 (Python 3.13 and 3.12.3, which
emits a version-skew warning) **and** under scikit-learn 1.9.0 (Python 3.12.3,
no warning); the results were identical to two decimals in every environment,
so the version skew did not change these numbers. (LightGBM 4.7.0, numpy 2.5.4
and pandas 3.0.6 in all of them.)

- Dataset: 157 rows; 152 have a derivable `avg_salary`. Minimum `avg_salary`
  = $27,476; 1st percentile = $33,252.21; maximum = $169,066.
- Training filter on that data: 5th percentile = $40,908.25, 95th percentile =
  $149,351.20; `q05 - 1.5*IQR` = -$121,756.17, so **the configured floor
  (5,000) is the lower bound actually used**, and the upper bound is $312,015.62.
  Rows removed by the filter: **0**. In other words, the floor determines the
  bound but removes no data from the current dataset.
- Prediction range: all combinations of the categories the fitted encoder knows
  (11 titles x 13 countries x 5 experience levels x 3 employment types x
  remote true/false = 4,290 rows) gave raw predictions from $26,477.55 to
  $151,255.74. None fall outside `[10,000, 1,000,000]`, so **the clamp does not
  alter any prediction in this sweep**.
- A second sweep over the nine country categories `ca, de, gb, in, remote, uk,
  united kingdom, united states, us` (11 x 9 x 5 x 3 x 2 = 2,970 rows) gave
  $32,147.11 to $150,958.40, again entirely inside the clamp range. The other
  four encoder categories (`canada`, `germany`, `india`, `usa`) lower the
  minimum to $26,477.55 (`germany`) or raise the maximum to $151,255.74
  (`usa`), which is why the two sweeps differ. These grids are measurements
  defined here; neither is claimed to equal any earlier sweep.

## 2. Decision as implemented (confirmed by the code)

Keep the training-time outlier floor and the prediction-time clamp bounds as
**separate, independently named settings** instead of one shared "salary floor",
and keep `cleaning.py`'s bound as its own, unconfigured constant.

## 3. Inferred rationale (reasoning from the code; not a recorded statement)

These follow from how the code is structured. They are inferences, not quotes
from any decision record.

- The three bounds act on different values at different times: a derived
  training target during offline training; a live model output during serving;
  raw input columns during data cleaning.
- Because they are separate settings, changing one (for example, widening the
  outlier floor when retraining on a different dataset) cannot silently change
  the serving-time clamp, and vice versa.
- **Overlap caveat (derived from code reading, not tested end-to-end):**
  `clean()` sets every `min_salary`/`max_salary` value below 5,000 to missing,
  and `avg_salary` is the mean of the remaining values. So for data that has
  passed through `clean()`, an `avg_salary` below 5,000 cannot occur, and a
  training floor of 5,000 cannot remove rows. The floor can matter if the
  training CSV is supplied from elsewhere (`CANONICAL_JOBS_PATH`), if the floor
  is raised, or if the cleaning bound changes. Whether the committed CSV was
  produced by `clean()` is not established here (its minimum, $27,476, is
  merely consistent with it).

## 4. Unknown or unverifiable history (deliberately not asserted)

- Who made the original decision, on what date, and after what discussion.
- Whether merging the settings was formally weighed, and what alternatives
  were considered. (The transcript copy of the earlier ADR says merging was
  considered and rejected; this is **unverified** and is not adopted here.)
- Any experiments behind the earlier ADR. An earlier document quoted "2,970
  combinations, minimum $32,147, maximum $150,758". Partially reproduced: the
  count and the minimum match the nine-country sweep in section 1.3, but the
  maximum does not ($150,958.40 there; no subset of the 13 country categories
  yields $150,758). Whether the earlier sweep used those nine countries, a
  different input set, or contained a transcription error cannot be
  established, so those figures are **not relied on** and the original sweep's
  inputs remain unknown.
- Why the original developer chose 5,000 vs 10,000. The only code comment is
  `# Reasonable annual salary bounds (USD)` in `cleaning.py`.

## 5. Consequences

- Each setting is documented in `config/README.md` and overridable via its
  environment variable (settings are cached per process, so a change needs a
  restart).
- Changing any bound is a behavior decision requiring explicit approval; this
  ADR does not authorize it.
- Re-check before assuming the clamp or floor stays inert: after retraining or
  changing the dataset, recompute the dataset percentiles, the filter bounds
  and the prediction range as in section 1.3.
- The scikit-learn version skew (artifact 1.9.0 vs installed 1.9.1) is a
  separate open item (TD-DEP-03); it did not change the measurements above.
