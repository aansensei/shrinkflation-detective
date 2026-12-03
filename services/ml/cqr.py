"""Finite-sample split conformalized quantile regression calibration.

Implementation references:
- scikit-learn-contrib/MAPIE: mapie/regression/quantile_regression.py
- aansensei/macro-event-lab: pipeline/src/macro_event_lab/arena/conformal.py, calibration.py
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from math import inf, isfinite


@dataclass(frozen=True)
class ConformalInterval:
    """Conformal interval endpoints and the underlying model's median forecast.

    Endpoint names retain the model interface; calibration controls joint interval
    coverage, not the individual tail probabilities or a complete predictive CDF.
    """

    p10: float
    p50: float
    p90: float
    conformity_adjustment: float
    target_coverage: float


def validate_actionable_interval(interval: ConformalInterval) -> None:
    """Reject unavailable, crossed or unbounded forecasts before actionable decisions."""
    if not all(isfinite(value) for value in (
        interval.p10, interval.p50, interval.p90, interval.conformity_adjustment,
        interval.target_coverage,
    )):
        raise ValueError("Actionable intervals must be finite")
    if not interval.p10 <= interval.p50 <= interval.p90 or interval.p50 <= 0:
        raise ValueError("Actionable interval endpoints must be ordered with a positive median")
    if not 0 < interval.target_coverage < 1:
        raise ValueError("Target coverage must lie strictly between zero and one")


def calibrate_cqr(
    y_calib: list[float],
    raw_p10: list[float],
    raw_p90: list[float],
    alpha: float = 0.20,
) -> float:
    """Compute finite-sample split CQR adjustment quantile on a holdout calibration fold.

    Contract:
    - Computes nonconformity scores `max(raw_p10 - y, y - raw_p90)`.
    - Selects rank ceil((n + 1) * (1 - alpha)) without interpolation.
    - Returns infinity when the required rank exceeds the calibration size.
    - Signed scores allow tightening. The marginal coverage guarantee requires
      exchangeability and a model fitted independently of calibration labels.
      Temporal dependence and distribution shift do not inherit that guarantee.
    """
    n = len(y_calib)
    if not n or len(raw_p10) != n or len(raw_p90) != n:
        raise ValueError("Calibration arrays must be nonempty and have equal lengths")
    if not isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must be finite and strictly between zero and one")
    scores = []
    for y, lower, upper in zip(y_calib, raw_p10, raw_p90, strict=True):
        if not all(isfinite(value) for value in (y, lower, upper)) or lower > upper:
            raise ValueError("Calibration values must be finite with ordered bounds")
        score = max(lower - y, y - upper)
        if not isfinite(score):
            raise ValueError("Calibration score exceeds finite numeric range")
        scores.append(score)
    # Decimal arithmetic keeps an exact rank boundary from rounding up twice.
    rank = int(((n + 1) * (1 - Decimal(str(alpha)))).to_integral_value(rounding=ROUND_CEILING))
    return inf if rank > n else sorted(scores)[rank - 1]
