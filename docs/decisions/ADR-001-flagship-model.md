# ADR-001: Single Flagship Model (Conformalized Quantile LightGBM + TreeSHAP)

- **Status:** Accepted
- **Date:** 2026-12-02

## Context

Retail price integrity requires three related capabilities: 14-day unit-price forecasting, Buy/Wait decision support with anomaly detection, and transparent factor attribution for consulting and forensic review. Maintaining separate unrelated model families increases operational drift and obscures explanations.

## Decision

Standardize on one deeply engineered flagship architecture: multi-quantile LightGBM (`P10`, `P50`, `P90`) calibrated with split Conformalized Quantile Regression (CQR) and explained with exact TreeSHAP. Retain the legacy LAG rule (`services/ml/baseline_detector.py`) solely as the transparent benchmark.

## Inspiration

Split conformal calibration, walk-forward validation, and Wilson coverage monitoring patterns are adapted from `aansensei/macro-event-lab` (`arena/conformal.py`, `arena/boosting.py`, `monitoring.py`) and `scikit-learn-contrib/MAPIE`.

## Consequences

- Single training, registry (MLflow), and monitoring (Evidently) lifecycle.
- Exact additive TreeSHAP decomposition without slow kernel approximations.
- No separate anomaly model to calibrate; P90 conformal breaches directly identify price anomalies.
