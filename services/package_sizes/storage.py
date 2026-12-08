"""SQLite and dry-run PostgreSQL storage loaders for USDA FDC package size events."""

from __future__ import annotations

import argparse
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from services.package_sizes.events import FdcExtractionResult

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_POSTGRES_SCHEMA = PROJECT_ROOT / "db" / "postgres" / "004_fdc_package_size_events.sql"

SQLITE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS fdc_ingestion_runs (
    run_id TEXT PRIMARY KEY,
    zip_filename TEXT NOT NULL,
    zip_sha256 TEXT NOT NULL,
    release_date TEXT NOT NULL,
    us_rows INTEGER NOT NULL,
    unique_barcodes INTEGER NOT NULL,
    barcodes_with_2plus_readable INTEGER NOT NULL,
    updated_pairs_total INTEGER NOT NULL,
    primary_events_count INTEGER NOT NULL,
    reversions_removed INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fdc_package_size_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES fdc_ingestion_runs(run_id) ON DELETE CASCADE,
    event_id TEXT NOT NULL,
    gtin_normalized TEXT NOT NULL,
    brand_owner TEXT NOT NULL,
    brand_name TEXT NOT NULL,
    category TEXT NOT NULL,
    description_before TEXT NOT NULL,
    description_after TEXT NOT NULL,
    fdc_id_before INTEGER NOT NULL,
    fdc_id_after INTEGER NOT NULL,
    modified_date_before TEXT NOT NULL,
    modified_date_after TEXT NOT NULL,
    modified_year INTEGER,
    package_weight_before TEXT NOT NULL,
    package_weight_after TEXT NOT NULL,
    before_value REAL NOT NULL,
    after_value REAL NOT NULL,
    base_unit TEXT NOT NULL,
    pct_change REAL NOT NULL,
    abs_change_pct REAL NOT NULL,
    direction TEXT NOT NULL,
    data_source_before TEXT NOT NULL,
    data_source TEXT NOT NULL,
    zip_filename TEXT NOT NULL,
    zip_sha256 TEXT NOT NULL,
    release_date TEXT NOT NULL,
    UNIQUE (release_date, gtin_normalized, fdc_id_before, fdc_id_after)
);

CREATE INDEX IF NOT EXISTS idx_sqlite_fdc_events_year_dir
    ON fdc_package_size_events (modified_year, direction);

CREATE INDEX IF NOT EXISTS idx_sqlite_fdc_events_category
    ON fdc_package_size_events (category, direction);
