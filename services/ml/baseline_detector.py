"""Transparent LAG-based baseline shrinkflation detector and monthly SFI calculator.

Ported from legacy `src/sfi_calculator.py` to serve as the benchmark that the flagship
Conformalized Quantile LightGBM model must outperform.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

SHRINK_THRESHOLD = 0.01
PRICE_HOLD_TOLERANCE = 0.99


@dataclass(frozen=True)
class PriceSnapshot:
    """Normalized product snapshot at a point in time."""

    snapshot_id: int
    product_id: int
    name: str
    brand: str
    category: str
    snapshot_date: date
    weight_normalized: float
    price: float | None = None
    price_per_unit: float | None = None


@dataclass(frozen=True)
class ShrinkflationPairEvent:
    """Consecutive-snapshot comparison for a single SKU."""

    snapshot_id: int
    product_id: int
    name: str
    brand: str
    category: str
    snapshot_date: date
    prev_snapshot_date: date
    weight_normalized: float
    prev_weight: float
    price: float | None
    prev_price: float | None
    is_shrinkflation: bool
    weight_change_pct: float
    price_change_pct: float | None
    unit_price_change_pct: float | None


@dataclass(frozen=True)
class MonthlySfiRow:
    """Monthly Shrinkflation Index (SFI) rollup per category."""

    category: str
    month: str
    shrink_events: int
    total_pairs: int
    unique_skus: int
    sfi: float


def detect_shrinkflation_pairs(
    snapshots: list[PriceSnapshot],
    threshold: float = SHRINK_THRESHOLD,
) -> list[ShrinkflationPairEvent]:
    """Compare consecutive snapshots per product using the LAG baseline rule.

    A pair is flagged when normalized weight drops by more than `threshold` (default 1%)
    while shelf price does not fall by more than 1% (or when price is missing).
    """
    grouped: dict[int, list[PriceSnapshot]] = defaultdict(list)
    for snap in snapshots:
        if snap.weight_normalized > 0:
            grouped[snap.product_id].append(snap)

    events: list[ShrinkflationPairEvent] = []
    for product_snaps in grouped.values():
        ordered = sorted(product_snaps, key=lambda s: (s.snapshot_date, s.snapshot_id))
        for prev, curr in zip(ordered, ordered[1:], strict=False):
            weight_dropped = curr.weight_normalized < prev.weight_normalized * (1.0 - threshold)
            price_did_not_fall = (
                curr.price is None
                or prev.price is None
                or curr.price >= prev.price * PRICE_HOLD_TOLERANCE
            )
            flagged = bool(weight_dropped and price_did_not_fall)

            weight_change_pct = round(
                ((curr.weight_normalized - prev.weight_normalized) / prev.weight_normalized)
                * 100.0,
                2,
            )
            price_change_pct = (
                round(((curr.price - prev.price) / prev.price) * 100.0, 2)
                if curr.price is not None and prev.price is not None and prev.price != 0
                else None
            )
            unit_change_pct = (
                round(
                    ((curr.price_per_unit - prev.price_per_unit) / prev.price_per_unit) * 100.0,
                    2,
                )
                if (
                curr.price_per_unit is not None
                and prev.price_per_unit is not None
                and prev.price_per_unit != 0
            )
                else None
            )

            events.append(
                ShrinkflationPairEvent(
                    snapshot_id=curr.snapshot_id,
                    product_id=curr.product_id,
                    name=curr.name,
                    brand=curr.brand,
                    category=curr.category,
                    snapshot_date=curr.snapshot_date,
                    prev_snapshot_date=prev.snapshot_date,
                    weight_normalized=curr.weight_normalized,
                    prev_weight=prev.weight_normalized,
                    price=curr.price,
                    prev_price=prev.price,
                    is_shrinkflation=flagged,
                    weight_change_pct=weight_change_pct,
                    price_change_pct=price_change_pct,
                    unit_price_change_pct=unit_change_pct,
                )
            )

    return sorted(events, key=lambda e: (e.snapshot_date, e.category, e.name))


def compute_monthly_sfi(events: list[ShrinkflationPairEvent]) -> list[MonthlySfiRow]:
    """Aggregate pair-level shrinkflation flags into the monthly category SFI."""
    buckets: dict[tuple[str, str], list[ShrinkflationPairEvent]] = defaultdict(list)
    for event in events:
        month_key = event.snapshot_date.strftime("%Y-%m")
        buckets[(event.category, month_key)].append(event)

    rows: list[MonthlySfiRow] = []
    for (category, month), items in sorted(buckets.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        shrink_events = sum(1 for item in items if item.is_shrinkflation)
        total_pairs = len(items)
        unique_skus = len({item.product_id for item in items})
        sfi = round((shrink_events / total_pairs) * 100.0, 2) if total_pairs > 0 else 0.0
        rows.append(
            MonthlySfiRow(
                category=category,
                month=month,
                shrink_events=shrink_events,
                total_pairs=total_pairs,
                unique_skus=unique_skus,
                sfi=sfi,
            )
        )
    return rows
