"""Silver records retain quality defects without inventing historical package sizes."""

import gzip
import hashlib
import json
import sqlite3
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from services.ingestion.open_prices import BASE_URL, OpenPricesLedger
from services.ingestion.open_prices_silver import (
    iter_silver_observations,
    normalize_price,
    write_silver,
)

NOW = datetime(2026, 12, 3, tzinfo=UTC)
META = {
    "downloaded_at": "2026-12-02T23:23:10+00:00",
    "url": BASE_URL + "/prices.jsonl.gz", "license": "ODbL-1.0",
}


def record(**changes):
    return {
        "id": 1, "type": "PRODUCT", "product_code": "0123", "product_id": 10,
        "location_id": 20, "price": "2.50", "currency": "USD", "date": "2024-01-09",
        **changes,
    }


def test_package_price_never_uses_current_quantity_and_has_two_clocks():
    row = normalize_price(record(product_quantity=400), "a" * 64, META, NOW)
    assert row.price == Decimal("2.50") and row.price_basis == "package"
    assert row.unit_price is None and row.base_unit is None
    assert "historical_quantity_unverified" in row.quality_flags
    assert row.price_date == date(2024, 1, 9)
    assert row.available_at == datetime(2026, 12, 2, 23, 23, 10, tzinfo=UTC)
    assert row.eligible_for_price_history
    assert row.license == "ODbL-1.0" and row.source_snapshot_sha256 == "a" * 64


@pytest.mark.parametrize("basis,unit", [("KILOGRAM", "g"), ("LITER", "ml"), ("UNIT", "ct")])
def test_only_explicit_observation_basis_allows_unit_normalization(basis, unit):
    row = normalize_price(record(price_per=basis), "a" * 64, META, NOW)
    expected = Decimal("2.50") if unit == "ct" else Decimal("0.0025")
    assert row.unit_price == expected and row.base_unit == unit
    assert "historical_quantity_unverified" not in row.quality_flags


@pytest.mark.parametrize("changes,flag", [
    ({"price": "NaN"}, "invalid_price"),
    ({"price": 0}, "invalid_price"),
    ({"price": True}, "invalid_price"),
    ({"date": "2024-02-30"}, "invalid_date"),
    ({"date": "2026-12-04"}, "future_date"),
    ({"date": "1999-12-31"}, "pre_2000_date"),
    ({"currency": None}, "invalid_currency"),
    ({"duplicate_of": 2}, "duplicate"),
    ({"location_id": None}, "missing_location"),
    ({"product_code": None}, "missing_product_code"),
    ({"price_per": "UNKNOWN"}, "unknown_price_basis"),
])
def test_quality_defects_remain_visible_and_are_ineligible(changes, flag):
    row = normalize_price(record(**changes), "a" * 64, META, NOW)
    assert flag in row.quality_flags and not row.eligible_for_price_history


def test_missing_or_future_availability_is_not_point_in_time_safe():
    row = normalize_price(record(), "a" * 64, {}, NOW)
    assert row.available_at is None and "invalid_availability" in row.quality_flags
    future = {**META, "downloaded_at": "2026-12-04T00:00:00Z"}
    assert not normalize_price(record(), "a" * 64, future, NOW).eligible_for_price_history
    with pytest.raises(ValueError, match="aware"):
        normalize_price(record(), "a" * 64, META, NOW.replace(tzinfo=None))


def test_read_only_snapshot_export_preserves_state_bytes_and_retains_flagged_rows(tmp_path):
    state = tmp_path / "state.sqlite3"
    ledger = OpenPricesLedger(state)
    export = tmp_path / "prices.gz"
    export.write_bytes(gzip.compress(b"\n".join(
        json.dumps(row).encode() for row in [record(), record(id=2, price="bad")]
    )))
    ledger.import_export({
        **META, "kind": "prices", "path": str(export),
        "sha256": hashlib.sha256(export.read_bytes()).hexdigest(),
    })
    ledger.close()
    before = state.read_bytes()
    rows = list(iter_silver_observations(state, NOW))
    assert len(rows) == 2 and sum(row.eligible_for_price_history for row in rows) == 1
    result = write_silver(state, tmp_path / "silver", NOW)
    assert result["rows"] == 2 and result["eligible_price_history_rows"] == 1
    assert state.read_bytes() == before
    with gzip.open(tmp_path / "silver/observations.jsonl.gz", "rt") as source:
        serialized = [json.loads(line) for line in source]
    assert serialized[0]["price"] == "2.50"
    assert serialized[0]["is_synthetic"] is False
    assert "invalid_price" in serialized[1]["quality_flags"]


def test_missing_state_is_not_created(tmp_path):
    state = tmp_path / "absent.sqlite3"
    with pytest.raises(sqlite3.OperationalError, match="unable to open"):
        list(iter_silver_observations(state, NOW))
    assert not state.exists()
