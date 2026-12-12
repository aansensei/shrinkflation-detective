"""Retained snapshot dates and projected observation clocks have distinct meanings."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

import services.ml.readiness as readiness
from services.ingestion.open_prices import OpenPricesLedger
from tests.test_open_prices import exported, price

FIRST = datetime(2026, 12, 1, 12, tzinfo=UTC)
SECOND = datetime(2026, 12, 2, 12, tzinfo=UTC)
CUTOFF = datetime(2026, 12, 3, 12, tzinfo=UTC)


def _two_snapshots(tmp_path):
    state = tmp_path / "state.sqlite3"
    ledger = OpenPricesLedger(state)
    try:
        first = exported(tmp_path, "prices", [{**price(), "type": "PRODUCT"}], "first")
        first["downloaded_at"] = FIRST.isoformat()
        ledger.import_export(first)
        second = exported(
            tmp_path, "prices", [{**price(), "type": "PRODUCT", "updated": "refresh"}], "second"
        )
        second["downloaded_at"] = SECOND.isoformat()
        assert ledger.import_export(second)["changed"] == 0
    finally:
        ledger.close()
    return state


def test_retained_days_survive_projection_refresh_without_unlocking_training(tmp_path):
    state = _two_snapshots(tmp_path)
    before = state.read_bytes()
    report = tmp_path / "readiness.md"
    result = readiness.assess_readiness(state, as_of=CUTOFF, report_path=report)
    assert result.eligibility.snapshot_availability_days == 1
    assert result.collection.retained_price_snapshots == 2
    assert result.collection.retained_snapshot_days == 2
    assert result.collection.active_price_snapshots == 1
    assert result.collection.first_retained_download_at == FIRST
    assert result.collection.last_retained_download_at == SECOND
    assert result.collection.invalid_snapshot_metadata == 0
    assert result.collection.future_price_snapshots == 0
    assert result.decision == "NO GO" and not result.training_allowed
    assert "historical_revision_availability_unverified" in result.reasons
    assert "Retained price snapshot dates | 2" in report.read_text()
    assert "not a record-level revision history" in report.read_text()
    assert state.read_bytes() == before


def test_identical_digest_reimport_does_not_invent_another_retained_day(tmp_path):
    state = tmp_path / "state.sqlite3"
    ledger = OpenPricesLedger(state)
    try:
        source = exported(tmp_path, "prices", [price()])
        source["downloaded_at"] = FIRST.isoformat()
        ledger.import_export(source)
        ledger.import_export({**source, "downloaded_at": SECOND.isoformat()})
    finally:
        ledger.close()
    result = readiness.assess_readiness(state, as_of=CUTOFF)
    assert result.collection.retained_snapshot_days == 1
    assert result.collection.last_retained_download_at == FIRST


@pytest.mark.parametrize(
    "bad",
    [
        "not-json",
        "[]",
        "{}",
        '{"downloaded_at":null}',
        '{"downloaded_at":"2026-12-01T00:00:00"}',
        '{"downloaded_at":"bad-clock"}',
    ],
)
def test_invalid_unused_snapshot_metadata_is_diagnosed_without_counting_a_day(tmp_path, bad):
    state = _two_snapshots(tmp_path)
    ledger = OpenPricesLedger(state)
    try:
        with ledger.connection:
            ledger.connection.execute(
                "INSERT INTO source_snapshots VALUES (?,?,?)", ("prices", "bad", bad)
            )
    finally:
        ledger.close()
    result = readiness.assess_readiness(state, as_of=CUTOFF)
    assert result.collection.invalid_snapshot_metadata == 1
    assert result.collection.retained_snapshot_days == 2
    assert result.collection.retained_price_snapshots == 2


def test_future_and_other_kind_snapshots_cannot_inflate_retained_coverage(tmp_path):
    state = _two_snapshots(tmp_path)
    ledger = OpenPricesLedger(state)
    try:
        with ledger.connection:
            ledger.connection.executemany(
                "INSERT INTO source_snapshots VALUES (?,?,?)",
                [
                    ("prices", "future", json.dumps({"downloaded_at": "2026-12-04T00:00:00Z"})),
                    ("products", "other", json.dumps({"downloaded_at": "2026-11-01T00:00:00Z"})),
                    (
                        "prices",
                        "same-utc-date",
                        json.dumps({"downloaded_at": "2026-12-01T23:00:00-06:00"}),
                    ),
                ],
            )
    finally:
        ledger.close()
    result = readiness.assess_readiness(state, as_of=CUTOFF)
    assert result.collection.retained_price_snapshots == 3
    assert result.collection.retained_snapshot_days == 2
    assert result.collection.future_price_snapshots == 1
    assert result.collection.first_retained_download_at == FIRST


def test_empty_state_has_no_invented_snapshot_dates(tmp_path):
    state = tmp_path / "state.sqlite3"
    OpenPricesLedger(state).close()
    result = readiness.assess_readiness(state, as_of=CUTOFF)
    assert result.collection.retained_price_snapshots == 0
    assert result.collection.retained_snapshot_days == 0
    assert result.collection.active_price_snapshots == 0
    assert result.collection.first_retained_download_at is None
    assert result.collection.last_retained_download_at is None


def test_legacy_readiness_report_without_collection_diagnostics_remains_readable(tmp_path):
    result = readiness.assess_readiness(_two_snapshots(tmp_path), as_of=CUTOFF)
    payload = result.model_dump(mode="json")
    payload.pop("collection", None)
    assert readiness.ReadinessReport.model_validate(payload).collection is None
