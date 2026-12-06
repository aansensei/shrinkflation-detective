# Model Card: Conformalized Quantile LightGBM Forecasting Research

This card documents the existing 14-day forecasting workstream. The
[decision roadmap](REAL_DATA_ROADMAP.md) also adds a separate bounded
product-matching shadow experiment (`services/ml/matching/`, cohort `US:en:beverages`,
model `hist-gbdt-shallow-v1`, inspected offline pilot `AP = 0.9690` vs baseline `0.8512`,
`gate_status = shadow_only` pending prospective captures and timed clerical review).
That matching experiment never proves package lineage (`confirmed_successor` count `0`),
and all forecasting feasibility gates (`NO GO`) and synthetic forecasting results below
remain unchanged; matching approval cannot unlock 14-day price forecasting.

## Model Overview

- **Model family:** Three quantile `LGBMRegressor(objective="quantile")` estimators (`alpha in {0.10, 0.50, 0.90}`) wrapped with split Conformalized Quantile Regression (CQR) calibration and exact TreeSHAP attribution.
- **Target:** 14-day ahead normalized unit price in one currency per g, ml or ct.
- **Status:** Split CQR calibration implemented and tested on synthetic rank fixtures.
  Feature assembly supports injected point-in-time stores with synthetic leakage tests.
  Purged expanding-window evaluation and pinball loss support injected estimators.
  Attribution grouping checks signed additivity against an injected explanation.
  The synthetic Parquet training entry uses LightGBM, Optuna and local MLflow.
  The optional explanation and drift adapters use LightGBM and Evidently respectively.
  Fixture tests exercise the contracts. A native synthetic run verifies training,
  local model logging, TreeSHAP and Evidently. Registry use remains unverified.
  The baseline LAG detector is active as the benchmark. No production model is fitted.

## Real data feasibility

The read-only December 3, 2026 audit measured 261540 barcode-store-currency-basis
series from 331935 eligible observations. Median unambiguous history length is one
date and median inter-observation gap is 42 days. There are 3295 exact 14-day pairs,
but zero complete 45-day feature-target windows; the longest consecutive daily run
is five days. All eligible observations share one snapshot availability day.
These data do not support the planned daily normalized-price production model.
No real-data model was fitted. See [the computed audit](FORECAST_FEASIBILITY.md)
for counts, exclusions and the reproducible command. Synthetic pipeline tests must
remain labeled and cannot establish real predictive performance.

## Intended Use

1. Forecast calibrated `[P10, P50, P90]` unit-price intervals 14 days ahead.
2. Compute median-based Buy or Wait guidance with median-implied savings and a
   hash-chained ledger. Drop probability is unavailable from conformal intervals alone.
3. Flag Price Integrity Anomalies whenever observed unit price breaches calibrated `P90` after controlling for lagged CPI and PPI.
4. Decompose each forecast into macro cost push, package shrinkage (`weight_delta_pct`), and retailer repricing/seasonality via TreeSHAP.

## Evaluation and Leakage Controls

- **Validation:** Purged expanding windows for tuning. Later calibration and test
  windows each include 14 distinct origins and remain separate from tuning.
- **Optimization:** Optuna minimizing mean Pinball Loss across P10, P50, and P90.
- **Point-in-time macro guard:** Verified by Hypothesis property test (`tests/test_macro_bridge_leakage.py`).
- **Monitoring:** Rolling empirical coverage with 95 percent Wilson interval (`coverage_alert = wilson_ci_high < target_coverage`) plus Evidently feature and target drift checks.

## Synthetic calibration verification

The exhaustive five-score exchangeable fixture holds each score out once and
calibrates on the remaining four at alpha 0.20. Measured marginal coverage is
four of five, or 0.80. This is a finite-rank arithmetic test, not LightGBM or
real-price performance. Signed tightening and an infinite adjustment for insufficient
calibration size are tested separately. No empirical real-data coverage is available.

