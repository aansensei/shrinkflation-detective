"""Read existing price-history counts without changing the legacy database schema."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from services.database import application_database_url


class PriceHistoryStatus(BaseModel):
    status: Literal["connected", "unavailable", "not_configured"]
    catalog_products: int | None = Field(default=None, ge=0)
    saved_observations: int | None = Field(default=None, ge=0)
    scrape_days: int | None = Field(default=None, ge=0)
    latest_scrape_date: date | None = None
    bronze_payloads: int | None = Field(default=None, ge=0)
    message: str


class PostgresHistoryReader:
    def __init__(self, url: str | None = None) -> None:
        self._url = url

    def read_status(self) -> PriceHistoryStatus:
        url = self._url or application_database_url()
        if not url:
            return PriceHistoryStatus(
                status="not_configured", message="The price-history database is not configured."
            )
        try:
            import psycopg

            with psycopg.connect(url, connect_timeout=5) as connection:
                connection.execute("SET TRANSACTION READ ONLY")
                connection.execute("SET LOCAL statement_timeout = '5s'")
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' "
                        "AND table_name IN ('products', 'snapshots', 'bronze_raw_payloads')"
                    ).fetchall()
                }
                products = None
                observations = None
                days = None
                latest = None
                bronze = None
                if "products" in tables:
                    row = connection.execute("SELECT count(*) FROM public.products").fetchone()
                    assert row is not None
                    products = int(row[0])
                if "snapshots" in tables:
                    row = connection.execute(
                        "SELECT count(*), count(DISTINCT snapshot_date), max(snapshot_date) "
                        "FROM public.snapshots"
                    ).fetchone()
                    assert row is not None
                    observations, days, latest = int(row[0]), int(row[1]), row[2]
                if "bronze_raw_payloads" in tables:
                    row = connection.execute(
                        "SELECT count(*) FROM public.bronze_raw_payloads"
                    ).fetchone()
                    assert row is not None
                    bronze = int(row[0])
            return PriceHistoryStatus(
                status="connected",
                catalog_products=products,
                saved_observations=observations,
                scrape_days=days,
                latest_scrape_date=latest,
                bronze_payloads=bronze,
                message="Counts are read from saved observations in the connected database.",
            )
        except Exception:
            # Driver exceptions can include connection details. The public API exposes no raw error.
            return PriceHistoryStatus(
                status="unavailable", message="The saved price history could not be reached."
            )
