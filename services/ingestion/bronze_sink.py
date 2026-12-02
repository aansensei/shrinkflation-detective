"""Transactional bronze writes with a small testable database interface."""

from __future__ import annotations

import gzip
import hashlib
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, cast
from uuid import UUID, uuid4

from services.database import database_url
from services.ingestion.raw_landing import RawLandingRecord


class Cursor(Protocol):
    @property
    def rowcount(self) -> int: ...
    def fetchall(self) -> list[tuple[Any, ...]]: ...


class Connection(Protocol):
    def transaction(self) -> AbstractContextManager[Any]: ...
    def execute(self, query: str, params: tuple[Any, ...] = ()) -> Cursor: ...
    def close(self) -> None: ...


def connect_database() -> Connection:
    """Use explicit transactions so successful categories are durable immediately."""
    import psycopg

    url = database_url()
    if not url:
        raise RuntimeError("DATABASE_URL must be set")
    return cast(Connection, psycopg.connect(url, autocommit=True, connect_timeout=20))


@dataclass(frozen=True)
class InsertCounts:
    inserted: int
    skipped: int


class BronzeSink:
    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def start_run(self, now: datetime | None = None) -> UUID:
        run_id = uuid4()
        with self.connection.transaction():
            self.connection.execute(
                "INSERT INTO bronze_crawl_runs (run_id, started_at, status) "
                "VALUES (%s, %s, 'running')",
                (run_id, now or datetime.now(UTC)),
            )
        return run_id

    def write_batch(
        self, run_id: UUID, landing: RawLandingRecord, raw_dir: Path, product_count: int
    ) -> InsertCounts:
        """Verify landed bytes, then insert and account for one category atomically."""
        body_gz = (raw_dir / landing.relative_path).read_bytes()
        body = gzip.decompress(body_gz)
        if hashlib.sha256(body).hexdigest() != landing.sha256:
            raise ValueError("Landed payload digest mismatch")
        with self.connection.transaction():
            cursor = self.connection.execute(
                "INSERT INTO bronze_raw_payloads "
                "(sha256, source, region, category, fetched_at, body_gz, byte_size) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (sha256) DO NOTHING",
                (
                    landing.sha256,
                    landing.source,
                    landing.meta.get("region", "unknown"),
                    landing.meta["category"],
                    datetime.fromisoformat(landing.fetched_at_utc),
                    body_gz,
                    len(body),
                ),
            )
            counts = InsertCounts(inserted=cursor.rowcount, skipped=1 - cursor.rowcount)
            self.connection.execute(
                "UPDATE bronze_crawl_runs SET products_fetched = products_fetched + %s, "
                "batches_succeeded = batches_succeeded + 1, "
                "payloads_inserted = payloads_inserted + %s, "
                "payloads_skipped = payloads_skipped + %s WHERE run_id = %s",
                (product_count, counts.inserted, counts.skipped, run_id),
            )
        return counts

    def finish_run(
        self,
        run_id: UUID,
        status: str,
        failed: int,
        published: int,
        now: datetime | None = None,
    ) -> None:
        with self.connection.transaction():
            self.connection.execute(
                "UPDATE bronze_crawl_runs SET finished_at = %s, status = %s, "
                "batches_failed = %s, events_published = %s WHERE run_id = %s",
                (now or datetime.now(UTC), status, failed, published, run_id),
            )
