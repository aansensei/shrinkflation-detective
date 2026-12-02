"""Adapters implementing PointInTimeMacro: FixtureMacro, LocalParquetMacro, AlfredMacro."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx

from services.ml.macro_bridge.interface import (
    MacroObservation,
    ensure_utc,
    select_asof_vintages,
)

FRED_OBSERVATIONS_URL = "https://api.stlouisfed.org/fred/series/observations"
ALFRED_REALTIME_START = "1776-07-04"
ALFRED_REALTIME_END = "9999-12-31"


def _default_fixture_observations() -> list[MacroObservation]:
    """Deterministic multi-vintage macro fixtures for tests and sample API mode."""
    return [
        # CPIAUCSL (Headline CPI) with an initial release and a later revision
        MacroObservation(
            series_id="CPIAUCSL",
            observation_date=date(2026, 6, 1),
            available_at=datetime(2026, 7, 14, 12, 30, tzinfo=UTC),
            value=314.2,
        ),
        MacroObservation(
            series_id="CPIAUCSL",
            observation_date=date(2026, 7, 1),
            available_at=datetime(2026, 8, 12, 12, 30, tzinfo=UTC),
            value=315.1,
        ),
        MacroObservation(
            series_id="CPIAUCSL",
            observation_date=date(2026, 7, 1),
            available_at=datetime(2026, 9, 15, 12, 30, tzinfo=UTC),
            value=315.4,
        ),
        MacroObservation(
            series_id="CPIAUCSL",
            observation_date=date(2026, 8, 1),
            available_at=datetime(2026, 9, 15, 12, 30, tzinfo=UTC),
            value=316.0,
        ),
        MacroObservation(
            series_id="CPIAUCSL",
            observation_date=date(2026, 9, 1),
            available_at=datetime(2026, 10, 14, 12, 30, tzinfo=UTC),
            value=316.8,
        ),
        MacroObservation(
            series_id="CPIAUCSL",
            observation_date=date(2026, 10, 1),
            available_at=datetime(2026, 11, 13, 13, 30, tzinfo=UTC),
            value=317.5,
        ),
        # CUSR0000SAF11 (Food at Home CPI)
        MacroObservation(
            series_id="CUSR0000SAF11",
            observation_date=date(2026, 8, 1),
            available_at=datetime(2026, 9, 15, 12, 30, tzinfo=UTC),
            value=308.4,
        ),
        MacroObservation(
            series_id="CUSR0000SAF11",
            observation_date=date(2026, 9, 1),
            available_at=datetime(2026, 10, 14, 12, 30, tzinfo=UTC),
            value=309.7,
        ),
        MacroObservation(
            series_id="CUSR0000SAF11",
            observation_date=date(2026, 10, 1),
            available_at=datetime(2026, 11, 13, 13, 30, tzinfo=UTC),
            value=311.2,
        ),
        # PPIACO (All Commodities PPI)
        MacroObservation(
            series_id="PPIACO",
            observation_date=date(2026, 8, 1),
            available_at=datetime(2026, 9, 16, 12, 30, tzinfo=UTC),
            value=287.522,
        ),
        MacroObservation(
            series_id="PPIACO",
            observation_date=date(2026, 9, 1),
            available_at=datetime(2026, 10, 16, 12, 30, tzinfo=UTC),
            value=294.473,
        ),
        MacroObservation(
            series_id="PPIACO",
            observation_date=date(2026, 10, 1),
            available_at=datetime(2026, 11, 13, 13, 30, tzinfo=UTC),
            value=293.921,
        ),
        # WPSFD49207 (Final Demand Finished Goods PPI)
        MacroObservation(
            series_id="WPSFD49207",
            observation_date=date(2026, 9, 1),
            available_at=datetime(2026, 10, 16, 12, 30, tzinfo=UTC),
            value=254.1,
        ),
        MacroObservation(
            series_id="WPSFD49207",
            observation_date=date(2026, 10, 1),
            available_at=datetime(2026, 11, 13, 13, 30, tzinfo=UTC),
            value=255.8,
        ),
    ]


class FixtureMacro:
    """In-memory deterministic PointInTimeMacro adapter for tests and UI sample data."""

    def __init__(self, observations: list[MacroObservation] | None = None) -> None:
        self._observations = (
            list(observations) if observations is not None else _default_fixture_observations()
        )

    def get_asof(self, series_id: str, forecast_time: datetime) -> list[MacroObservation]:
        return select_asof_vintages(self._observations, series_id, forecast_time)


class LocalParquetMacro:
    """Reads Macro Event Lab silver/gold parquet exports from `MACRO_EVENT_LAB_DATA_DIR`."""

    def __init__(self, data_dir: Path | None = None) -> None:
        raw_dir = data_dir or Path(os.getenv("MACRO_EVENT_LAB_DATA_DIR", ""))
        if not str(raw_dir).strip():
            raise RuntimeError("MACRO_EVENT_LAB_DATA_DIR must be set for LocalParquetMacro")
        self._data_dir = Path(raw_dir)

    def get_asof(self, series_id: str, forecast_time: datetime) -> list[MacroObservation]:
        import pyarrow.parquet as pq

        cutoff = ensure_utc(forecast_time)
        silver_file = self._data_dir / "silver" / "alfred_observations.parquet"
        if not silver_file.exists():
            raise FileNotFoundError(f"Expected Macro Event Lab parquet at {silver_file}")

        table = pq.read_table(silver_file)
        rows: list[MacroObservation] = []
        for item in table.to_pylist():
            if item.get("series_id") != series_id or item.get("value") is None:
                continue
            known = item.get("known_from") or item.get("available_at")
            if isinstance(known, str):
                known = datetime.fromisoformat(known)
            if isinstance(known, datetime) and known.tzinfo is None:
                known = known.replace(tzinfo=UTC)
            obs_date = item["observation_date"]
            if isinstance(obs_date, str):
                obs_date = date.fromisoformat(obs_date)
            rows.append(
                MacroObservation(
                    series_id=series_id,
                    observation_date=obs_date,
                    available_at=known,
                    value=float(item["value"]),
                )
            )
        return select_asof_vintages(rows, series_id, cutoff)


class AlfredMacro:
    """Fetches archival vintage observations from FRED/ALFRED using `FRED_API_KEY`."""

    def __init__(
        self,
        api_key: str | None = None,
        http_client: httpx.Client | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        key = (api_key if api_key is not None else os.getenv("FRED_API_KEY", "")).strip()
        if not key:
            raise RuntimeError("FRED_API_KEY must be set for AlfredMacro")
        self._api_key = key
        self._client = http_client or httpx.Client(timeout=timeout_seconds)

    def get_asof(self, series_id: str, forecast_time: datetime) -> list[MacroObservation]:
        cutoff = ensure_utc(forecast_time)
        params: dict[str, Any] = {
            "series_id": series_id,
            "api_key": self._api_key,
            "file_type": "json",
            "realtime_start": ALFRED_REALTIME_START,
            "realtime_end": cutoff.date().isoformat(),
        }
        response = self._client.get(FRED_OBSERVATIONS_URL, params=params)
        response.raise_for_status()
        payload = response.json()

        rows: list[MacroObservation] = []
        for obs in payload.get("observations", []):
            raw_val = obs.get("value")
            if raw_val in (None, "", "."):
                continue
            obs_date = date.fromisoformat(obs["date"])
            rt_start = date.fromisoformat(obs["realtime_start"])
            # Conservative end-of-day UTC availability when exact release clock is absent.
            avail = datetime(rt_start.year, rt_start.month, rt_start.day, 23, 59, 59, tzinfo=UTC)
            rows.append(
                MacroObservation(
                    series_id=series_id,
                    observation_date=obs_date,
                    available_at=avail,
                    value=float(raw_val),
                )
            )
        return select_asof_vintages(rows, series_id, cutoff)
