"""Typed stub for Phase 3 Conformalized Quantile Regression (CQR) calibration.

Reference repos to read before implementation (via shrinkflation-references):
- scikit-learn-contrib/MAPIE: mapie/regression/quantile_regression.py
- aansensei/macro-event-lab: pipeline/src/macro_event_lab/arena/conformal.py, calibration.py
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ConformalInterval:
    """Calibrated 14-day unit-price quantile forecast."""

    p10: float
    p50: float
    p90: float
    conformity_adjustment: float
    target_coverage: float


def calibrate_cqr(
    y_calib: list[float],
    raw_p10: list[float],
    raw_p90: list[float],
    alpha: float = 0.20,
) -> float:
    """Compute finite-sample split CQR adjustment quantile on a holdout calibration fold.

    Contract:
    - Computes nonconformity scores `max(raw_p10 - y, y - raw_p90)`.
    - Returns the `(1 - alpha) * (1 + 1/n)` empirical quantile adjustment `q_hat` to widen
      or tighten `[P10, P90]` so finite-sample coverage holds under distribution shift.
    """
    raise NotImplementedError("phase 3: split CQR calibration using MAPIE or custom quantile")
