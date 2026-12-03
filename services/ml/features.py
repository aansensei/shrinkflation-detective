"""Point-in-time retail features assembled from explicitly injected stores.

Implementation references:
- aansensei/macro-event-lab: pipeline/src/macro_event_lab/pit.py
- microsoft/LightGBM: python-package/lightgbm/sklearn.py
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import isfinite
from statistics import pstdev
from typing import Protocol

from services.ml.macro_bridge.interface import PointInTimeMacro, ensure_utc, select_asof_vintages


@dataclass(frozen=True)
class ProductFeatureVector:
    """Leak-free feature row for one SKU at `as_of_utc`."""

    product_id: str
    as_of_utc: datetime
    lag_7d: float
    lag_14d: float
    lag_30d: float
    rolling_vol_30d: float
    weight_delta_pct: float | None
    cms_reprice_30d: int | None
    cpi_food_yoy: float | None
    ppi_finished_yoy: float | None
    days_to_major_holiday: int | None


@dataclass(frozen=True)
class RetailFeatureObservation:
    """A store/currency/basis-specific price vintage with optional measured quantity.

    Quantity must be independently evidenced for this observation, never borrowed
    from a current product catalog. Product identity includes store, currency and basis.
    """

    product_id: str
    observed_at: datetime
    available_at: datetime
    unit_price: float
    quantity: float | None = None
    quantity_unit: str | None = None


@dataclass(frozen=True)
class PointInTimeCount:
    """A historical sketch estimate whose complete window and availability are known."""

    value: int
    window_start: datetime
    window_end: datetime
    available_at: datetime


class RetailFeatureStore(Protocol):
    """Adapters must supply vintage history, never an unversioned current cache."""

    def price_history(
        self, product_id: str, forecast_time: datetime
    ) -> list[RetailFeatureObservation]: ...

    def reprice_count(
        self, product_id: str, forecast_time: datetime
    ) -> PointInTimeCount | None: ...


def _macro_yoy(source: PointInTimeMacro, series: str, cutoff: datetime) -> float | None:
    vintages = select_asof_vintages(source.get_asof(series, cutoff), series, cutoff)
    rows = [row for row in vintages if row.observation_date <= cutoff.date()]
    if not rows:
        return None
    latest = rows[-1]
    previous = [row for row in rows
                if row.observation_date.year == latest.observation_date.year - 1
                and row.observation_date.month == latest.observation_date.month]
    if not previous or any(not isfinite(row.value) or row.value <= 0
                           for row in (latest, previous[-1])):
        return None
    return (latest.value / previous[-1].value - 1) * 100


def build_feature_frame(
    product_ids: list[str],
    forecast_time: datetime,
    macro_source: PointInTimeMacro,
    *,
    store: RetailFeatureStore,
    holiday_dates: tuple[date, ...] = (),
) -> list[ProductFeatureVector]:
    """Assemble online and offline training features strictly respecting `forecast_time`.

    Both observed_at and available_at must precede the forecast. Daily prices use
    the latest known observation and vintage on each UTC date. Incomplete 30-day
    histories produce no feature row. Optional evidence stays None. Live Cassandra,
    PostgreSQL and Redis adapters are not implicitly configured by this function.
    """
    cutoff = ensure_utc(forecast_time)
    cpi = _macro_yoy(macro_source, "CUSR0000SAF11", cutoff)
    ppi = _macro_yoy(macro_source, "WPSFD49207", cutoff)
    future_holidays = [day for day in holiday_dates if day >= cutoff.date()]
    holiday = (min(future_holidays) - cutoff.date()).days if future_holidays else None
    result = []
    for product_id in product_ids:
        daily: dict[date, RetailFeatureObservation] = {}
        for row in store.price_history(product_id, cutoff):
            observed, available = ensure_utc(row.observed_at), ensure_utc(row.available_at)
            if row.product_id != product_id or observed > cutoff or available > cutoff:
                continue
            if not isfinite(row.unit_price) or row.unit_price <= 0:
                raise ValueError("Known unit prices must be finite and positive")
            day = observed.date()
            previous = daily.get(day)
            clocks = (observed, available)
            if previous is not None:
                previous_clocks = (
                    ensure_utc(previous.observed_at), ensure_utc(previous.available_at)
                )
                if clocks == previous_clocks and row != previous:
                    raise ValueError("Conflicting retail vintages have identical clocks")
                if clocks < previous_clocks:
                    continue
            daily[day] = row
        dates = [cutoff.date() - timedelta(days=day) for day in range(1, 31)]
        if any(day not in daily for day in dates):
            continue
        prices = [daily[day].unit_price for day in dates]
        quantities = [daily[day] for day in reversed(dates) if daily[day].quantity is not None]
        weight_delta = None
        if len(quantities) >= 2:
            first, last = quantities[0], quantities[-1]
            if (first.quantity is not None and last.quantity is not None
                    and first.quantity_unit is not None
                    and first.quantity_unit == last.quantity_unit
                    and isfinite(first.quantity) and isfinite(last.quantity)
                    and first.quantity > 0 and last.quantity > 0):
                weight_delta = (last.quantity / first.quantity - 1) * 100
        count = store.reprice_count(product_id, cutoff)
        estimate = None
        if (count is not None and ensure_utc(count.available_at) <= cutoff
                and ensure_utc(count.window_start) == cutoff - timedelta(days=30)
                and ensure_utc(count.window_end) == cutoff):
            if type(count.value) is not int or count.value < 0:
                raise ValueError("Reprice counts must be nonnegative integers")
            estimate = count.value
        result.append(ProductFeatureVector(
            product_id=product_id, as_of_utc=cutoff, lag_7d=prices[6], lag_14d=prices[13],
            lag_30d=prices[29], rolling_vol_30d=pstdev(prices), weight_delta_pct=weight_delta,
            cms_reprice_30d=estimate, cpi_food_yoy=cpi, ppi_finished_yoy=ppi,
            days_to_major_holiday=holiday,
        ))
    return result