The [CQR paper](https://proceedings.neurips.cc/paper/2019/file/5103c3584b063c431bd1268e9b5e76fb-Paper.pdf)
requires exchangeability for marginal coverage. This implementation does not claim
that temporal dependence or distribution shift preserves that guarantee. Calibrated
interval endpoints do not identify individual tail probabilities or a drop-probability CDF.

## Native evaluation status

The December 3, 2026 native run completed on fictional seed 240, with 30 simulated
SKUs over 240 days. The normalized USD/g cohort contains 3528 rows from 18 SKUs:
2520 tuning rows, 252 calibration rows and 252 holdout rows. Tuning uses three
Optuna trials and three purged folds. The following numbers are measured synthetic
results from native-run.json, backtest.json and health.json, not fixture outputs.

| Synthetic holdout metric | LightGBM | Last known unit price |
| --- | --- | --- |
| Evaluated observations | 252 | 252 |
| Calibrated interval coverage | 200/252, 0.79365079 | 207/252, 0.82142857 |
| Raw P10 pinball loss, simulated USD/g | 0.000319668785 | 0.000139973510 |
| Raw P50 pinball loss, simulated USD/g | 0.000416904808 | 0.000194284840 |
| Raw P90 pinball loss, simulated USD/g | 0.000925323946 | 0.000248596171 |
| Mean raw pinball loss, simulated USD/g | 0.000553965846 | 0.000194284840 |

The baseline predicts the last known unit price for all three raw quantiles. Its
interval radius is calibrated separately using the same calibration cohort.
LightGBM does not beat this baseline on any raw pinball loss in this run, and has
lower interval coverage. This is pipeline verification, not evidence supporting
model selection or deployment. Eight rolling windows use seven distinct origins.

The LightGBM coverage Wilson 95 percent interval is [0.73945774, 0.83902551]. Its
upper bound exceeds 0.80, so the configured coverage alert is false. Dependent
forecast rows do not acquire an independent-sample coverage guarantee.
The CQR adjustment is 0.00002060877745 simulated USD/g. Selected parameters are
learning_rate 0.02757359293934948, num_leaves 46 and n_estimators 157.

Native TreeSHAP grouped additivity error is 2.0816681711721685e-17. Evidently
reports no dataset-level drift but flags rolling_vol_30d and weight_delta_pct
individually. The native summary and API-readable synthetic health report agree
on model identity, observation count, coverage, drift result and flagged features.

The tested Windows stack is Python 3.12.13, LightGBM 4.6.0, NumPy 2.5.5,
PyArrow 18.1.0, MLflow 2.22.5 and Evidently 0.7.23. The same first fold produced
an access violation while setting labels with LightGBM 4.7.0. Selecting 4.6.0
inside the existing dependency range allowed the complete run on this host.
The exact native cause and behavior on other stacks remain unverified.
Project dependency declarations are unchanged. See the
[reproduction commands](OPERATIONS.md#local-synthetic-model-evaluation).

Seventeen validated forecast files retain the simulation target of August 28,
2026. Health is evaluated on that date and expires seven days later. These
historical previews are expired under the current clock and correctly return
not_ready. Their timestamps are not shifted to imply a current forecast. Local
models are logged, but no real-data or production model is deployed.

## Limitations

- Sample UI figures are generated from fictional brands and are clearly badged as sample data; they must never be cited as real market measurements.
- Count-based items (`rolls`, `sheets`, `ct`) cannot be directly compared to mass or volume items across categories.
- P90 flags and attribution groups are not proof of deception or causal shrinkage.
- The local ledger detects changes relative to a trusted external checkpoint. It is
  single-writer and does not provide immutable storage.
- Wilson monitoring rejects unresolved labels and mixed cohorts. Its binomial interval
  is a diagnostic reference when evaluation forecasts are dependent. An unconfigured
  drift detector reports unknown rather than no drift. No live drift measurement is claimed.

## Matching pilot limitations

The matching pilot is separate from forecasting. Its single-pass metadata labels,
inspected family-disjoint test split and selected candidate distribution do not
establish deployment precision, calibration or independent label quality. The
19/19 empirical high-priority precision has an unavailable population lower bound.
Pilot Platt diagnostics are reported descriptively; the public UI exposes no
calibrated probabilities. Promotion requires an independently adjudicated,
prospectively reserved evaluation and a timed reviewer pilot. The append-only
review-event contract (`services/ml/matching/review_events.py`), local review
workbench (`ReviewWorkbench.tsx`), and prospective manifest/runner
(`services/ml/matching/prospective_eval.py`) are implemented; prospective
evaluation returns `blocked` until post-cutoff independent captures and
adjudications are collected. The ranked artifact remains an offline preview, and
public serving stays explicitly unavailable until validated.
