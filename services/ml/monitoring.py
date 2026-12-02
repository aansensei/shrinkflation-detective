"""Typed stub for Phase 4 Evidently drift detection and Wilson coverage monitoring.

Reference repos to read before implementation (via shrinkflation-references):
- evidentlyai/evidently: src/evidently/metric_preset/data_drift.py
- aansensei/macro-event-lab: pipeline/src/macro_event_lab/monitoring.py, arena/metrics.py
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ModelHealthReport:
    """Rolling coverage and drift diagnostics surfaced on the MLOps Health screen."""

    model_version: str
    evaluated_at_utc: datetime
    pinball_loss_mean: float
    empirical_coverage: float
    wilson_ci_low: float
    wilson_ci_high: float
    coverage_alert: bool
    data_drift_detected: bool
    drifted_features: list[str]


def evaluate_model_health(
    reference_dataset_path: str,
    current_dataset_path: str,
    model_version: str,
    target_coverage: float = 0.80,
) -> ModelHealthReport:
    """Run Evidently data/target drift checks and rolling Wilson coverage bounds.

    Contract:
    - Computes empirical coverage over the rolling evaluation window and its 95% Wilson CI.
    - Sets `coverage_alert = True` when `wilson_ci_high < target_coverage`.
    - Runs Evidently `DataDriftPreset` and records any drifted feature columns.
    """
    raise NotImplementedError("phase 4: Evidently drift report and Wilson coverage monitor")
