"""Typed stub for Phase 4 Buy/Wait decision engine and hash-chained forecast ledger.

Reference repos to read before implementation (via shrinkflation-references):
- aansensei/macro-event-lab: pipeline/src/macro_event_lab/ledger.py, ledger_track.py
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from services.ml.cqr import ConformalInterval


@dataclass(frozen=True)
class BuyWaitDecision:
    """Actionable purchase recommendation derived from calibrated `[P10, P50, P90]`."""

    product_id: str
    as_of_utc: datetime
    verdict: Literal["BUY", "WAIT"]
    drop_probability: float
    expected_savings_pct: float
    current_unit_price: float
    forecast_interval: ConformalInterval
    ledger_entry_hash: str


def evaluate_buy_or_wait(
    product_id: str,
    current_unit_price: float,
    interval: ConformalInterval,
    as_of_utc: datetime,
    prev_ledger_hash: str,
) -> BuyWaitDecision:
    """Compute Buy or Wait guidance and append an immutable SHA-256 hash-chained ledger row.

    Contract:
    - Estimates 14-day drop probability from where `current_unit_price` lies inside
      `[interval.p10, interval.p50, interval.p90]`.
    - Computes `entry_hash` chained to `prev_ledger_hash` so past calls cannot be altered quietly.
    """
    raise NotImplementedError("phase 4: Buy/Wait decision engine and hash-chained ledger")
