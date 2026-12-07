# Frozen Matching Model Bundle Format and Inference Contract

## Overview

The frozen matching bundle (`services/ml/matching/pilot_logreg_bundle.v1.json`) exports the real fitted regularized logistic regression pipeline (`StandardScaler` + `LogisticRegression`) for pure-Python inference without `scikit-learn` or `numpy` at serving time.

The offline `HistGradientBoostingClassifier` (`hist-gbdt-shallow-v1`) remains an offline research challenger in `services/ml/matching/experiment.py`. Its pilot test average precision (`0.9690`) is recorded solely as an offline reference field and is never attributed to the served logistic bundle.

## Modules

- `services/ml/matching/model_bundle.py`:
  - Defines Pydantic schemas (`PilotModelDiagnostics`, `ModelBundleProvenance`, `FrozenModelBundle`).
  - Computes canonical SHA-256 digests (`model_parameters_sha256`, `bundle_content_sha256`, `split_assignments_sha256`, `feature_implementation_sha256`).
  - Exposes `train_and_export_logistic_bundle(...)` with lazy imports of `scikit-learn` and `numpy`. Fails explicitly if `scikit-learn`, `numpy`, or input datasets are missing. Never fabricates weights.
- `services/ml/matching/frozen_scoring.py`:
  - Zero `scikit-learn` and zero `numpy` imports (pure Python `math`, stdlib, and `pydantic`).
  - Exposes `load_and_verify_frozen_bundle(...)`, `verify_frozen_bundle(...)`, `score_feature_vector(...)`, `score_cohort_pair(...)`, `score_cohort_pairs(...)`, `VerifiedFrozenBundle`, and `FrozenScoringError`.

## Scoring Transform and Gate Status

For an input feature vector `x` matching `FEATURE_NAMES` (`matching-features-v1`, 17 deterministic pair features):

1. Standardize each feature: `z_i = (x_i - scaler_mean[i]) / scaler_scale[i]` (where `scaler_scale[i] > 0`).
2. Compute linear logit: `logit = intercept + sum(coefficients[i] * z_i)`.
3. Apply overflow-safe logistic sigmoid (`_stable_sigmoid`):
   - `1.0 / (1.0 + exp(-logit))` for `logit >= 0`
   - `exp(logit) / (1.0 + exp(logit))` for `logit < 0`

Gate metadata on every served score:

- `score_kind = "uncalibrated_logistic_score"`
- `threshold_scale = "uncalibrated_logistic_score"`
- `probability_calibrated = false`
- `gate_status = "shadow_only"`

These scores are uncalibrated ranking signals for bounded operator triage, not calibrated probabilities and not promotion evidence.

## Integrity Checks and Rejection Rules

`load_and_verify_frozen_bundle` rejects:

- Pickle, joblib, and binary numpy extensions (`.pkl`, `.pickle`, `.joblib`, `.npy`, `.npz`).
- Corrupt or non-UTF8 / non-JSON files and non-object JSON payloads.
- Schema violations, non-finite parameters, non-positive `scaler_scale`, invalid `classes` (must be `(0, 1)` with `positive_class = 1`), or `probability_calibrated != false`.
- `feature_names` or `feature_schema_sha256` drift from `services.ml.matching.experiment.FEATURE_NAMES`.
- Tampered `split_assignments_sha256`, `feature_implementation_sha256`, `model_parameters_sha256`, or `bundle_content_sha256`.
- Optional caller expectations: `expected_bundle_sha256` (raw file SHA-256), `expected_model_parameters_sha256`, `expected_model_version`, `expected_cohort`, and `verify_code_digests=True` (compares live digests of all 8 files in `FEATURE_CODE_PATHS`).

`score_feature_vector`, `score_cohort_pair`, and `score_cohort_pairs` also verify bundle schema and parameter/content hashes before scoring and reject wrong dimensions, booleans, and non-finite inputs.

## Tracked Pilot Bundle (`pilot_logreg_bundle.v1.json`)

Trained via `data/native-ml-py312/Scripts/python.exe` on `data/open_prices/matching/us_beverages_cohort.jsonl` and `services/ml/matching/pilot_labels.v1.jsonl` (`state_sha256`: `a8caa09b1a2331e2727bae66f198af3b94d766b4e112a638ff31c8b7a61b1313`) using `build_group_disjoint_splits(labels, seed=42)` and `GroupKFold` tuning inside `train_tune`, with `frozen_threshold` selected on `calibration` before evaluating `final_test`:

- `model_version`: `logreg-l2-c0.05-v1`
- `bundle_id`: `bundle-logreg-l2-c0.05-v1-d4bb242fe0cb`
- `frozen_threshold`: `0.7`
- `split_sizes`: `train_tune=117`, `calibration=51`, `final_test=67` (`26` families), `unknown_excluded=29`
- Inspected pilot diagnostics (`is_inspected_pilot_diagnostic=true`):
  - `logreg_calibration_ap`: `0.9411`
  - `logreg_test_ap`: `0.9587` (baseline `0.8512`, offline `hist-gbdt-shallow-v1` `0.969`)
  - `logreg_test_p10`: `1.0`, `logreg_test_p20`: `1.0`
  - `logreg_test_hp_yield`: `19`, `logreg_test_hp_precision`: `1.0`, `logreg_test_hp_lcb_95`: `null`

## Provenance and Parity Verification

The bundle records `trained_at`, `cohort_sha256`, `labels_sha256`, `split_assignments` and `split_assignments_sha256`, `code_file_digests`, `feature_implementation_sha256`, `base_git_commit`, `working_tree_dirty` and `dirty_paths`, `training_environment`, and `hyperparameters`.

Unrounded parity against the fitted `sklearn` `StandardScaler` + `LogisticRegression` pipeline is verified in `tests/test_matching_model_bundle.py` (`abs diff <= 1e-12`) across all 264 labeled pairs and edge-case inputs.
