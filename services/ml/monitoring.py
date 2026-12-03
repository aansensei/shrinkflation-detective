"""Wilson coverage monitoring with explicit outcome clocks and injected drift checks.

Implementation references:
- evidentlyai/evidently: src/evidently/metric_preset/data_drift.py
- aansensei/macro-event-lab: pipeline/src/macro_event_lab/monitoring.py, arena/metrics.py
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite, sqrt
from pathlib import Path
from statistics import NormalDist
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, model_validator

from services.ml.macro_bridge.interface import ensure_utc
from services.ml.train import QUANTILES, pinball_loss


class EvaluationObservation(BaseModel):
    """A resolved forecast in one currency and base unit, with explicit synthetic status."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    model_version: str
    forecast_at: datetime
    target_at: datetime
    target_available_at: datetime
    target: float
    p10: float
    p50: float
    p90: float
    features: dict[str, float | None]
    currency: str
    base_unit: str
    is_synthetic: bool

    @model_validator(mode="after")
    def validate_clocks_and_bounds(self) -> EvaluationObservation:
        if not (ensure_utc(self.forecast_at) < ensure_utc(self.target_at)
                <= ensure_utc(self.target_available_at)):
            raise ValueError("Forecast, target and availability clocks must be ordered")
        if not self.p10 <= self.p50 <= self.p90:
            raise ValueError("Forecast quantiles must be ordered")
        return self


@dataclass(frozen=True)
class DriftResult:
    """A measured result from a configured detector, never an absent-check placeholder."""

    detected: bool
    features: tuple[str, ...]


class DriftDetector(Protocol):
    def evaluate(
        self, reference: list[dict[str, float | None]], current: list[dict[str, float | None]]
    ) -> DriftResult | None: ...


class EvidentlyDriftDetector:
    """Compare numeric features and resolved targets with Evidently DataDriftPreset."""

    def evaluate(
        self, reference: list[dict[str, float | None]], current: list[dict[str, float | None]]
    ) -> DriftResult | None:
        def observed(rows: list[dict[str, float | None]]) -> set[str]:
            return {name for row in rows for name, value in row.items() if value is not None}

        columns = sorted(observed(reference) & observed(current))
        if not columns:
            return None
        metrics = {item["metric"]: item["result"]
                   for item in self._report(reference, current, columns)["metrics"]}
        by_column = metrics["DataDriftTable"]["drift_by_columns"]
        return DriftResult(
            metrics["DatasetDriftMetric"]["dataset_drift"],
            tuple(name for name in columns if by_column[name]["drift_detected"]),
        )

    def _report(
        self, reference: list[dict[str, float | None]], current: list[dict[str, float | None]],
        columns: list[str],
    ) -> dict[str, Any]:
        import pandas as pd

        try:
            from evidently.legacy.metric_preset import DataDriftPreset
            from evidently.legacy.report import Report
        except ModuleNotFoundError as exc:
            if exc.name != "evidently.legacy":
                raise
            from evidently.metric_preset import DataDriftPreset
            from evidently.report import Report

        report = Report(metrics=[DataDriftPreset(columns=columns)])
        report.run(reference_data=pd.DataFrame(reference, columns=columns, dtype=float),
                   current_data=pd.DataFrame(current, columns=columns, dtype=float))
        return report.as_dict()


def wilson_interval(
    successes: int, total: int, *, confidence: float = 0.95
) -> tuple[float, float]:
    """Wilson score interval. Independence is a reference model, not a time-series guarantee.

    Formula: NIST e-Handbook, prc/section2/prc241.htm. Empty evaluation windows
    have no empirical proportion and are rejected rather than assigned fake coverage.
    """
    if type(successes) is not int or type(total) is not int or not 0 <= successes <= total:
        raise ValueError("Coverage counts must be integers with successes within total")
    if total <= 0 or not isfinite(confidence) or not 0 < confidence < 1:
        raise ValueError("A positive total and valid confidence level are required")
    z = NormalDist().inv_cdf((1 + confidence) / 2)
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    radius = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return max(0.0, center - radius), min(1.0, center + radius)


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
    data_drift_detected: bool | None
    drifted_features: list[str]
    evaluation_count: int
    is_synthetic: bool


def evaluate_model_health(
    reference_dataset_path: str,
    current_dataset_path: str,
    model_version: str,
    target_coverage: float = 0.80,
    *,
    evaluated_at: datetime | None = None,
    drift_detector: DriftDetector | None = None,
) -> ModelHealthReport:
    """Evaluate resolved JSONL forecasts and optional configured feature drift checks.

    Contract:
    - Computes empirical coverage over the rolling evaluation window and its 95% Wilson CI.
    - Sets `coverage_alert = True` when `wilson_ci_high < target_coverage`.
    - Rejects unresolved outcomes and mixed model/currency/unit/synthetic cohorts.
    - Missing drift detector yields None. EvidentlyDriftDetector is explicit opt-in.
    """
    if not isfinite(target_coverage) or not 0 < target_coverage < 1:
        raise ValueError("Target coverage must lie strictly between zero and one")
    cutoff = ensure_utc(evaluated_at or datetime.now(UTC))
    datasets = []
    for path in (reference_dataset_path, current_dataset_path):
        with Path(path).open(encoding="utf-8") as source:
            rows = [EvaluationObservation.model_validate(json.loads(line)) for line in source]
        if not rows:
            raise ValueError("Evaluation datasets must contain resolved forecasts")
        if any(row.model_version != model_version for row in rows):
            raise ValueError("Evaluation model versions must match")
        if any(ensure_utc(row.target_available_at) > cutoff for row in rows):
            raise ValueError("Evaluation targets must be available at evaluation time")
        datasets.append(rows)
    reference, current = datasets
    cohorts = {(row.currency, row.base_unit, row.is_synthetic) for rows in datasets for row in rows}
    if len(cohorts) != 1:
        raise ValueError("Evaluation cohorts must not mix currency, units or synthetic data")
    covered = sum(row.p10 <= row.target <= row.p90 for row in current)
    low, high = wilson_interval(covered, len(current))
    losses = [pinball_loss(
        [row.target for row in current], [getattr(row, name) for row in current], quantile
    ) for name, quantile in zip(("p10", "p50", "p90"), QUANTILES, strict=True)]
    drift = None
    if drift_detector is not None:
        drift = drift_detector.evaluate(
            [{**row.features, "observed_target": row.target} for row in reference],
            [{**row.features, "observed_target": row.target} for row in current],
        )
    return ModelHealthReport(
        model_version, cutoff, sum(losses) / len(losses), covered / len(current), low, high,
        high < target_coverage, None if drift is None else drift.detected,
        [] if drift is None else list(drift.features), len(current), current[0].is_synthetic,
    )
