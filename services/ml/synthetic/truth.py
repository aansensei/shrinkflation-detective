"""Ground-truth evidence and explicitly synthetic baseline diagnostics."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date as Date
from datetime import datetime
from typing import Any, Literal

from services.ml.baseline_detector import PriceSnapshot, detect_shrinkflation_pairs
from services.streaming.unit_normalizer import normalize

EventKind = Literal["shrinkflation", "promo", "fake_sale", "macro_shift"]


@dataclass(frozen=True)
class GroundTruthEvent:
    sku: str
    date: Date
    kind: EventKind
    magnitude: float
    before_value: float
    after_value: float
    reference_date: Date
    setup_date: Date | None = None
    reference_price: float | None = None
    is_synthetic: bool = True
    region: str = "synthetic"

    def to_record(self) -> dict[str, Any]:
        record = asdict(self)
        for key in ("date", "reference_date", "setup_date"):
            value = record[key]
            record[key] = value.isoformat() if value is not None else None
        return record


@dataclass(frozen=True)
class BaselineDiagnostics:
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float | None
    recall: float | None
    parse_rate: float
    misses: tuple[dict[str, Any], ...]
    is_synthetic: bool = True
    usage: str = "Simulation diagnostic only. Excluded from real reported metrics."


def evaluate_baseline(
    events: list[dict[str, Any]], truth: list[GroundTruthEvent]
) -> BaselineDiagnostics:
    """Compare exact SKU/date labels with the existing effective-price baseline."""
    if any(event.get("is_synthetic") is not True for event in events):
        raise ValueError("Synthetic diagnostics accept only explicitly synthetic events")
    if any(event.get("region") != "synthetic" for event in events):
        raise ValueError("Synthetic diagnostics require the synthetic region")
    if any(not label.is_synthetic or label.region != "synthetic" for label in truth):
        raise ValueError("Ground truth must be explicitly synthetic")
    sku_ids = {sku: i + 1 for i, sku in enumerate(sorted({e["external_sku"] for e in events}))}
    snapshots = []
    for index, event in enumerate(events):
        price = event["promo_price"] if event["promo_price"] is not None else event["shelf_price"]
        measurement = normalize(event["weight_raw"], price)
        if measurement.weight_normalized is None:
            continue
        snapshots.append(
            PriceSnapshot(
                snapshot_id=index,
                product_id=sku_ids[event["external_sku"]],
                name=event["name"],
                brand=event["brand"],
                category=event["category"],
                snapshot_date=datetime.fromisoformat(event["observed_at"]).date(),
                weight_normalized=measurement.weight_normalized,
                price=price,
                price_per_unit=price / measurement.weight_normalized,
            )
        )
    comparisons = detect_shrinkflation_pairs(snapshots)
    observed = {(pair.product_id, pair.snapshot_date): pair for pair in comparisons}
    predicted = {key for key, pair in observed.items() if pair.is_shrinkflation}
    expected = {
        (sku_ids[label.sku], label.date) for label in truth if label.kind == "shrinkflation"
    }
    reverse_ids = {value: key for key, value in sku_ids.items()}
    misses = []
    for product_id, when in sorted(expected - predicted):
        pair = observed.get((product_id, when))
        reason = "missing_comparison"
        if pair is not None:
            reason = (
                "price_fell_more_than_one_percent"
                if (
                    pair.price is not None
                    and pair.prev_price is not None
                    and pair.price < pair.prev_price * 0.99
                )
                else "size_drop_below_detector_threshold"
            )
        misses.append({"sku": reverse_ids[product_id], "date": when.isoformat(), "reason": reason})
    tp, fp, fn = len(predicted & expected), len(predicted - expected), len(expected - predicted)
    return BaselineDiagnostics(
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        precision=tp / (tp + fp) if tp + fp else None,
        recall=tp / (tp + fn) if tp + fn else None,
        parse_rate=len(snapshots) / len(events) if events else 0.0,
        misses=tuple(misses),
    )
