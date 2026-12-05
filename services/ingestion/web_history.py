"""Comparable observed histories for the public website, without inferred quantities."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from services.ingestion.web_catalog import PublicPrice


class HistoryPoint(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    observed_at: date
    available_at: datetime
    price: Decimal
    unit_price: Decimal | None
    discounted: bool | None
    snapshot_sha256: str


class PublicPriceSeries(BaseModel):
    id: str
    barcode: str
    name: str
    image_url: str | None = None
    catalog_quantity: str | None = None
    brand: str | None
    location_id: int
    store: str | None
    city: str | None
    country: str
    currency: str
    price_basis: Literal["package", "kg", "l", "unit", "unknown"]
    base_unit: Literal["g", "ml", "ct"] | None
    observed_days: int
    conflicting_days: int
    previous_price: Decimal
    latest_price: Decimal
    price_change_pct: Decimal
    unit_price_change_pct: Decimal | None
    gap_days: int
    shrinkflation_status: Literal["not_ready"] = "not_ready"
    forecast_status: Literal["not_ready"] = "not_ready"
    points: list[HistoryPoint]


class PublicHistory(BaseModel):
    schema_version: Literal[1] = 1
    eligible_series: int
    conflicting_days: int
    total_limit: int
    per_country_limit: int
    per_series_limit: int
    selection: str = (
        "Country-balanced recent comparable series with first and newest observed dates"
    )
    series: list[PublicPriceSeries]


class PublicReadiness(BaseModel):
    status: Literal["not_ready"] = "not_ready"
    decision: Literal["NO GO"]
    reasons: list[str]
    series: int
    unambiguous_series_dates: int
    conflicting_series_dates: int
    complete_normalized_windows: int
    series_with_130_day_run: int
    snapshot_availability_days: int


def build_histories(
    prices: Iterable[PublicPrice],
    *,
    limit: int = 200,
    per_country: int = 20,
    per_series: int = 60,
) -> PublicHistory:
    """Keep barcode/store/currency/basis fixed and exclude conflicting same-day prices.

    Equal reports on a day use the smallest provider ID as a deterministic evidence
    reference. A bounded timeline retains its first and newest observations. Price
    gaps, package quantities, shrinkage flags and forecasts are never invented.
    """
    if limit < 1 or per_country < 1 or per_series < 3:
        raise ValueError("History limits must be positive and retain at least three dates")
    groups: dict[tuple[str, int, str, str], dict[date, dict[Decimal, PublicPrice]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    for row in prices:
        day = groups[(row.barcode, row.location_id, row.currency, row.price_basis)][row.observed_at]
        saved = day.get(row.price)
        if saved is None or row.id < saved.id:
            day[row.price] = row
    pools: dict[str, list[PublicPriceSeries]] = defaultdict(list)
    eligible = conflicts = 0
    for key, days in groups.items():
        ambiguous = sum(len(values) > 1 for values in days.values())
        conflicts += ambiguous
        ordered = [
            next(iter(values.values())) for _, values in sorted(days.items()) if len(values) == 1
        ]
        if len(ordered) < 2:
            continue
        eligible += 1
        previous, latest = ordered[-2:]
        selected = (
            ordered if len(ordered) <= per_series else [ordered[0], *ordered[-(per_series - 1) :]]
        )
        points = [HistoryPoint(**row.model_dump()) for row in selected]
        unit_change = None
        if previous.unit_price is not None and latest.unit_price is not None:
            unit_change = (latest.unit_price / previous.unit_price - 1) * 100
        identifier = hashlib.sha256(json.dumps(key, separators=(",", ":")).encode()).hexdigest()[
            :24
        ]
        pools[latest.country].append(
            PublicPriceSeries(
                id=f"history-{identifier}",
                barcode=latest.barcode,
                name=latest.name,
                image_url=latest.image_url,
                catalog_quantity=latest.catalog_quantity,
                brand=latest.brand,
                location_id=latest.location_id,
                store=latest.store,
                city=latest.city,
                country=latest.country,
                currency=latest.currency,
                price_basis=latest.price_basis,
                base_unit=latest.base_unit,
                observed_days=len(ordered),
                conflicting_days=ambiguous,
                previous_price=previous.price,
                latest_price=latest.price,
                price_change_pct=(latest.price / previous.price - 1) * 100,
                unit_price_change_pct=unit_change,
                gap_days=(latest.observed_at - previous.observed_at).days,
                points=points,
            )
        )
    for rows in pools.values():
        rows.sort(
            key=lambda row: (row.points[-1].observed_at, row.observed_days, row.id), reverse=True
        )
    selected_series: list[PublicPriceSeries] = []
    for rank in range(per_country):
        for country in sorted(pools):
            if rank < len(pools[country]) and len(selected_series) < limit:
                selected_series.append(pools[country][rank])
        if len(selected_series) >= limit:
            break
    selected_series.sort(key=lambda row: (row.points[-1].observed_at, row.id), reverse=True)
    return PublicHistory(
        eligible_series=eligible,
        conflicting_days=conflicts,
        total_limit=limit,
        per_country_limit=per_country,
        per_series_limit=per_series,
        series=selected_series,
    )
