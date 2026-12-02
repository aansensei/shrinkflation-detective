"""Point-in-time macro data contract.

Every observation has two clocks:
- `observation_date`: reference period described by the economic index.
- `available_at`: UTC timestamp when that vintage first became public.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Protocol, runtime_checkable

SUPPORTED_SERIES: dict[str, str] = {
    "CPIAUCSL": "Consumer Price Index for All Urban Consumers: All Items",
    "CPILFESL": "Consumer Price Index for All Urban Consumers: All Items Less Food and Energy",
    "CUSR0000SAH1": "Consumer Price Index for All Urban Consumers: Shelter",
    "CUSR0000SAF11": "Consumer Price Index for All Urban Consumers: Food at Home",
    "PPIACO": "Producer Price Index by Commodity: All Commodities",
    "WPSFD49207": "Producer Price Index by Commodity: Final Demand: Finished Goods",
}


@dataclass(frozen=True)
class MacroObservation:
    """Single point-in-time vintage row for a FRED/ALFRED macro series."""

    series_id: str
    observation_date: date
    available_at: datetime
    value: float

    def __post_init__(self) -> None:
        if self.available_at.tzinfo is None:
            raise ValueError("available_at must be timezone-aware (UTC)")


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a timezone-aware datetime to UTC; reject naive datetimes."""
    if dt.tzinfo is None:
        raise ValueError("forecast_time must be timezone-aware (UTC)")
    return dt.astimezone(UTC)


def select_asof_vintages(
    rows: list[MacroObservation],
    series_id: str,
    forecast_time: datetime,
) -> list[MacroObservation]:
    """Return the latest known vintage per observation_date with available_at <= forecast_time."""
    cutoff = ensure_utc(forecast_time)
    latest_by_period: dict[date, MacroObservation] = {}

    for row in rows:
        if row.series_id != series_id:
            continue
        row_avail = ensure_utc(row.available_at)
        if row_avail > cutoff:
            continue
        current = latest_by_period.get(row.observation_date)
        if current is None or row_avail >= ensure_utc(current.available_at):
            latest_by_period[row.observation_date] = row

    return [latest_by_period[d] for d in sorted(latest_by_period)]


@runtime_checkable
class PointInTimeMacro(Protocol):
    """Interface for leak-free point-in-time macro feature retrieval."""

    def get_asof(self, series_id: str, forecast_time: datetime) -> list[MacroObservation]:
        """Return all observations of `series_id` publicly known at or before `forecast_time`."""
        ...
