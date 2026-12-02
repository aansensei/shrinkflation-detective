"""Typed stub for Phase 4 P90 conformal breach anomaly detector.

Reference repos to read before implementation (via shrinkflation-references):
- scikit-learn-contrib/MAPIE: mapie/regression/quantile_regression.py
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from services.ml.cqr import ConformalInterval


@dataclass(frozen=True)
class PriceIntegrityAnomaly:
    """Price integrity flag triggered when observed unit price breaches calibrated P90."""

    product_id: str
    observed_at_utc: datetime
    observed_unit_price: float
    conformal_p90: float
    breach_pct: float
    is_anomaly: bool
    reason: str


def detect_p90_breach(
    product_id: str,
    observed_unit_price: float,
    interval: ConformalInterval,
    weight_delta_pct: float,
    observed_at_utc: datetime,
) -> PriceIntegrityAnomaly:
    """Flag fake sales or stealth shrinkflation when observed unit price exceeds CQR P90.

    Contract:
    - Marks `is_anomaly = observed_unit_price > interval.p90`.
    - Classifies reason as `stealth_shrinkflation` when `weight_delta_pct < -1.0`,
      otherwise `p90_price_breach`.
    """
    raise NotImplementedError("phase 4: conformal P90 breach anomaly detector")
