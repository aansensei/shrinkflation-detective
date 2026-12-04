# Model Card: Conformalized Quantile LightGBM (Flagship Model)

## Model Overview

- **Model family:** Three quantile `LGBMRegressor(objective="quantile")` estimators (`alpha in {0.10, 0.50, 0.90}`) wrapped with split Conformalized Quantile Regression (CQR) calibration and exact TreeSHAP attribution.
- **Target:** 14-day ahead normalized unit price in one currency per g, ml or ct.
- **Status:** Split CQR calibration implemented and tested on synthetic rank fixtures.
  Feature assembly supports injected point-in-time stores with synthetic leakage tests.
  Purged expanding-window evaluation and pinball loss support injected estimators.
  Attribution grouping checks signed additivity against an injected explanation.
  The synthetic Parquet training entry uses LightGBM, Optuna and local MLflow.
  The optional explanation and drift adapters use LightGBM and Evidently respectively.
  Fixture tests exercise the contracts. Native ML runs and registry use are unverified.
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

Native synthetic LightGBM, TreeSHAP and Evidently numbers are unavailable. The
local ml extra install failed during build environment setup with Windows DNS
error `[Errno 11001] getaddrinfo failed` for `/simple/setuptools/`, followed by
`No matching distribution found for setuptools>=69.0`. The bridge reached its
Parquet writer and reported `No module named 'pyarrow'`. The [local run commands](OPERATIONS.md#local-synthetic-model-evaluation)
produce synthetic diagnostics and a rolling last-value comparison on a compatible
machine. Fixture results are not reported as native model results.

The December 3 follow-up found Python 3.14.3 and no native ML modules. A binary-only
resolution of pyarrow>=17,<19 returned No matching distribution found. The Python
launcher reports no installed interpreter. The documented native environment uses
Python 3.11 and the existing api and ml extras; preview artifact validation imports
API types. Dependency declarations remain unchanged.

The native runner checks its dependencies before training. When native drift runs,
its measured result is carried into the synthetic health artifact consumed by the
API as well as native-run.json. Regression fixtures verify detected and unavailable
drift without measuring actual Evidently output. No native numbers are substituted.

## Limitations

- Sample UI figures are generated from fictional brands and are clearly badged as sample data; they must never be cited as real market measurements.
- Count-based items (`rolls`, `sheets`, `ct`) cannot be directly compared to mass or volume items across categories.
- P90 flags and attribution groups are not proof of deception or causal shrinkage.
- The local ledger detects changes relative to a trusted external checkpoint. It is
  single-writer and does not provide immutable storage.
- Wilson monitoring rejects unresolved labels and mixed cohorts. Its binomial interval
  is a diagnostic reference when evaluation forecasts are dependent. An unconfigured
  drift detector reports unknown rather than no drift. No live drift measurement is claimed.
