# Forecast feasibility

Computed at 2026-12-03T09:21:28.613069+00:00 from the local Open Prices state.
Source state SHA-256: `a8caa09b1a2331e2727bae66f198af3b94d766b4e112a638ff31c8b7a61b1313`.

## Measured retrospective histories

Series keys are barcode, store, currency and price basis. Category-only rows
are excluded. Invalid and duplicate observations are excluded. Conflicting
same-day prices remain counted as conflicts but cannot supply a training date.

| Metric | Computed value |
| --- | --- |
| input_rows | 352622 |
| eligible_barcode_rows | 331935 |
| series | 261540 |
| observed_series_dates | 323021 |
| conflicting_series_dates | 1319 |
| unambiguous_series_dates | 321702 |
| first_price_date | 2010-07-08 |
| last_price_date | 2026-12-02 |
| snapshot_availability_days | 1 |
| gap_pairs | 60872 |
| consecutive_day_pairs | 984 |
| series_with_14_day_span | 28890 |
| exact_14_day_pairs | 3295 |
| series_with_exact_14_day_pair | 2405 |
| complete_45_day_windows | 0 |
| series_with_complete_45_day_window | 0 |
| series_with_130_day_run | 0 |
| date_counts.min | 0 |
| date_counts.median | 1.0 |
| date_counts.p90 | 2 |
| date_counts.max | 168 |
| gaps_days.min | 1 |
| gaps_days.median | 42.0 |
| gaps_days.p90 | 371 |
| gaps_days.max | 2836 |
| longest_daily_run.min | 0 |
| longest_daily_run.median | 1.0 |
| longest_daily_run.p90 | 1 |
| longest_daily_run.max | 5 |
| Series with at least 2 unambiguous dates | 32673 |
| Series with at least 14 unambiguous dates | 367 |
| Series with at least 30 unambiguous dates | 82 |
| Series with at least 60 unambiguous dates | 17 |
| Series with at least 90 unambiguous dates | 5 |

## Training interpretation

Real model training: **NO GO**.
Gate reasons: no_complete_normalized_45_day_window, no_130_day_screening_streak, historical_revision_availability_unverified.

A long span is not a daily series. Exact 14-day pairs require an actually
observed target date. A complete feature-target window requires every date
from origin minus 30 through origin plus 14, including the origin. No forward
fill, interpolation or current package size is used in these counts.

The stricter retrospective screening threshold is a 130-day consecutive run:
30 initial labeled origins, a 14-day purge and three 14-origin validation blocks,
plus 44 days for feature and target endpoints. This is a feasibility screen,
not a fitted model result, and does not reserve a calibration or final test fold.

Real package shelf-price data may support descriptive analysis and sparse
last-observation benchmarks, evaluated only on observed targets. Retrospective
research must label snapshot availability limits. Current product metadata
cannot establish historical unit prices or shrinkage.

The audit finds 0 series with at least
one complete daily window and
0 series passing the stricter run threshold.
These counts alone do not establish independent series or valid coverage.

Do not train or advertise the production 14-day normalized-price model from
these package histories. Daily quantity evidence, point-in-time price revisions,
separate temporal calibration and holdout data are still required. Use explicitly
labeled synthetic data to exercise dense feature engineering, quantile training,
calibration, attribution and shrinkage decisions until those requirements are met.
No model was fitted and no predictive accuracy or coverage is claimed here.

## Reproduction

```powershell
python -m services.ml.readiness
python scripts/assess_readiness.py
.venv/Scripts/python.exe -m services.ml.forecast_feasibility
```

The readiness CLI (`services/ml/readiness.py`) opens SQLite with `mode=ro` using
base dependencies only, verifies schema and payloads, writes `readiness.json`
and `readiness.md` under ignored `data/open_prices/silver/`, exits 0 for valid
`NO GO` / `not_ready` decisions without invoking training, and exits 1 on
missing or corrupt input. Re-running against `data/open_prices/state.sqlite3`
on December 6, 2026 UTC (`state_sha256` `a8caa09b...`) produced identical counts
and `NO GO`. `services.ml.forecast_feasibility` also writes `feasibility.json`,
`feasibility-series.csv`, and this report. None of these commands triggers
collection, training, remote database writes or workflow changes.
