# Model Card: Conformalized Quantile LightGBM (Flagship Model)

## Model Overview

- **Model family:** Three quantile `LGBMRegressor(objective="quantile")` estimators (`alpha in {0.10, 0.50, 0.90}`) wrapped with split Conformalized Quantile Regression (CQR) calibration and exact TreeSHAP attribution.
- **Target:** 14-day ahead normalized `unit_price` (`$/oz`, `$/ml`, or `$/count`).
- **Status:** Preparation phase (typed stubs in `services/ml/`; baseline LAG detector in `services/ml/baseline_detector.py` is active as the benchmark).

## Intended Use

1. Forecast calibrated `[P10, P50, P90]` unit-price intervals 14 days ahead.
2. Compute Buy or Wait recommendations with drop probability and expected savings, recorded in an append-only SHA-256 hash-chained ledger.
3. Flag Price Integrity Anomalies whenever observed unit price breaches calibrated `P90` after controlling for lagged CPI and PPI.
4. Decompose each forecast into macro cost push, package shrinkage (`weight_delta_pct`), and retailer repricing/seasonality via TreeSHAP.

## Evaluation and Leakage Controls

- **Validation:** Expanding Window Time-Series Cross-Validation (random K-Fold is forbidden).
- **Optimization:** Optuna minimizing mean Pinball Loss across P10, P50, and P90.
- **Point-in-time macro guard:** Verified by Hypothesis property test (`tests/test_macro_bridge_leakage.py`).
- **Monitoring:** Rolling empirical coverage with 95 percent Wilson interval (`coverage_alert = wilson_ci_high < target_coverage`) plus Evidently feature and target drift checks.

## Limitations

- Sample UI figures are generated from fictional brands and are clearly badged as sample data; they must never be cited as real market measurements.
- Count-based items (`rolls`, `sheets`, `ct`) cannot be directly compared to mass or volume items across categories.
