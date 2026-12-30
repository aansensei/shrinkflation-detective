"""Recount tests use fictional rows and check the committed aggregate."""

import json

from scripts.recount_republished_rows import (
    OUTPUT,
    PUBLISHED,
    compare_revisions,
    derive_comparison,
    describe_copies,
    describe_dropped,
    matches_published,
)
from services.package_sizes.events import FdcRecord, analyze_records


def record(fdc_id: int, weight: str, date: str, publication: str = "2024-01-01") -> FdcRecord:
    return FdcRecord(fdc_id, "123", "Fictional Foods", "", "", weight, date, "", publication)


def test_copies_and_dropped_weight_classification() -> None:
    group = [
        record(1, "100 g", "2021-01-01"),
        record(2, "3.527 oz", "2021-01-01"),
        record(3, "80 g", "2021-01-01"),
        record(4, "200 ml", "2021-01-01"),
        record(5, "100 g", "2021-01-01"),
    ]
    assert describe_dropped({"123": group}) == {
        "same_text": 1, "same_size_other_text": 1, "different_size": 1, "not_comparable": 1,
    }
    assert describe_copies({"123": group}) == {
        "groups": 1, "extra_rows": 4, "groups_same_weight": 0, "groups_same_listed_fields": 0,
    }


def test_revisions_and_all_rows_use_same_event_rules() -> None:
    records = [
        record(1, "100 g", "2021-01-01"),
        record(2, "100 g", "2021-01-01", "2025-01-01"),
        record(3, "90 g", "2023-01-01"),
    ]
    result = analyze_records(records)
    out = compare_revisions(result, records)
    clean, raw = out["one_row_per_revision"], out["every_row"]
    assert clean["pairs_total"] == 1
    assert raw["pairs_total"] == 2
    assert clean["reductions"] == raw["reductions"] == 1
    assert clean["years"]["2023"]["per_1000"] == 1000
    assert raw["years"]["2021"]["per_1000"] == 0
    assert clean["rows_collapsed"] == 1
    assert analyze_records(records) == result


def test_aggregate_matches_published_study() -> None:
    out = json.loads(OUTPUT.read_text("utf-8"))
    published = json.loads(PUBLISHED.read_text("utf-8"))
    assert matches_published(out, published)
    assert sum(out["dropped_rows"].values()) == out["one_row_per_revision"]["rows_collapsed"]
    assert out["every_row"]["pairs_total"] == 459540
    assert out["every_row"]["reductions"] == 484
    assert out["every_row"]["enlargements"] == 269
    assert out["every_row"]["share_pct"] == 64.28
    assert out["every_row"]["share_ci"] == [58.18, 70.27]
    assert [row["per_1000"] for row in out["every_row"]["years"].values()] == [0.31, 2.0, 2.48]
    assert out["dropped_rows"] == {
        "same_text": 186643,
        "same_size_other_text": 82809,
        "different_size": 154,
        "not_comparable": 667,
    }
    assert out["derived"] == derive_comparison(out["one_row_per_revision"], out["every_row"])


def test_derived_ratios_use_displayed_rates() -> None:
    clean = {"years": {
        "2021": {"pairs": 10, "per_1000": 1.22},
        "2022": {"pairs": 20, "per_1000": 3.19},
        "2023": {"pairs": 30, "per_1000": 2.95},
    }}
    raw = {"years": {
        "2021": {"pairs": 40, "per_1000": 0.31},
        "2022": {"pairs": 50, "per_1000": 2.0},
        "2023": {"pairs": 60, "per_1000": 2.48},
    }}
    assert derive_comparison(clean, raw) == {
        "rise_2021_to_2023_every_row": 8.0,
        "rise_2021_to_2023_one_row": 2.42,
        "pairs_inflation": {"2021": 4.0, "2022": 2.5, "2023": 2.0},
        "share_of_2021_pairs_removed": 0.75,
    }
