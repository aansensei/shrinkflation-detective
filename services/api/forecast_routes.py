"""Typed artifact endpoints keep unavailable forecasts distinct from sample screens."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from math import isfinite
from pathlib import Path
from typing import Any, Literal, Protocol

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator

from services.api.local_artifacts import FORECAST_PREFIX, HEALTH_KEY, LocalSyntheticArtifactReader
from services.api.redis_store import RedisFeatureReader
from services.ml.cqr import ConformalInterval, validate_actionable_interval
from services.ml.macro_bridge.interface import ensure_utc
from services.ml.monitoring import ModelHealthReport

router = APIRouter()


class ArtifactCache(Protocol):
    def get_cached_json(self, key: str) -> Any: ...


_folder = os.getenv("SYNTHETIC_ARTIFACT_DIR")
_reader: ArtifactCache = LocalSyntheticArtifactReader(Path(_folder)) if _folder else (
    RedisFeatureReader()
)


class ForecastArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    product_id: str = Field(min_length=1)
    model_version: str = Field(min_length=1)
    forecast_at: datetime
    target_at: datetime
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    base_unit: Literal["g", "ml", "ct"]
    is_sample: bool
    interval: ConformalInterval

    @model_validator(mode="after")
    def validate_forecast(self) -> ForecastArtifact:
        validate_actionable_interval(self.interval)
        if ensure_utc(self.target_at) != ensure_utc(self.forecast_at) + timedelta(days=14):
            raise ValueError("Forecast artifact must have an exact 14-day horizon")
        return self


class ForecastResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    reason_code: ArtifactReason
    product_id: str
    forecast: ForecastArtifact | None = None
    message: str

    @model_validator(mode="after")
    def validate_state(self) -> ForecastResponse:
        sample = self.forecast.is_sample if self.forecast is not None else None
        _validate_response_state(self.status, self.reason_code, sample)
        if self.forecast is not None and self.forecast.product_id != self.product_id:
            raise ValueError("Forecast product must match the response product")
        return self


class ModelHealthResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    reason_code: ArtifactReason
    report: ModelHealthReport | None = None
    message: str

    @model_validator(mode="after")
    def validate_state(self) -> ModelHealthResponse:
        sample = self.report.is_synthetic if self.report is not None else None
        _validate_response_state(self.status, self.reason_code, sample)
        return self


ArtifactReason = Literal[
    "artifact_available", "synthetic_artifact", "artifact_missing", "artifact_invalid",
    "artifact_not_yet_available", "artifact_expired",
]
_HEALTH: TypeAdapter[ModelHealthReport] = TypeAdapter(ModelHealthReport)


def _validate_response_state(status: str, reason: ArtifactReason, sample: bool | None) -> None:
    if sample is not None:
        expected = "synthetic_artifact" if sample else "artifact_available"
        if status != "ready" or reason != expected:
            raise ValueError("Ready response must carry matching artifact and reason")
    elif status != "not_ready" or reason in {"synthetic_artifact", "artifact_available"}:
        raise ValueError("Unavailable response must carry an unavailable reason")


def forecast_for_product(
    product_id: str, cache: ArtifactCache, *, as_of: datetime
) -> ForecastResponse:
    """Accept only matching, issued, unexpired validated artifacts. Never fill from mocks."""
    cutoff = ensure_utc(as_of)
    payload = cache.get_cached_json(f"{FORECAST_PREFIX}{product_id}")
    reason: ArtifactReason = "artifact_missing"
    if payload is not None:
        try:
            artifact = ForecastArtifact.model_validate(payload)
            if artifact.product_id != product_id:
                reason = "artifact_invalid"
            elif ensure_utc(artifact.forecast_at) > cutoff:
                reason = "artifact_not_yet_available"
            elif cutoff >= ensure_utc(artifact.target_at):
                reason = "artifact_expired"
            else:
                reason = "synthetic_artifact" if artifact.is_sample else "artifact_available"
                return ForecastResponse(
                    status="ready", product_id=product_id, forecast=artifact,
                    reason_code=reason,
                    message="Validated forecast available.",
                )
        except (ValidationError, ValueError, TypeError):
            reason = "artifact_invalid"
    return ForecastResponse(status="not_ready", product_id=product_id,
                            reason_code=reason,
                            message="No validated forecast is available for this product.")


def model_health_status(cache: ArtifactCache, *, as_of: datetime) -> ModelHealthResponse:
    """Missing or invalid monitoring never becomes a fabricated healthy model."""
    cutoff = ensure_utc(as_of)
    payload = cache.get_cached_json(HEALTH_KEY)
    reason: ArtifactReason = "artifact_missing"
    if payload is not None:
        try:
            report = _HEALTH.validate_python(payload)
            if (
                report.model_version and report.evaluation_count > 0
                and all(isfinite(value) for value in (
                    report.pinball_loss_mean, report.empirical_coverage,
                    report.wilson_ci_low, report.wilson_ci_high,
                )) and report.pinball_loss_mean >= 0
                and 0 <= report.wilson_ci_low <= report.empirical_coverage
                <= report.wilson_ci_high <= 1
            ):
                if ensure_utc(report.evaluated_at_utc) > cutoff:
                    reason = "artifact_not_yet_available"
                else:
                    return ModelHealthResponse(
                        status="ready", report=report, message="Measured model health available.",
                        reason_code="synthetic_artifact" if report.is_synthetic
                        else "artifact_available",
                    )
            else:
                reason = "artifact_invalid"
        except (ValidationError, ValueError, TypeError):
            reason = "artifact_invalid"
    return ModelHealthResponse(status="not_ready", reason_code=reason,
                               message="No measured model health is available.")


@router.get("/api/v1/forecasts/{product_id}", response_model=ForecastResponse)
def product_forecast(product_id: str) -> ForecastResponse:
    return forecast_for_product(product_id, _reader, as_of=datetime.now(UTC))


@router.get("/api/v1/model/health", response_model=ModelHealthResponse)
def model_health() -> ModelHealthResponse:
    return model_health_status(_reader, as_of=datetime.now(UTC))
