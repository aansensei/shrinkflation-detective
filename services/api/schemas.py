"""Pydantic v2 API response schemas mirrored by the Next.js TypeScript client."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class FreshnessStatus(BaseModel):
    source: str
    status: Literal["ok", "stale", "error", "sample"]
    as_of_utc: str
    message: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    environment: str
    sample_mode: bool
    redis_connected: bool
    version: str = "0.1.0"


class WallOfShameItem(BaseModel):
    id: str
    name: str
    brand: str
    retailer: str
    category: str
    old_size: str
    new_size: str
    weight_delta_pct: float
    shelf_price: float
    unit_price_display: float
    unit_label: str
    unit_price_inflation_pct: float
    p90_anomaly: bool
    observed_at: str


class WallOfShameResponse(BaseModel):
    is_sample: bool
    freshness: FreshnessStatus
    items: list[WallOfShameItem]


class HistoryPoint(BaseModel):
    date: str
    unit_price: float
    shelf_price: float
    size_label: str


class ForecastPoint(BaseModel):
    date: str
    p10: float
    p50: float
    p90: float


class ShapBreakdown(BaseModel):
    base_value: float
    macro_cost_push: float
    package_shrinkage: float
    retailer_repricing: float
    predicted_unit_price: float


class ProductInspectorResponse(BaseModel):
    is_sample: bool
    freshness: FreshnessStatus
    product: WallOfShameItem
    verdict: Literal["BUY", "WAIT"]
    drop_probability: float = Field(ge=0.0, le=1.0)
    expected_savings_pct: float
    history: list[HistoryPoint]
    forecast_14d: list[ForecastPoint]
    shap: ShapBreakdown


class MacroComparisonPoint(BaseModel):
    month: str
    cpi_food_yoy: float
    ppi_finished_yoy: float
    real_shelf_inflation_yoy: float


class MlopsHealthMetrics(BaseModel):
    model_version: str
    pinball_loss_mean: float
    cqr_coverage_pct: float
    wilson_ci_low_pct: float
    wilson_ci_high_pct: float
    target_coverage_pct: float
    drift_status: Literal["stable", "watch", "drift_detected"]
    last_trained_utc: str


class MacroHealthResponse(BaseModel):
    is_sample: bool
    freshness: FreshnessStatus
    series: list[MacroComparisonPoint]
    mlops: MlopsHealthMetrics
