"""Median-price guidance and a single-writer tamper-evident local forecast ledger.

Implementation references:
- aansensei/macro-event-lab: pipeline/src/macro_event_lab/ledger.py, ledger_track.py
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from math import isfinite
from pathlib import Path
from typing import Any, Literal

from services.ml.cqr import ConformalInterval, validate_actionable_interval
from services.ml.macro_bridge.interface import ensure_utc


@dataclass(frozen=True)
class BuyWaitDecision:
    """A median comparison with no unidentified probability or expectation claim.

    expected_savings_pct retains the interface name but is explicitly the positive
    median-implied savings percentage, not an expected-value estimate.
    """

    product_id: str
    as_of_utc: datetime
    verdict: Literal["BUY", "WAIT"]
    drop_probability: float | None
    expected_savings_pct: float
    current_unit_price: float
    forecast_interval: ConformalInterval
    ledger_entry_hash: str
    previous_ledger_hash: str
    probability_method: Literal["unavailable_from_interval"] = "unavailable_from_interval"


def _hash(previous: str, payload: dict[str, Any]) -> str:
    if previous and re.fullmatch(r"[0-9a-f]{64}", previous) is None:
        raise ValueError("Previous ledger hash must be empty or a lowercase SHA-256")
    body = {"schema_version": 1, "previous_hash": previous, "decision": payload}
    return hashlib.sha256(json.dumps(
        body, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()).hexdigest()


def _payload(decision: BuyWaitDecision) -> dict[str, Any]:
    payload = asdict(decision)
    payload.pop("ledger_entry_hash")
    payload.pop("previous_ledger_hash")
    payload["as_of_utc"] = ensure_utc(decision.as_of_utc).isoformat()
    return payload


def evaluate_buy_or_wait(
    product_id: str,
    current_unit_price: float,
    interval: ConformalInterval,
    as_of_utc: datetime,
    prev_ledger_hash: str,
) -> BuyWaitDecision:
    """Construct guidance and its chain hash. Persistence is explicit via append_decision.

    Contract:
    WAIT means current price exceeds the median forecast. BUY includes equality.
    A conformal interval does not determine a CDF, so drop_probability stays None.
    Hashes detect edits relative to a trusted tip; they do not make local files immutable.
    """
    validate_actionable_interval(interval)
    if not isfinite(current_unit_price) or current_unit_price <= 0:
        raise ValueError("Current unit price must be finite and positive")
    result = BuyWaitDecision(
        product_id, ensure_utc(as_of_utc), "WAIT" if current_unit_price > interval.p50 else "BUY",
        None, max(0.0, (1 - interval.p50 / current_unit_price) * 100), current_unit_price,
        interval, "", prev_ledger_hash,
    )
    return BuyWaitDecision(
        **{**asdict(result), "forecast_interval": interval,
           "ledger_entry_hash": _hash(prev_ledger_hash, _payload(result))}
    )


def verify_ledger(path: Path, *, expected_tip: str | None = None) -> str:
    """Check every link and optional externally trusted tip to detect truncation or rewriting."""
    previous = ""
    if path.exists():
        with path.open(encoding="utf-8") as source:
            for line in source:
                entry = json.loads(line)
                if entry["schema_version"] != 1 or entry["previous_hash"] != previous:
                    raise ValueError("Ledger chain link mismatch")
                digest = _hash(previous, entry["decision"])
                if digest != entry["entry_hash"]:
                    raise ValueError("Ledger entry hash mismatch")
                previous = digest
    if expected_tip is not None and previous != expected_tip:
        raise ValueError("Ledger tip does not match the trusted checkpoint")
    return previous


def append_decision(path: Path, decision: BuyWaitDecision) -> None:
    """Append only after validating the whole chain. The caller guarantees a single writer."""
    tip = verify_ledger(path)
    if decision.previous_ledger_hash != tip:
        raise ValueError("Ledger chain does not extend the current tip")
    payload = _payload(decision)
    if _hash(tip, payload) != decision.ledger_entry_hash:
        raise ValueError("Decision hash mismatch")
    entry = {"schema_version": 1, "previous_hash": tip, "decision": payload,
             "entry_hash": decision.ledger_entry_hash}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as target:
        target.write(json.dumps(entry, sort_keys=True, allow_nan=False) + "\n")
