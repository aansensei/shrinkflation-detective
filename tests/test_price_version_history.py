"""Point-in-time price version history, corrections, retirements, and read-only checks."""

from __future__ import annotations

import gzip
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest

from services.ingestion.open_prices import BASE_URL, OpenPricesLedger
from services.ingestion.price_version_history import (
    PriceHistoryConsistencyError,
    capture_price_version_history,
    query_price_versions_as_of,
)
from services.ml.readiness import assess_readiness

T1 = datetime(2026, 12, 2, 12, 17, tzinfo=UTC)
T2 = datetime(2026, 12, 5, 12, 17, tzinfo=UTC)
T3 = datetime(2026, 12, 8, 12, 17, tzinfo=UTC)
T4 = datetime(2026, 12, 10, 12, 17, tzinfo=UTC)


def _export(
    tmp_path: Path,
    kind: str,
    rows: list[dict],
    *,
    tag: str,
    downloaded_at: datetime,
) -> dict:
    path = tmp_path / f"{kind}-{tag}.jsonl.gz"
    path.write_bytes(gzip.compress(b"\n".join(json.dumps(r).encode() for r in rows)))
    return {
        "kind": kind,
        "path": str(path),
        "url": f"{BASE_URL}/{kind}.jsonl.gz",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "downloaded_at": downloaded_at.isoformat(),
        "license": "ODbL-1.0",
    }


def _price_row(
    identity: int,
    *,
    price: str = "2.50",
    obs_date: str = "2024-01-09",
    updated: str | None = None,
) -> dict:
    row = {
        "id": identity,
        "type": "PRODUCT",
        "product_id": 10,
        "product_code": "0123456789012",
        "price": price,
        "currency": "USD",
        "location_id": 20,
        "date": obs_date,
        "proof_id": 999,
        "owner_comment": "Private contributor note",
    }
    if updated is not None:
        row["updated"] = updated
    return row


def test_bitemporal_clocks_late_correction_retirement_and_future_guard(tmp_path: Path) -> None:
    state = tmp_path / "state.sqlite3"
    ledger = OpenPricesLedger(state)
    try:
        # T1: initial price for observed_date 2024-01-09 (never copied into available_at).
        snap1 = _export(
            tmp_path,
            "prices",
            [_price_row(1, price="2.50"), _price_row(2, price="4.00")],
            tag="s1",
            downloaded_at=T1,
        )
        ledger.import_export(snap1)

        # Unchanged refresh at T2 updates current_records.snapshot for retirement detection
        # without adding a duplicate price_record_versions row.
        snap2 = _export(
            tmp_path,
            "prices",
            [
                _price_row(1, price="2.50", updated="2026-12-05T00:00:00Z"),
                _price_row(2, price="4.00", updated="2026-12-05T00:00:00Z"),
            ],
            tag="s2",
            downloaded_at=T2,
        )
        assert ledger.import_export(snap2)["changed"] == 0

        # T3: late correction to id=1 (same observed_date 2024-01-09) and retirement of id=2.
        snap3 = _export(
            tmp_path,
            "prices",
            [_price_row(1, price="2.95", obs_date="2024-01-09")],
            tag="s3",
            downloaded_at=T3,
        )
        res3 = ledger.import_export(snap3)
        assert res3["changed"] == 1 and res3["removed"] == 1

        # T4: id=2 returns in a later export (reactivation).
        snap4 = _export(
            tmp_path,
            "prices",
            [_price_row(1, price="2.95"), _price_row(2, price="4.25")],
            tag="s4",
            downloaded_at=T4,
        )
        ledger.import_export(snap4)

        # current_records.snapshot reflects latest active snapshot (snap4), not frozen at snap1.
        cur_snaps = ledger.connection.execute(
            "SELECT record_key, snapshot, active FROM current_records "
            "WHERE kind='prices' ORDER BY CAST(record_key AS INTEGER)"
        ).fetchall()
        assert cur_snaps == [("1", snap4["sha256"], 1), ("2", snap4["sha256"], 1)]
    finally:
        ledger.close()

    before_bytes = state.read_bytes()

    # As of T1 (and between T1 and T3): only original $2.50 and $4.00 exist; future T3/T4 hidden.
    at_t1 = query_price_versions_as_of(state, as_of=T1)
    assert [(r.record_key, r.price, r.available_at) for r in at_t1] == [
        ("1", Decimal("2.50"), T1),
        ("2", Decimal("4.00"), T1),
    ]
    assert str(at_t1[0].observed_date) == "2024-01-09"
    assert at_t1[0].available_at == T1

    # Before T3, late correction is still hidden.
    at_t2 = query_price_versions_as_of(state, as_of=T2)
    assert [(r.record_key, r.price) for r in at_t2] == [
        ("1", Decimal("2.50")),
        ("2", Decimal("4.00")),
    ]

    # At T3: id=1 reflects corrected $2.95; id=2 is retired.
    at_t3_active = query_price_versions_as_of(state, as_of=T3, include_retired=False)
    assert [(r.record_key, r.price, r.operation) for r in at_t3_active] == [
        ("1", Decimal("2.95"), "upsert"),
    ]
    at_t3_all = query_price_versions_as_of(state, as_of=T3, include_retired=True)
    assert [(r.record_key, r.operation, r.price) for r in at_t3_all] == [
        ("1", "upsert", Decimal("2.95")),
        ("2", "retire", None),
    ]

    # At T4: reactivation restores id=2 at $4.25.
    at_t4 = query_price_versions_as_of(state, as_of=T4)
    assert [(r.record_key, r.price) for r in at_t4] == [
        ("1", Decimal("2.95")),
        ("2", Decimal("4.25")),
    ]

    # Querying before T1 returns empty (never backdates using 2024-01-09 observed_date).
    assert query_price_versions_as_of(state, as_of=datetime(2025, 1, 1, tzinfo=UTC)) == []

    # Naive as_of is rejected.
    with pytest.raises(ValueError, match="timezone"):
        query_price_versions_as_of(state, as_of=datetime(2026, 12, 5))

    assert state.read_bytes() == before_bytes


