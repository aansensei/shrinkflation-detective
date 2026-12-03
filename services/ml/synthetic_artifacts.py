"""Write local, expiring artifacts from measured synthetic model output."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from services.api.forecast_routes import ForecastArtifact, model_health_status
from services.api.local_artifacts import FORECAST_PREFIX, HEALTH_KEY, artifact_path
from services.ml.cqr import ConformalInterval
from services.ml.macro_bridge.interface import ensure_utc
from services.ml.monitoring import ModelHealthReport, wilson_interval
from services.ml.train import TrainingObservation


def _write(folder: Path, key: str, payload: dict[str, Any], expires: datetime) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    document = json.dumps(
        {"schema_version": 1, "expires_at": expires.isoformat(), "payload": payload},
        allow_nan=False, indent=2,
    ) + "\n"
    with NamedTemporaryFile(mode="w", dir=folder, delete=False, encoding="utf-8") as handle:
        temporary = Path(handle.name)
        handle.write(document)
    try:
        temporary.replace(artifact_path(folder, key))
    finally:
        temporary.unlink(missing_ok=True)


def write_synthetic_forecast(folder: Path, artifact: ForecastArtifact) -> None:
    """Publish a validated simulated forecast until its original target clock."""
    if not artifact.is_sample:
        raise ValueError("Local forecast artifacts must declare sample data")
    _write(folder, f"{FORECAST_PREFIX}{artifact.product_id}",
           artifact.model_dump(mode="json"), ensure_utc(artifact.target_at))


def write_synthetic_health(folder: Path, report: ModelHealthReport) -> None:
    """Publish validated synthetic diagnostics for seven days after evaluation."""
    if not report.is_synthetic:
        raise ValueError("Local model health must declare synthetic data")

    class InMemoryHealth:
        def get_cached_json(self, key: str) -> ModelHealthReport:
            return report

    issue_time = ensure_utc(report.evaluated_at_utc)
    response = model_health_status(InMemoryHealth(), as_of=issue_time)
    if response.status != "ready":
        raise ValueError("Model health is invalid")
    _write(folder, HEALTH_KEY, response.model_dump(mode="json")["report"],
           issue_time + timedelta(days=7))


def export_training_artifacts(
    folder: Path, model_version: str, holdout: list[TrainingObservation],
    predictions: dict[float, list[float]], *, correction: float, holdout_loss: float,
    observed_coverage: float,
) -> None:
    """Use the original simulation clocks and omit intervals unsuitable for serving."""
    latest: dict[str, int] = {}
    for i, row in enumerate(holdout):
        previous = latest.get(row.product_id)
        if previous is None or row.as_of_utc > holdout[previous].as_of_utc:
            latest[row.product_id] = i
    for product_id, i in latest.items():
        row = holdout[i]
        lower, upper = sorted((predictions[0.10][i], predictions[0.90][i]))
        median = predictions[0.50][i]
        if not lower - correction <= median <= upper + correction or median <= 0:
            continue
        write_synthetic_forecast(folder, ForecastArtifact(
            product_id=product_id, model_version=model_version, forecast_at=row.as_of_utc,
            target_at=row.target_at, currency=row.currency, base_unit=row.base_unit, is_sample=True,
            interval=ConformalInterval(lower - correction, median, upper + correction,
                                       correction, 0.8),
        ))
    count = len(holdout)
    low, high = wilson_interval(round(observed_coverage * count), count)
    write_synthetic_health(folder, ModelHealthReport(
        model_version, max(row.target_available_at for row in holdout), holdout_loss,
        observed_coverage, low, high, high < 0.8, None, [], count, True,
    ))