"""

POSTGRES_UPSERT_RUN_SQL = """
INSERT INTO fdc_ingestion_runs (
    run_id, zip_filename, zip_sha256, release_date, us_rows,
    unique_barcodes, barcodes_with_2plus_readable, updated_pairs_total,
    primary_events_count, reversions_removed
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (run_id) DO NOTHING
""".strip()

POSTGRES_UPSERT_EVENT_SQL = """
INSERT INTO fdc_package_size_events (
    run_id, event_id, gtin_normalized, brand_owner, brand_name, category,
    description_before, description_after, fdc_id_before, fdc_id_after,
    modified_date_before, modified_date_after, modified_year,
    package_weight_before, package_weight_after, before_value, after_value,
    base_unit, pct_change, abs_change_pct, direction,
    data_source_before, data_source,
    zip_filename, zip_sha256, release_date
) VALUES (
    %s, %s,
    %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s,
    %s, %s, %s,
    %s, %s, %s, %s,
    %s, %s, %s, %s,
    %s, %s, %s
)
ON CONFLICT (release_date, gtin_normalized, fdc_id_before, fdc_id_after)
DO UPDATE SET
    run_id = EXCLUDED.run_id,
    pct_change = EXCLUDED.pct_change,
    abs_change_pct = EXCLUDED.abs_change_pct,
    direction = EXCLUDED.direction,
    zip_sha256 = EXCLUDED.zip_sha256
""".strip()


@dataclass(frozen=True)
class StorageLoadResult:
    """Summary of SQLite or PostgreSQL event load operation."""

    backend: str
    dry_run: bool
    executed: bool
    run_id: str
    events_written: int
    target: str
    schema_sql_path: str | None = None


def _build_run_id(result: FdcExtractionResult) -> str:
    cov = result.coverage
    seed_str = f"{cov.release_date}:{cov.zip_sha256}:{len(result.primary_events)}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, seed_str))


def save_events_to_sqlite(result: FdcExtractionResult, db_path: Path) -> StorageLoadResult:
    """Persist ingestion provenance and primary package size events to SQLite."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    cov = result.coverage
    run_id = _build_run_id(result)
    created_at = datetime.now(tz=UTC).isoformat()

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SQLITE_SCHEMA_SQL)
        conn.execute(
            "DELETE FROM fdc_package_size_events WHERE release_date = ?",
            (cov.release_date,),
        )
        conn.execute(
            "DELETE FROM fdc_ingestion_runs WHERE run_id = ?",
            (run_id,),
        )
        conn.execute(
            """
            INSERT INTO fdc_ingestion_runs (
                run_id, zip_filename, zip_sha256, release_date, us_rows,
                unique_barcodes, barcodes_with_2plus_readable, updated_pairs_total,
                primary_events_count, reversions_removed, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                cov.zip_filename,
                cov.zip_sha256,
                cov.release_date,
                cov.us_rows,
                cov.unique_barcodes,
                cov.barcodes_with_2plus_readable,
                cov.updated_pairs_total,
                len(result.primary_events),
                result.primary_reversions_removed,
                created_at,
            ),
        )

        rows = [
            (
                run_id,
                ev.event_id,
                ev.gtin_normalized,
                ev.brand_owner,
                ev.brand_name,
                ev.category,
                ev.description_before,
                ev.description_after,
                ev.fdc_id_before,
                ev.fdc_id_after,
                ev.modified_date_before,
                ev.modified_date_after,
                ev.modified_year,
                ev.package_weight_before,
                ev.package_weight_after,
                ev.before_value,
                ev.after_value,
                ev.base_unit,
                ev.pct_change,
                ev.abs_change_pct,
                ev.direction,
                ev.data_source_before,
                ev.data_source,
                cov.zip_filename,
                cov.zip_sha256,
                cov.release_date,
            )
            for ev in result.primary_events
        ]
        conn.executemany(
            """
            INSERT INTO fdc_package_size_events (
                run_id, event_id, gtin_normalized, brand_owner, brand_name, category,
                description_before, description_after, fdc_id_before, fdc_id_after,
                modified_date_before, modified_date_after, modified_year,
                package_weight_before, package_weight_after, before_value, after_value,
                base_unit, pct_change, abs_change_pct, direction,
                data_source_before, data_source,
                zip_filename, zip_sha256, release_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    finally:
        conn.close()

    return StorageLoadResult(
        backend="sqlite",
        dry_run=False,
        executed=True,
        run_id=run_id,
        events_written=len(result.primary_events),
        target=str(db_path),
    )


def load_events_to_postgres(
    result: FdcExtractionResult,
    *,
    dsn: str | None = None,
    dry_run: bool = True,
    schema_path: Path = DEFAULT_POSTGRES_SCHEMA,
    connection: Any | None = None,
) -> StorageLoadResult:
    """Prepare or execute PostgreSQL load; defaults strictly to `dry_run=True`."""
    if not schema_path.exists():
        raise FileNotFoundError(f"PostgreSQL schema not found: {schema_path}")

    cov = result.coverage
    run_id = _build_run_id(result)

    if dry_run:
        return StorageLoadResult(
            backend="postgres",
            dry_run=True,
            executed=False,
            run_id=run_id,
            events_written=len(result.primary_events),
            target="dry-run",
            schema_sql_path=str(schema_path),
        )

    if connection is None and not dsn:
        raise ValueError("A PostgreSQL connection or dsn is required when dry_run=False")

    schema_sql = schema_path.read_text(encoding="utf-8")
    run_params = (
        run_id,
        cov.zip_filename,
        cov.zip_sha256,
        cov.release_date,
        cov.us_rows,
        cov.unique_barcodes,
        cov.barcodes_with_2plus_readable,
        cov.updated_pairs_total,
        len(result.primary_events),
        result.primary_reversions_removed,
    )
    event_params = [
        (
            run_id,
            ev.event_id,
            ev.gtin_normalized,
            ev.brand_owner,
            ev.brand_name,
            ev.category,
            ev.description_before,
            ev.description_after,
            ev.fdc_id_before,
            ev.fdc_id_after,
            ev.modified_date_before,
            ev.modified_date_after,
            ev.modified_year,
            ev.package_weight_before,
            ev.package_weight_after,
            ev.before_value,
            ev.after_value,
            ev.base_unit,
            ev.pct_change,
            ev.abs_change_pct,
            ev.direction,
            ev.data_source_before,
            ev.data_source,
            cov.zip_filename,
            cov.zip_sha256,
            cov.release_date,
        )
        for ev in result.primary_events
    ]

    owns_conn = False
    conn: Any = connection
    if conn is None:
        if dsn is None:
            raise ValueError("A PostgreSQL connection or dsn is required when dry_run=False")
        import psycopg

        conn = psycopg.connect(dsn)
        owns_conn = True

    try:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
            cur.execute(POSTGRES_UPSERT_RUN_SQL, run_params)
            if event_params:
                cur.executemany(POSTGRES_UPSERT_EVENT_SQL, event_params)
        conn.commit()
    finally:
        if owns_conn:
            conn.close()

    return StorageLoadResult(
        backend="postgres",
        dry_run=False,
        executed=True,
        run_id=run_id,
        events_written=len(result.primary_events),
        target=dsn or "injected-connection",
        schema_sql_path=str(schema_path),
    )


def load_sqlite_to_postgres_cli(argv: list[str] | None = None) -> int:
    """CLI entrypoint that defaults strictly to `--dry-run` without touching Neon."""
    parser = argparse.ArgumentParser(description="Validate or load FDC events for PostgreSQL.")
    parser.add_argument("--sqlite", type=Path, required=True, help="Local FDC SQLite DB path")
    parser.add_argument(
        "--dry-run",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Validate schema and count rows without opening a Postgres connection.",
    )
    args = parser.parse_args(argv)

    if not args.dry_run:
        raise SystemExit("Live Postgres execution is disabled in this CLI; use dry_run=True.")

    conn = sqlite3.connect(f"file:{args.sqlite}?mode=ro", uri=True)
    try:
        run_row = conn.execute(
            "SELECT run_id, zip_filename, zip_sha256, release_date, primary_events_count "
            "FROM fdc_ingestion_runs ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        event_count = conn.execute("SELECT COUNT(*) FROM fdc_package_size_events").fetchone()[0]
    finally:
        conn.close()

    if not DEFAULT_POSTGRES_SCHEMA.exists():
        raise SystemExit(f"Missing schema: {DEFAULT_POSTGRES_SCHEMA}")

    print(
        f"dry-run OK: schema={DEFAULT_POSTGRES_SCHEMA.name} "
        f"run={run_row[0] if run_row else 'none'} events={event_count}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(load_sqlite_to_postgres_cli())