def test_capture_is_idempotent_read_only_private_and_keeps_forecast_no_go(tmp_path: Path) -> None:
    state = tmp_path / "state.sqlite3"
    ledger = OpenPricesLedger(state)
    try:
        ledger.import_export(
            _export(tmp_path, "prices", [_price_row(1, price="3.10")], tag="p1", downloaded_at=T1)
        )
        ledger.import_export(
            _export(
                tmp_path,
                "products",
                [{"id": 10, "code": "0123456789012", "quantity": "500 g", "product_quantity": 500}],
                tag="prod1",
                downloaded_at=T1,
            )
        )
        ledger.import_export(
            _export(
                tmp_path,
                "prices",
                [_price_row(1, price="3.40")],
                tag="p2",
                downloaded_at=T2,
            )
        )
    finally:
        ledger.close()

    before = state.read_bytes()
    cap_dir = tmp_path / "captures"
    summary_path = tmp_path / "summary.json"
    m1, idem1 = capture_price_version_history(state, cap_dir, as_of=T2, summary_out=summary_path)
    m2, idem2 = capture_price_version_history(state, cap_dir, as_of=T3, summary_out=summary_path)

    assert idem1 is False
    assert idem2 is True
    assert m1.version_count == 2
    assert m1.correction_versions == 1
    assert m1.forecast_gate_status == "NO GO"
    assert m1.is_synthetic is False
    assert state.read_bytes() == before

    # Verify serialized capture excludes contributor text, proof_id, and product quantity.
    with gzip.open(cap_dir / m1.versions_file, "rt", encoding="utf-8") as handle:
        raw_lines = [line for line in handle if line.strip()]
    assert len(raw_lines) == 2
    for line in raw_lines:
        row = json.loads(line)
        assert "proof_id" not in row
        assert "owner_comment" not in row
        assert "quantity" not in row
        assert row["historical_quantity_verified"] is False
        assert row["is_synthetic"] is False

    # Readiness still returns NO GO (bitemporal table alone does not unlock forecasting).
    readiness_report = assess_readiness(state, as_of=T3)
    assert readiness_report.decision == "NO GO"
    assert readiness_report.training_allowed is False
    assert state.read_bytes() == before


def test_replay_idempotency_out_of_order_guard_and_consistency_failure(tmp_path: Path) -> None:
    state = tmp_path / "state.sqlite3"
    ledger = OpenPricesLedger(state)
    try:
        snap2 = _export(
            tmp_path, "prices", [_price_row(1, price="5.00")], tag="s2", downloaded_at=T2
        )
        ledger.import_export(snap2)
        # Replaying identical snapshot adds zero version rows.
        assert ledger.import_export(snap2)["changed"] == 0
        count = ledger.connection.execute(
            "SELECT count(*) FROM price_record_versions"
        ).fetchone()[0]
        assert count == 1

        # Out-of-order earlier snapshot changing a fact is rejected.
        snap1_older = _export(
            tmp_path, "prices", [_price_row(1, price="4.00")], tag="s1", downloaded_at=T1
        )
        with pytest.raises(ValueError, match="Out-of-order"):
            ledger.import_export(snap1_older)
    finally:
        ledger.close()

    with (
        patch(
            "services.ingestion.price_version_history._sha256_file",
            side_effect=["a" * 64, "b" * 64],
        ),
        pytest.raises(PriceHistoryConsistencyError),
    ):
        capture_price_version_history(state, tmp_path / "cap")


