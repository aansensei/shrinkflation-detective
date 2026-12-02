"""Seeded, fictional retail observations with measurable injected events."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, Decimal
from random import Random
from typing import Any

from services.ml.synthetic.config import SyntheticConfig
from services.ml.synthetic.emit import canonical_json
from services.ml.synthetic.truth import GroundTruthEvent
from services.streaming.unit_normalizer import normalize

PACKAGE_TEMPLATES = (
    ("16", "oz", 1, "single"),
    ("13.5", "Fl Oz", 2, "suffix"),
    ("12", "ct", 1, "single"),
    ("2", "lb", 1, "single"),
    ("1.5", "oz", 6, "multipack"),
)


@dataclass(frozen=True)
class SkuProfile:
    sku: str
    name: str
    brand: str
    category: str
    base_size: str
    base_price: float
    macro_coefficient: float
    holiday_sensitivity: float
    is_synthetic: bool = True


@dataclass(frozen=True)
class SyntheticDataset:
    config: SyntheticConfig
    profiles: list[SkuProfile]
    events: list[dict[str, Any]]
    truth: list[GroundTruthEvent]


def _size(amount: Decimal, unit: str, pack: int, style: str) -> str:
    value = format(amount, "f").rstrip("0").rstrip(".") if "." in str(amount) else str(amount)
    if style == "suffix":
        return f"{value} {unit} (Pack of {pack})"
    if style == "multipack":
        return f"{pack} x {value} {unit}"
    return f"{value} {unit}"


def _choose_day(rng: Random, rate: float, minimum: int, days: int) -> int | None:
    selected = rng.random() < rate
    return rng.randrange(minimum, days) if selected and days > minimum else None


def generate(config: SyntheticConfig) -> SyntheticDataset:
    """Generate SKU/day rows and event evidence with no external data or services."""
    profiles = []
    events: list[dict[str, Any]] = []
    truth = []
    for sku_index in range(config.num_skus):
        rng = Random(config.seed * 1_000_003 + sku_index)
        amount_text, unit, pack, style = PACKAGE_TEMPLATES[sku_index % len(PACKAGE_TEMPLATES)]
        amount = Decimal(amount_text)
        profile = SkuProfile(
            sku=f"syn-{sku_index + 1:06}",
            name=f"Fictional Item {sku_index + 1:06}",
            brand=f"Fictional Pantry {sku_index % 7 + 1:02}",
            category=config.categories[sku_index % len(config.categories)],
            base_size=_size(amount, unit, pack, style),
            base_price=round(rng.uniform(3, 15), 2),
            macro_coefficient=round(rng.uniform(0.25, 0.8), 6),
            holiday_sensitivity=round(rng.uniform(0.8, 1.2), 6),
        )
        profiles.append(profile)
        shrink_day = _choose_day(rng, config.shrinkflation_rate, 1, config.days)
        macro_day = _choose_day(rng, config.macro_shift_rate, 1, config.days)
        fake_day = _choose_day(rng, config.fake_sale_rate, 4, config.days)
        wants_promo = rng.random() < config.promo_rate
        fake_window = (
            set(range(fake_day - 3, min(fake_day + 3, config.days)))
            if (fake_day is not None)
            else set()
        )
        candidates = [
            day
            for day in range(1, config.days)
            if not set(range(day, min(day + 3, config.days))) & fake_window
        ]
        promo_day = rng.choice(candidates) if wants_promo and candidates else None
        promo_discount = rng.uniform(0.1, 0.3)
        fake_markup = rng.uniform(0.2, 0.3)
        shrink_factor = Decimal(str(1 - rng.uniform(0.05, 0.15)))
        sku_events: list[dict[str, Any]] = []
        anchor_price = 0.0
        macro_truth_written = False
        for day in range(config.days):
            when = config.start_date + timedelta(days=day)
            noise = rng.uniform(-config.repricing_noise, config.repricing_noise)
            holiday = (when.month, when.day) in {(1, 1), (7, 4), (12, 25)}
            holiday_factor = (
                1 - config.holiday_discount * profile.holiday_sensitivity if holiday else 1
            )
            counterfactual = round(profile.base_price * (1 + noise) * holiday_factor, 2)
            macro_factor = (
                1 + profile.macro_coefficient * config.macro_series[day]
                if (macro_day is not None and day >= macro_day)
                else 1
            )
            regular = round(profile.base_price * (1 + noise) * holiday_factor * macro_factor, 2)
            shelf = regular
            promo: float | None = None
            if fake_day is not None and day == fake_day - 3:
                anchor_price = sku_events[-1]["shelf_price"]
            if day in fake_window:
                shelf = round(max(regular, anchor_price) * (1 + fake_markup), 2)
                counterfactual = round(max(counterfactual, anchor_price) * (1 + fake_markup), 2)
                if fake_day is not None and day >= fake_day:
                    promo = max(regular, anchor_price)
            if promo_day is not None and promo_day <= day < promo_day + 3:
                promo = round(shelf * (1 - promo_discount), 2)
            previous_weight: float | None = None
            if day == shrink_day:
                previous_weight = normalize(
                    _size(amount, unit, pack, style), None
                ).weight_normalized
                quantum = Decimal("1") if unit == "ct" else Decimal("0.01")
                amount = (amount * shrink_factor).quantize(quantum, rounding=ROUND_DOWN)
            size = _size(amount, unit, pack, style)
            payload: dict[str, Any] = {
                "retailer": "synthetic",
                "external_sku": profile.sku,
                "name": profile.name,
                "brand": profile.brand,
                "category": profile.category,
                "shelf_price": shelf,
                "promo_price": promo,
                "weight_raw": size,
                "observed_at": datetime.combine(when, datetime.min.time(), UTC).isoformat(),
                "region": "synthetic",
                "is_synthetic": True,
            }
            event = {
                **payload,
                "source_sha256": hashlib.sha256(
                    canonical_json(payload).encode("utf-8")
                ).hexdigest(),
            }
            sku_events.append(event)
            if previous_weight is not None:
                current_weight = normalize(size, None).weight_normalized
                assert current_weight is not None
                truth.append(
                    GroundTruthEvent(
                        profile.sku,
                        when,
                        "shrinkflation",
                        1 - current_weight / previous_weight,
                        previous_weight,
                        current_weight,
                        when - timedelta(days=1),
                    )
                )
            if (
                macro_day is not None
                and day >= macro_day
                and not macro_truth_written
                and shelf != counterfactual
            ):
                truth.append(
                    GroundTruthEvent(
                        profile.sku,
                        when,
                        "macro_shift",
                        shelf / counterfactual - 1,
                        counterfactual,
                        shelf,
                        when,
                    )
                )
                macro_truth_written = True
            if day == promo_day:
                assert promo is not None
                truth.append(
                    GroundTruthEvent(
                        profile.sku,
                        when,
                        "promo",
                        1 - promo / shelf,
                        shelf,
                        promo,
                        when,
                    )
                )
            if day == fake_day:
                assert promo is not None
                truth.append(
                    GroundTruthEvent(
                        profile.sku,
                        when,
                        "fake_sale",
                        1 - promo / shelf,
                        shelf,
                        promo,
                        when - timedelta(days=4),
                        setup_date=when - timedelta(days=3),
                        reference_price=anchor_price,
                    )
                )
        events.extend(sku_events)
    events.sort(key=lambda event: (event["observed_at"], event["external_sku"]))
    truth.sort(key=lambda event: (event.date, event.sku, event.kind))
    return SyntheticDataset(config, profiles, events, truth)
