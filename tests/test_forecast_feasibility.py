"""Feasibility counts observable dates rather than fabricated daily fills."""

import gzip
import hashlib
import json
from datetime import UTC, date, datetime, timedelta

from services.ingestion.open_prices import BASE_URL, OpenPricesLedger
from services.ingestion.open_prices_silver import normalize_price
from services.ml.forecast_feasibility import (
    audit_observations,
    build_distribution_artifact,
    render_report,
)

NOW = datetime(2026, 12, 3, tzinfo=UTC)


def observation(day, price="2.50", **changes):
    return normalize_price({
        "id": day + 1, "type": "PRODUCT", "product_code": "0123", "location_id": 20,
        "price": price, "currency": "USD",
        "date": (date(2024, 1, 1) + timedelta(days=day)).isoformat(), **changes,
    }, "a" * 64, {"downloaded_at": NOW.isoformat()}, NOW)


def test_daily_series_has_exact_horizons_and_complete_lag_windows():
    result = audit_observations(observation(day) for day in range(60))
    assert result["series"] == 1
    assert result["exact_14_day_pairs"] == 46
    assert result["complete_45_day_windows"] == 16
    assert result["series_with_complete_45_day_window"] == 1
    assert result["date_counts"]["median"] == 60
    assert result["gaps_days"]["max"] == result["gaps_days"]["median"] == 1


def test_long_span_does_not_imply_daily_training_support():
    result = audit_observations([observation(0), observation(14), observation(100)])
    assert result["series_with_14_day_span"] == 1
    assert result["exact_14_day_pairs"] == 1
    assert result["complete_45_day_windows"] == 0
    assert result["gaps_days"]["max"] == 86


def test_conflicting_dates_are_measured_and_excluded_without_averaging():
    result = audit_observations([
        observation(0), observation(0), observation(0, "3.00"), observation(14),
    ])
    assert result["conflicting_series_dates"] == 1
    assert result["observed_series_dates"] == 2
    assert result["unambiguous_series_dates"] == 1
    assert result["exact_14_day_pairs"] == 0


def test_store_currency_basis_and_barcode_stay_separate_and_bad_rows_do_not_count():
    result = audit_observations([
        observation(0), observation(14, currency="EUR"), observation(14, location_id=21),
        observation(14, price_per="UNIT"), observation(14, product_code="456"),
        observation(14, price="bad"), observation(14, duplicate_of=1),
        observation(14, type="CATEGORY", product_code=None, category_tag="en:apples"),
    ])
    assert result["input_rows"] == 8 and result["eligible_barcode_rows"] == 5
    assert result["series"] == 5 and result["exact_14_day_pairs"] == 0


def test_empty_audit_has_no_fabricated_summary_values():
    result = audit_observations([])
    assert result["series"] == 0 and result["date_counts"]["median"] is None
    assert result["gaps_days"]["max"] is None


def test_report_uses_measured_counts_and_states_snapshot_limits():
    result = audit_observations([observation(0), observation(14)])
    report = render_report(result, NOW, "a" * 64)
    assert "| exact_14_day_pairs | 1 |" in report
    assert "No model was fitted" in report and "availability" in report


def test_readiness_reports_best_and_latest_streak_without_spanning_gaps():
    details = []
    result = audit_observations(
        [observation(day) for day in [*range(44), 50, 51]], write_series=details.append,
    )
    series, = details
    assert series["missing_days_best_streak"] == 1
    assert series["additional_days_after_latest_observation"] == 43
    assert series["barcode"] == "0123" and series["currency"] == "USD"
    assert result["real_training_gate"]["decision"] == "NO GO"
    assert "historical_revision_availability_unverified" in result["real_training_gate"]["reasons"]

def test_distribution_from_synthetic_state_is_aggregate_only(tmp_path):
    state = tmp_path / "synthetic-state.sqlite3"
    ledger = OpenPricesLedger(state)
    export = tmp_path / "synthetic-prices.gz"
    rows = []
    for code, days in (("111", [0, 1, 2, 10]), ("222", [0]), ("333", [0, 0])):
        for day in days:
            rows.append({
                "id": len(rows) + 1, "type": "PRODUCT", "product_code": code,
                "location_id": 20, "price": str(2 + len(rows)), "currency": "USD",
                "date": (date(2024, 1, 1) + timedelta(days=day)).isoformat(),
            })
    export.write_bytes(gzip.compress(b"\n".join(json.dumps(row).encode() for row in rows)))
    ledger.import_export({
        "downloaded_at": NOW.isoformat(), "url": BASE_URL + "/prices.jsonl.gz",
        "license": "ODbL-1.0", "kind": "prices", "path": str(export),
        "sha256": hashlib.sha256(export.read_bytes()).hexdigest(),
    })
    ledger.close()
    before = state.read_bytes()
    data = build_distribution_artifact(state, NOW)
    assert data["state_sha256"] == hashlib.sha256(before).hexdigest()
    assert state.read_bytes() == before
    assert data["series"] == 3 and data["gap_pairs"] == 3
    assert data["observed_max_run_days"] == 3 and data["median_gap_days"] == 1
    assert [item["count"] for item in data["longest_run_bins"]] == [1, 1, 0, 1, 0, 0, 0]
    assert [item["count"] for item in data["gap_bins"]] == [2, 0, 1, 0, 0, 0, 0, 0]
    assert data["required_run_days"] == 45
    assert "barcode" not in json.dumps(data) and "location_id" not in json.dumps(data)