def test_legacy_retirement_without_receipt_has_no_invented_clock(tmp_path: Path) -> None:
    state = tmp_path / "legacy.sqlite3"
    ledger = OpenPricesLedger(state)
    try:
        ledger.import_export(
            _export(tmp_path, "prices", [_price_row(1)], tag="present", downloaded_at=T1)
        )
        ledger.import_export(
            _export(tmp_path, "prices", [_price_row(2)], tag="absent", downloaded_at=T2)
        )
        with ledger.connection:
            ledger.connection.execute("DROP TABLE price_record_versions")
            ledger.connection.execute("DELETE FROM outbox")
    finally:
        ledger.close()

    before = state.read_bytes()
    assert query_price_versions_as_of(state, as_of=T2, include_retired=True, record_key="1") == []
    assert state.read_bytes() == before

    ledger = OpenPricesLedger(state)
    try:
        assert ledger.connection.execute(
            "SELECT count(*) FROM price_record_versions WHERE record_key='1'"
        ).fetchone()[0] == 0
        assert ledger.connection.execute(
            "SELECT active FROM current_records WHERE kind='prices' AND record_key='1'"
        ).fetchone()[0] == 0
    finally:
        ledger.close()
    assert [r.record_key for r in query_price_versions_as_of(state, as_of=T2)] == ["2"]


def test_legacy_state_backfill_and_ro_derivation_preserve_existing_tables(tmp_path: Path) -> None:
    state = tmp_path / "legacy.sqlite3"
    snap1_sha = "1" * 64
    snap2_sha = "2" * 64
    b1 = gzip.compress(
        json.dumps(
            {
                "source": "open_prices",
                "kind": "prices",
                "fetched_at": T1.isoformat(),
                "source_snapshot_sha256": snap1_sha,
                "records": [
                    {"key": "1", "operation": "upsert", "data": _price_row(1, price="1.99")}
                ],
            }
        ).encode("utf-8")
    )
    b2 = gzip.compress(
        json.dumps(
            {
                "source": "open_prices",
                "kind": "prices",
                "fetched_at": T2.isoformat(),
                "source_snapshot_sha256": snap2_sha,
                "records": [
                    {"key": "1", "operation": "upsert", "data": _price_row(1, price="2.29")}
                ],
            }
        ).encode("utf-8")
    )
    with closing(sqlite3.connect(state)) as conn:
        conn.executescript("""
            CREATE TABLE current_records (
                kind TEXT NOT NULL, record_key TEXT NOT NULL, fact_hash TEXT NOT NULL,
                payload TEXT NOT NULL, snapshot TEXT NOT NULL, active INTEGER NOT NULL,
                PRIMARY KEY (kind,record_key)
            );
            CREATE TABLE outbox (
                sha256 TEXT PRIMARY KEY, kind TEXT NOT NULL, fetched_at TEXT NOT NULL,
                body_gz BLOB NOT NULL, byte_size INTEGER NOT NULL,
                record_count INTEGER NOT NULL, sent INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE source_snapshots (
                kind TEXT NOT NULL, sha256 TEXT NOT NULL, metadata TEXT NOT NULL,
                PRIMARY KEY(kind,sha256)
            );
        """)
        conn.execute(
            "INSERT INTO source_snapshots VALUES (?,?,?)",
            ("prices", snap2_sha, json.dumps({"downloaded_at": T2.isoformat()})),
        )
        conn.execute(
            "INSERT INTO current_records VALUES (?,?,?,?,?,1)",
            ("prices", "1", "f" * 64, json.dumps(_price_row(1, price="2.29")), snap2_sha),
        )
        conn.execute(
            "INSERT INTO outbox VALUES (?,'prices',?,?,100,1,1)",
            ("a" * 64, T1.isoformat(), b1),
        )
        conn.execute(
            "INSERT INTO outbox VALUES (?,'prices',?,?,100,1,1)",
            ("b" * 64, T2.isoformat(), b2),
        )
        conn.commit()

    # Read-only capture/query works on legacy DB without modifying its bytes.
    legacy_bytes = state.read_bytes()
    assert query_price_versions_as_of(state, as_of=T1)[0].price == Decimal("1.99")
    assert query_price_versions_as_of(state, as_of=T2)[0].price == Decimal("2.29")
    assert state.read_bytes() == legacy_bytes

    # Reopening via OpenPricesLedger backfills price_record_versions without changing active rows.
    ledger = OpenPricesLedger(state)
    try:
        rows = ledger.connection.execute(
            "SELECT version_seq, available_at FROM price_record_versions ORDER BY version_seq"
        ).fetchall()
        assert len(rows) == 2
        cur = ledger.connection.execute(
            "SELECT snapshot, active FROM current_records WHERE kind='prices' AND record_key='1'"
        ).fetchone()
        assert cur == (snap2_sha, 1)
    finally:
        ledger.close()
