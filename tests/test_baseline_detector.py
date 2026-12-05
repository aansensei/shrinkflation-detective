"""Tests for the ported LAG baseline shrinkflation detector and monthly SFI."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from services.ml.baseline_detector import (
    PriceSnapshot,
    compute_monthly_sfi,
    detect_shrinkflation_pairs,
)
from services.streaming.unit_normalizer import normalize

OUTPUTS_DIR = Path(__file__).parent / "fixtures" / "outputs"


def test_hidden_ounce_shrinkage_preserves_raw_labels_and_increases_unit_cost():
    earlier = normalize("10 oz", 4.99)
    later = normalize("8.5 oz", 4.99)
    assert earlier.raw_text == "10 oz" and later.raw_text == "8.5 oz"
    assert earlier.base_unit == later.base_unit == "g"
    assert earlier.weight_normalized is not None and later.weight_normalized is not None
    rows = [
        PriceSnapshot(
            snapshot_id=index,
            product_id=101,
            name="Northvale sample oats",
            brand="Northvale",
            category="snacks",
            snapshot_date=date(2026, 4, index),
            weight_normalized=weight,
            price=4.99,
            price_per_unit=4.99 / weight,
        )
        for index, weight in enumerate([earlier.weight_normalized, later.weight_normalized], 1)
    ]
    result = detect_shrinkflation_pairs(rows)[0]
    assert result.price_change_pct == 0
    assert result.weight_change_pct == -15
    assert result.unit_price_change_pct == 17.65
    assert result.is_shrinkflation is True


def test_flags_weight_drop_with_held_price() -> None:
    snapshots = [
        PriceSnapshot(
            snapshot_id=1,
            product_id=101,
            name="Sample Chips",
            brand="Northvale",
            category="snacks",
            snapshot_date=date(2026, 4, 1),
            weight_normalized=283.495,
            price=4.99,
            price_per_unit=1.7602,
        ),
        PriceSnapshot(
            snapshot_id=2,
            product_id=101,
            name="Sample Chips",
            brand="Northvale",
            category="snacks",
            snapshot_date=date(2026, 4, 8),
            weight_normalized=240.9708,
            price=4.99,
            price_per_unit=2.0708,
        ),
    ]
    events = detect_shrinkflation_pairs(snapshots)
    assert len(events) == 1
    assert events[0].is_shrinkflation is True
    assert events[0].weight_change_pct == -15.0

    sfi_rows = compute_monthly_sfi(events)
    assert len(sfi_rows) == 1
    assert sfi_rows[0].category == "snacks"
    assert sfi_rows[0].sfi == 100.0


def test_does_not_flag_when_price_drops_proportionally() -> None:
    snapshots = [
        PriceSnapshot(
            snapshot_id=1,
            product_id=202,
            name="Sample Juice",
            brand="Harborlight",
            category="beverages",
            snapshot_date=date(2026, 4, 1),
            weight_normalized=1000.0,
            price=5.00,
        ),
        PriceSnapshot(
            snapshot_id=2,
            product_id=202,
            name="Sample Juice",
            brand="Harborlight",
            category="beverages",
            snapshot_date=date(2026, 4, 8),
            weight_normalized=900.0,
            price=4.50,
        ),
    ]
    events = detect_shrinkflation_pairs(snapshots)
    assert len(events) == 1
    assert events[0].is_shrinkflation is False


def test_matches_legacy_sfi_fixture_outputs() -> None:
    """Recomputed monthly SFI matches the legacy sfi_monthly.csv fixture."""
    events_csv = OUTPUTS_DIR / "shrinkflation_events.csv"
    sfi_csv = OUTPUTS_DIR / "sfi_monthly.csv"

    expected_by_cat: dict[tuple[str, str], tuple[int, int, float]] = {}
    with sfi_csv.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            expected_by_cat[(row["category"], row["month"])] = (
                int(row["shrink_events"]),
                int(row["total_pairs"]),
                float(row["sfi"]),
            )

    from services.ml.baseline_detector import ShrinkflationPairEvent

    loaded_events: list[ShrinkflationPairEvent] = []
    with events_csv.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            loaded_events.append(
                ShrinkflationPairEvent(
                    snapshot_id=int(row["snapshot_id"]),
                    product_id=int(row["product_id"]),
                    name=row["name"],
                    brand=row["brand"],
                    category=row["category"],
                    snapshot_date=date.fromisoformat(row["snapshot_date"]),
                    prev_snapshot_date=date.fromisoformat(row["prev_snapshot_date"]),
                    weight_normalized=float(row["weight_normalized"]),
                    prev_weight=float(row["prev_weight"]),
                    price=float(row["price"]) if row["price"] else None,
                    prev_price=float(row["prev_price"]) if row["prev_price"] else None,
                    is_shrinkflation=row["is_shrinkflation"].lower() == "true",
                    weight_change_pct=float(row["weight_change_pct"]),
                    price_change_pct=float(row["price_change_pct"])
                    if row["price_change_pct"]
                    else None,
                    unit_price_change_pct=float(row["unit_price_change_pct"])
                    if row["unit_price_change_pct"]
                    else None,
                )
            )

    computed = compute_monthly_sfi(loaded_events)
    assert len(computed) == len(expected_by_cat)
    for item in computed:
        exp_shrink, exp_pairs, exp_sfi = expected_by_cat[(item.category, item.month)]
        assert item.shrink_events == exp_shrink
        assert item.total_pairs == exp_pairs
        assert item.sfi == exp_sfi
