"""Optional live transaction test in a rolled-back private PostgreSQL schema."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from services.streaming.events import prepare_event
from services.streaming.scd2 import Scd2Writer
from tests.test_streaming_pipeline import NOW, raw_event


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL is not set")
def test_live_scd2_transaction_replay_and_unique_current_version() -> None:
    import psycopg
    from psycopg import sql

    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db, db.transaction():
        schema = f"phase2_test_{uuid4().hex}"
        db.execute(sql.SQL("CREATE SCHEMA {} ").format(sql.Identifier(schema)))
        db.execute(sql.SQL("SET LOCAL search_path TO {} ").format(sql.Identifier(schema)))
        db.execute(
            (Path(__file__).resolve().parents[1] / "db/postgres/001_scd2_schema.sql").read_text()
        )
        first, _ = prepare_event(raw_event())
        second, _ = prepare_event(
            raw_event(
                weight_raw="13 oz",
                source_sha256="b" * 64,
                observed_at=(NOW + timedelta(days=1)).isoformat(),
            )
        )
        assert first is not None and second is not None
        writer = Scd2Writer(db)
        product_id = writer.write(first).product_id
        writer.write(second)
        writer.write(first)
        rows = db.execute(
            "SELECT count(*), count(*) FILTER (WHERE is_current) "
            "FROM product_package_scd2 WHERE product_id = %s",
            (product_id,),
        ).fetchone()
        assert rows == (2, 1)
        raise psycopg.Rollback()
