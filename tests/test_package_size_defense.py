"""Regression checks for aligned parsing, text flags and post hoc robustness."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from scripts.recheck_package_sizes import compare_forms, extract_forms
from services.package_sizes.audit import audit_primary_events, flag_written_forms, main
from services.package_sizes.events import FdcRecord, analyze_records
from services.package_sizes.parser import parse_size_candidates
from services.package_sizes.robustness import (
    checked_summary,
    compute_robustness,
    is_borderline,
    looks_like_unit_relabel,
    summarize_robustness,
)
from services.package_sizes.storage import save_events_to_sqlite


def event(after="90 g", *, before="100 g", brand="A", barcode="1", year=2022):
    records = [
        FdcRecord(1, barcode, brand, "", "Snack", before, "2020-01-01", ""),
        FdcRecord(2, barcode, brand, "", "Snack", after, f"{year}-01-01", ""),
    ]
    return analyze_records(records).primary_events[0]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("3 Quart/5.4 fl oz", "101.4 fl oz/3 L"),
        ("1 QT/1.8 FL OZ", "1 LTR"),
        ("5 lbs/80 oz/2.6 KG", "80 oz"),
        ("26.5 ONZ", "32 oz/992 g"),
        ("5 LB/10 0Z/2,55 kg", "2.55 kg/425 g"),
        ("12 oz/369 g", "9 oz/255 g"),
        ("11.4 oz/324 g", "11.01 oz/3121 g"),
        ("8.4 OZ/338 g", "8.8 oz/249 g"),
    ],
)
def test_aligned_parser_excludes_each_disputed_event(before, after):
    comparable, changed, pct = compare_forms(extract_forms(before), extract_forms(after))
    assert comparable
    assert not (changed and pct is not None and 0.02 <= abs(pct) <= 0.25)


def test_aligned_metric_priority_mixed_fractions_and_physical_veto():
    _, changed, pct = compare_forms(extract_forms("8 1/2 oz/241 g"), extract_forms("9 oz"))
    assert changed and pct == pytest.approx((255.1455 - 241) / 241)
    assert compare_forms(extract_forms("6 oz/170 g"), extract_forms("5.3 oz/150 g"))[2] == (
        pytest.approx(-20 / 170)
    )
    assert compare_forms(extract_forms("10 ct 100 g"), extract_forms("10 ct 90 g"))[1]


@pytest.mark.parametrize(
    ("before", "after", "flag"),
    [
        ("1 lb 4 oz", "18 oz", "compound_imperial"),
        ("4 ct / 25 g", "4 ct / 22 g", "multipack_or_count"),
        ("8 1/2 oz", "9 oz", "fractions"),
        ("net 100 g drained 80 g", "net 90 g drained 70 g", "net_drained"),
        ("100 g/3.5 oz", "90 g", "several_amounts"),
        ("15 oz/448 mL", "14.5 oz/411 g", "dimension_tokens_changed"),
        ("13 oz/38 g", "1.3 oz", "contradictory_forms"),
    ],
)
def test_audit_flags_raw_form_risks(before, after, flag):
    assert flag in flag_written_forms(event(after, before=before))


def test_audit_has_all_event_ids_and_does_not_assign_verdicts():
    events = [event(), event("110 g", barcode="2")]
    result = audit_primary_events(events)
    assert result["total_events"] == 2
    assert result["flagged_events"] == 0
    assert {row["event_id"] for row in result["events"]} == {e.event_id for e in events}
    assert all("owner_verdict" not in row for row in result["events"])


def test_audit_command_reads_synthetic_database(tmp_path):
    result = analyze_records(
        [
            FdcRecord(1, "1", "A", "", "Snack", "100 g/3.5 oz", "2021-01-01", ""),
            FdcRecord(2, "1", "A", "", "Snack", "90 g", "2022-01-01", ""),
        ]
    )
    database, output = tmp_path / "events.sqlite3", tmp_path / "audit.json"
    save_events_to_sqlite(result, database)
    assert main(["--sqlite", str(database), "--output", str(output)]) == 0
    audit = json.loads(output.read_text())
    assert audit["flagged_events"] == 1
    assert audit["classes"]["several_amounts"]["event_ids"] == ["1:1:2"]


def test_relabel_filter_requires_single_opposite_system_same_dimension():
    assert looks_like_unit_relabel(event("32 g", before="1.1 oz"))
    assert not looks_like_unit_relabel(event("32 g", before="1 oz"))
    assert not looks_like_unit_relabel(event("32 g", before="1.1 oz/31 g"))
    assert not looks_like_unit_relabel(event("102 g"))


def test_equal_owner_weight_and_bootstrap_differences_use_both_periods():
    events = [replace(event(brand="A", barcode=str(i)), data_source="LI") for i in range(9)]
    events += [replace(event("110 g", brand="B", barcode="10"), data_source="LI")]
    events += [replace(event("110 g", brand="A", barcode="11", year=2021), data_source="LI")]
    events += [replace(event("90 g", brand="B", barcode="12", year=2021), data_source="LI")]
    ordinary = summarize_robustness(events)
    equal = summarize_robustness(events, equal_weight=True)
    assert ordinary["reduction_share_pct"] == 83.33
    assert equal["reduction_share_pct"] == 70.0
    assert equal["label_insight"]["difference_points"] == 0
    assert equal["label_insight"]["ci_low"] < 0 < equal["label_insight"]["ci_high"]
    assert summarize_robustness([])["reduction_share_pct"] is None


def test_robustness_removes_ranked_owners_and_reports_all_leave_one_out():
    events = [event(brand="A", barcode=str(i)) for i in range(4)]
    events += [event("110 g", brand="B", barcode="9")]
    events += [
        replace(
            event("32 g", before="1.1 oz", brand="C", barcode="10"),
            data_source_before="LI",
            data_source="GDSN",
        )
    ]
    result = compute_robustness(events)
    variants = {row["name"]: row for row in result["variants"]}
    assert result["status"] == "post_hoc"
    assert variants["without_largest_1"]["removed_brands"] == ["A"]
    assert variants["without_largest_1"]["events"] == 2
    assert variants["without_unit_relabels"]["events"] == 5
    assert variants["without_cross_provider"]["events"] == 5
    assert len(result["leave_one_out"]) == 3
    assert result["leave_one_out_min"]["removed_brand"] == "A"


def test_aligned_parser_rounds_base_quantities_before_pair_selection():
    assert extract_forms("0.88 oz") == [(24.9476, "g", False)]


@pytest.mark.parametrize(
    ("raw", "value", "unit"),
    [
        ("2,55 kg", 2550, "g"),
        ("1,5 L", 1500, "ml"),
        ("1,000 g", 1000, "g"),
        ("1,000,000 g", 1000000, "g"),
        ("360 g/12,7 oz", 360, "g"),
        ("5 LB/10 0Z/2,55 kg", 2550, "g"),
    ],
)
def test_decimal_commas_and_thousands_in_both_parsers(raw, value, unit):
    main_forms = parse_size_candidates(raw)
    aligned_forms = extract_forms(raw)
    assert any(c.value == value and c.base_unit == unit and c.is_metric for c in main_forms)
    assert (value, unit, True) in aligned_forms
    assert all(c.value != 55000 for c in main_forms)
    if raw == "360 g/12,7 oz":
        assert any(c.value == pytest.approx(12.7 * 28.3495, abs=0.0001) for c in main_forms)
        assert any(c[0] == pytest.approx(12.7 * 28.3495, abs=0.0001) for c in aligned_forms)


def test_borderline_interval_endpoints_trigger_full_recomputation():
    row = {"ci_low": 54, "ci_high": 71, "label_insight": {"ci_low": 4, "ci_high": 30}}
    assert not is_borderline(row)
    row["label_insight"]["ci_low"] = -2
    assert is_borderline(row)
    row["label_insight"]["ci_low"] = 4
    row["ci_low"] = 53
    assert is_borderline(row)


def test_checked_summary_does_not_assert_a_seed_sensitive_conclusion(monkeypatch):
    from services.package_sizes import robustness

    calls = []

    def sampled(events, *, equal_weight=False, replicates=10000, seed=42):
        calls.append((replicates, seed))
        return {
            "seed": seed,
            "bootstrap_replicates": replicates,
            "ci_low": 60,
            "ci_high": 70,
            "label_insight": {"ci_low": 2 if seed == 42 else -1, "ci_high": 30},
        }

    monkeypatch.setattr(robustness, "summarize_robustness", sampled)
    summary = checked_summary([])
    assert summary["label_insight"]["conclusion"] == "seed_sensitive"
    assert summary["share_conclusion"] == "above"
    assert calls == [(10000, 42), (10000, 43)]
