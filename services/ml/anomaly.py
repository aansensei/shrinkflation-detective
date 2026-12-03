"""Conformal upper-bound breaches with separate measured-quantity evidence.

Implementation references:
- scikit-learn-contrib/MAPIE: mapie/regression/quantile_regression.py
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import isfinite

from services.ml.cqr import ConformalInterval, validate_actionable_interval
from services.ml.macro_bridge.interface import ensure_utc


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
    weight_delta_pct: float | None,
    observed_at_utc: datetime,
) -> PriceIntegrityAnomaly:
    """Flag an upper-bound breach, not a causal claim of deception or shrinkage.

    Contract:
    - Marks `is_anomaly = observed_unit_price > interval.p90`.
    - Quantity evidence must come from independently measured historical packages.
      A current metadata edit is never sufficient. None means evidence is unavailable.
    """
    validate_actionable_interval(interval)
    if not isfinite(observed_unit_price) or observed_unit_price <= 0:
        raise ValueError("Observed unit price must be finite and positive")
    if weight_delta_pct is not None and not isfinite(weight_delta_pct):
        raise ValueError("Measured quantity change must be finite or missing")
    breached = observed_unit_price > interval.p90
    reason = "no_breach"
    if breached:
        reason = ("p90_breach_with_quantity_drop"
                  if weight_delta_pct is not None and weight_delta_pct < -1
                  else "p90_price_breach")
    return PriceIntegrityAnomaly(
        product_id, ensure_utc(observed_at_utc), observed_unit_price, interval.p90,
        max(0.0, (observed_unit_price / interval.p90 - 1) * 100), breached, reason,
    )
