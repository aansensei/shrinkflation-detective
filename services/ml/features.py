"""Typed stub for Phase 3 feature engineering pipeline.

Reference repos to read before implementation (via shrinkflation-references):
- aansensei/macro-event-lab: pipeline/src/macro_event_lab/pit.py
- microsoft/LightGBM: python-package/lightgbm/sklearn.py
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from services.ml.macro_bridge.interface import PointInTimeMacro


@dataclass(frozen=True)
class ProductFeatureVector:
    """Leak-free feature row for one SKU at `as_of_utc`."""

    product_id: str
    as_of_utc: datetime
    lag_7d: float
    lag_14d: float
    lag_30d: float
    rolling_vol_30d: float
    weight_delta_pct: float
    cms_reprice_30d: int
    cpi_food_yoy: float
    ppi_finished_yoy: float
    days_to_major_holiday: int


def build_feature_frame(
    product_ids: list[str],
    forecast_time: datetime,
    macro_source: PointInTimeMacro,
) -> list[ProductFeatureVector]:
    """Assemble online and offline training features strictly respecting `forecast_time`.

    Contract:
    - Reads price lags from Cassandra (`price_observations`) with `observed_at <= forecast_time`.
    - Reads `weight_delta_pct` from PostgreSQL (`v_product_weight_delta`).
    - Reads `cms_reprice_30d` from Redis or Count-Min Sketch state.
    - Reads lagged CPI/PPI via `macro_source.get_asof(..., forecast_time)` so no future
      macro vintage can leak into training or inference rows.
    """
    raise NotImplementedError("phase 3: leak-free feature store assembly pipeline")
