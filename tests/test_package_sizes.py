"""Unit tests for USDA FDC package size parser, events, rates, verification, and storage."""

from __future__ import annotations

import csv
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from services.package_sizes.candidates import scan_new_barcode_candidates
from services.package_sizes.events import (
    FdcRecord,
    analyze_records,
    extract_iso_year,
    normalize_gtin,
)
from services.package_sizes.parser import (
    compare_package_sizes,
    parse_all_sizes,
)
from services.package_sizes.rates import (
    brand_cluster_bootstrap_ci,
    compute_study_rates,
    deduplicate_brand_size_events,
)
from services.package_sizes.storage import (
    load_events_to_postgres,
    save_events_to_sqlite,
)
from services.package_sizes.study import build_study_payload, format_parsed_size
from services.package_sizes.verification import (
    VERIFICATION_COLUMNS,
    write_verification_csv,
)


def _make_record(
    fdc_id: int,
    gtin: str,
    pw: str,
    mod_date: str,
    *,
    brand_owner: str = "ACME FOODS",
    category: str = "Chips & Snacks",
    avail_date: str = "",
    pub_date: str = "",
) -> FdcRecord:
    return FdcRecord(
        fdc_id=fdc_id,
        gtin_normalized=normalize_gtin(gtin),
        brand_owner=brand_owner,
        brand_name="ACME",
        branded_food_category=category,
        package_weight=pw,
        modified_date=mod_date,
        available_date=avail_date,
        publication_date=pub_date,
        description=f"ACME Item {fdc_id}",
    )


def test_golden_no_change_cross_form_conversions() -> None:
    """Equivalent metric/imperial forms within 2% must not trigger false changes."""
    c1 = compare_package_sizes("58 g", "2 oz/58 g")
    assert c1.comparable is True
    assert c1.changed is False
    assert c1.reason == "no_change_within_tolerance"

    c2 = compare_package_sizes("566 g", "1 LB/4 OZ/566 g")
    assert c2.comparable is True
    assert c2.changed is False

    c3 = compare_package_sizes("32 g", "1.1 oz/32 g")
    assert c3.comparable is True
    assert c3.changed is False


def test_golden_reduction_dual_form() -> None:
    """Genuine reduction across dual-unit labels selects metric match and direction."""
    comp = compare_package_sizes("6 oz/170 g", "5.3 OZ/150 g")
    assert comp.comparable is True
    assert comp.changed is True
    assert comp.direction == "reduction"
    assert comp.base_unit == "g"
    assert comp.before_value == 170.0
    assert comp.after_value == 150.0
    assert comp.pct_change is not None
    assert comp.pct_change == pytest.approx(-20.0 / 170.0, rel=1e-4)


def test_parser_compounds_multipacks_count_gs1_and_invalid() -> None:
    assert parse_all_sizes("1 LB 4 OZ") == [(566.99, "g")]
    assert parse_all_sizes("1 LB/4 OZ/566 g") == [(566.99, "g"), (566.0, "g")]
    assert parse_all_sizes("12 x 12 fl oz") == [(4258.584, "ml")]
    assert parse_all_sizes("4 ct / 12 fl oz") == [(1419.528, "ml")]
    assert parse_all_sizes("12 pack 12 oz") == [(4082.328, "g")]
    assert parse_all_sizes("24 ct") == [(24.0, "ct")]
    assert parse_all_sizes("12 count") == [(12.0, "ct")]
    assert parse_all_sizes("6 rolls") == [(6.0, "ct")]
    assert parse_all_sizes("1.55 ONZ") == [(round(1.55 * 28.3495, 4), "g")]
    assert parse_all_sizes(".95 L") == [(950.0, "ml")]
    assert parse_all_sizes("") == []
    assert parse_all_sizes("-12 oz") == []
    assert parse_all_sizes("oz") == []

    # Incompatible units do not register as comparable or changed.
    incomp = compare_package_sizes("24 ct", "500 g")
    assert incomp.comparable is False
    assert incomp.changed is False
    assert incomp.reason == "incompatible_units"

    # Multipack count-prefixed physical size changes use physical volume, not pack count.
    pack_shrink = compare_package_sizes("4 ct / 12 fl oz", "4 ct / 10 fl oz")
    assert pack_shrink.changed is True
    assert pack_shrink.direction == "reduction"
    assert pack_shrink.base_unit == "ml"


def test_barcode_normalization_and_chronological_ordering() -> None:
    assert normalize_gtin(" 000123456789 ") == "123456789"
    assert normalize_gtin("00000") == ""
    assert extract_iso_year("2023-05-14") == 2023
    assert extract_iso_year("") is None

    # Earlier fdc_id with later modified_date sorts AFTER later fdc_id with earlier modified_date.
    recs = [
        _make_record(200, "000999", "100 g", "2022-01-01"),
        _make_record(100, "999", "90 g", "2023-01-01"),
    ]
    res = analyze_records(recs)
    assert res.coverage.unique_barcodes == 1
    assert res.coverage.barcodes_with_2plus_readable == 1
    assert len(res.primary_events) == 1
    ev = res.primary_events[0]
    assert ev.direction == "reduction"
    assert ev.fdc_id_before == 200
    assert ev.fdc_id_after == 100
    assert ev.modified_year == 2023


def test_reversion_removal_and_asymmetric_20_to_25_pct_reversion() -> None:
    # Standard oscillation: 100 g -> 90 g -> 100 g drops both transitions.
    osc = [
        _make_record(1, "111", "100 g", "2022-01-01"),
        _make_record(2, "111", "90 g", "2022-06-01"),
        _make_record(3, "111", "100 g", "2022-09-01"),
    ]
    # Asymmetric >20% reduction that reverts: 100 -> 78 (-22%) -> 100 (+28.2%).
    asym = [
        _make_record(4, "222", "100 g", "2022-01-01"),
        _make_record(5, "222", "78 g", "2022-06-01"),
        _make_record(6, "222", "100 g", "2022-09-01"),
    ]
    # Persistent change after reversion: 100 -> 90 -> 100 -> 88 leaves 100 -> 88.
    persist = [
        _make_record(7, "333", "100 g", "2022-01-01"),
        _make_record(8, "333", "90 g", "2022-03-01"),
        _make_record(9, "333", "100 g", "2022-06-01"),
        _make_record(10, "333", "88 g", "2023-02-01"),
    ]
    res = analyze_records([*osc, *asym, *persist])
    assert res.primary_reversions_removed == 6
    assert len(res.primary_events) == 1
    ev = res.primary_events[0]
    assert ev.gtin_normalized == "333"
    assert ev.before_value == 100.0
    assert ev.after_value == 88.0
    assert ev.modified_year == 2023


def test_sensitivity_bands() -> None:
    recs = [
        # 1.5% reduction: included only in 1% to 25%.
        _make_record(1, "101", "100 g", "2022-01-01"),
        _make_record(2, "101", "98.5 g", "2022-06-01"),
        # 3% reduction: included in 1%, 2%, and no-ceiling, excluded in 5%.
        _make_record(3, "102", "100 g", "2022-01-01"),
        _make_record(4, "102", "97 g", "2022-06-01"),
        # 10% reduction: included in all 4 bands.
        _make_record(5, "103", "100 g", "2022-01-01"),
        _make_record(6, "103", "90 g", "2022-06-01"),
        # 40% reduction: included only in 2% no ceiling.
        _make_record(7, "104", "100 g", "2022-01-01"),
        _make_record(8, "104", "60 g", "2022-06-01"),
    ]
    res = analyze_records(recs)
    assert len(res.sensitivities["1_to_25_pct"].events) == 3
    assert len(res.sensitivities["2_to_25_pct"].events) == 2
    assert len(res.sensitivities["5_to_25_pct"].events) == 1
    assert len(res.sensitivities["2_pct_no_ceiling"].events) == 3


def test_rates_cluster_bootstrap_dedup_and_suppression() -> None:
    records: list[FdcRecord] = []
    fid = 1
    # 2022: 18 reductions across 4 brands + 2 enlargements + 485 unchanged pairs in Snacks.
    for i in range(18):
        brand = f"BRAND_{i % 4}"
        gtin = f"100{i}"
        records.append(
            _make_record(fid, gtin, "100 g", "2021-06-01", brand_owner=brand, category="Snacks")
        )
        records.append(
            _make_record(
                fid + 1, gtin, "90 g", "2022-06-01", brand_owner=brand, category="Snacks"
            )
        )
        fid += 2
    for i in range(2):
        brand = f"BRAND_E{i}"
        gtin = f"200{i}"
        records.append(
            _make_record(fid, gtin, "100 g", "2021-06-01", brand_owner=brand, category="Snacks")
        )
        records.append(
            _make_record(
                fid + 1, gtin, "110 g", "2022-06-01", brand_owner=brand, category="Snacks"
            )
        )
        fid += 2
    for i in range(485):
        gtin = f"300{i}"
        records.append(
            _make_record(
                fid, gtin, "100 g", "2021-06-01", brand_owner="UNCHANGED", category="Snacks"
            )
        )
        records.append(
            _make_record(
                fid + 1, gtin, "100 g", "2022-06-01", brand_owner="UNCHANGED", category="Snacks"
            )
        )
        fid += 2
    # Thin 2024 category with only 2 changes (< 15, < 500 pairs -> suppressed).
    for i in range(2):
        gtin = f"400{i}"
        records.append(
            _make_record(fid, gtin, "100 g", "2023-06-01", brand_owner=f"B{i}", category="Candy")
        )
        records.append(
            _make_record(
                fid + 1, gtin, "90 g", "2024-06-01", brand_owner=f"B{i}", category="Candy"
            )
        )
        fid += 2

    res = analyze_records(recs := records)
    assert len(recs) > 0
    rates = compute_study_rates(res, replicates=100, seed=42)

    assert rates.total_reductions == 20
    assert rates.total_enlargements == 2
    assert rates.overall_median_reduction_pct == 10.0

    # Snacks has 505 updated pairs and 20 changes (eligible); Candy is suppressed.
    assert len(rates.categories) == 1
    assert rates.categories[0].category == "Snacks"
    assert rates.suppressed_category_count == 1

    # 2024 is marked thin.
    yr_2024 = next(y for y in rates.yearly if y.year == 2024)
    assert yr_2024.is_thin is True
    assert yr_2024.is_suppressed is True

    # Deduplication collapses the 18 reductions across 4 brands into 4 brand-size rows.
    dedup = deduplicate_brand_size_events(res.primary_events)
    assert len(dedup) == 8  # 4 Snacks reduction brands + 2 Snacks enl + 2 Candy red

    ci_lo, ci_hi = brand_cluster_bootstrap_ci(res.primary_events, replicates=100, seed=42)
    assert ci_lo is not None and ci_hi is not None
    assert 0.0 <= ci_lo <= ci_hi <= 100.0


def test_verification_csv_sqlite_postgres_dry_run_and_study_json(tmp_path: Path) -> None:
    records = [
        _make_record(1, "1001", "100 g", "2021-01-01", brand_owner="B1", category="CatA"),
        _make_record(2, "1001", "90 g", "2022-05-01", brand_owner="B1", category="CatA"),
        _make_record(3, "1002", "200 ml", "2022-01-01", brand_owner="B2", category="CatB"),
        _make_record(4, "1002", "220 ml", "2024-05-01", brand_owner="B2", category="CatB"),
    ]
    res = analyze_records(records)
    rates = compute_study_rates(res, replicates=50, seed=42)

    csv_path = tmp_path / "owner_verification.csv"
    sampled = write_verification_csv(res.primary_events, csv_path, sample_size=60, seed=42)
    assert len(sampled) == 2
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert tuple(reader.fieldnames or ()) == VERIFICATION_COLUMNS
        rows = list(reader)
        assert len(rows) == 2
        for row in rows:
            assert row["owner_verdict"] == ""
            assert row["owner_notes"] == ""
            assert row["fdc_url_after"].startswith("https://fdc.nal.usda.gov/fdc-app.html#/food-details/")

    sqlite_path = tmp_path / "fdc.sqlite3"
    sq_res = save_events_to_sqlite(res, sqlite_path)
    assert sq_res.executed is True
    assert sq_res.events_written == 2
    conn = sqlite3.connect(sqlite_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM fdc_ingestion_runs").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM fdc_package_size_events").fetchone()[0] == 2
    finally:
        conn.close()

    pg_dry = load_events_to_postgres(res)
    assert pg_dry.dry_run is True
    assert pg_dry.executed is False
    assert pg_dry.events_written == 2

    payload = build_study_payload(res, rates, verification_sample_size=len(sampled))
    assert payload["schema_version"] == 1
    assert payload["provenance"]["precision_status"] == "unmeasured_pending_owner_review"
    assert payload["provenance"]["verification_sample_size"] == 2
    assert len(payload["cases"]) == 2
    assert format_parsed_size(100.0, "g") == "100 g"
    assert format_parsed_size(150.25, "g") == "150.25 g"


def test_unconfirmed_new_barcode_candidate_scanner() -> None:
    recs = [
        FdcRecord(
            fdc_id=10,
            gtin_normalized="111001",
            brand_owner="ACME SNACKS INC",
            brand_name="ACME",
            branded_food_category="Yogurt",
            package_weight="6 oz/170 g",
            modified_date="2021-05-01",
            available_date="",
            description="STRAWBERRY GREEK YOGURT CUP",
        ),
        FdcRecord(
            fdc_id=11,
            gtin_normalized="111002",
            brand_owner="ACME SNACKS INC",
            brand_name="ACME",
            branded_food_category="Yogurt",
            package_weight="5.3 oz/150 g",
            modified_date="2023-05-01",
            available_date="",
            description="STRAWBERRY GREEK YOGURT CUP",
        ),
    ]
    appendix = scan_new_barcode_candidates(
        recs,
        zip_sha256="a" * 64,
        target_categories={"Yogurt"},
        min_jaccard=0.5,
    )
    assert appendix["status"] == "unconfirmed_candidate_appendix"
    assert appendix["total_filtered_candidates"] == 1
    cand = appendix["candidates"][0]
    assert cand["status"] == "unconfirmed_candidate"
    assert cand["gtin_older"] == "111001"
    assert cand["gtin_newer"] == "111002"
    assert cand["change_pct"] == pytest.approx(-11.76, abs=0.01)


def test_republished_record_with_the_same_modified_date_is_not_an_update() -> None:
    records = [
        _make_record(1, "501", "100 g", "2021-06-01", pub_date="2021-07-01"),
        _make_record(2, "501", "90 g", "2021-06-01", pub_date="2022-01-01"),
        _make_record(3, "502", "100 g", "2021-06-01", pub_date="2021-07-01"),
        _make_record(4, "502", "100 g", "2021-06-01", pub_date="2022-01-01"),
        _make_record(5, "502", "90 g", "2022-06-01", pub_date="2022-07-01"),
    ]
    res = analyze_records(records)
    assert res.coverage.updated_pairs_total == 1
    assert res.coverage.republished_rows_collapsed == 2
    assert res.coverage.barcodes_with_2plus_revisions == 1
    assert [(ev.fdc_id_before, ev.fdc_id_after) for ev in res.primary_events] == [(4, 5)]


def _provider_pair(
    fid: int, gtin: str, after: str, year: int, source: str, brand: str
) -> list[FdcRecord]:
    return [
        replace(
            _make_record(fid, gtin, "100 g", "2020-06-01", brand_owner=brand),
            data_source=source,
        ),
        replace(
            _make_record(fid + 1, gtin, after, f"{year}-06-01", brand_owner=brand),
            data_source=source,
        ),
    ]


def test_results_are_split_by_data_provider() -> None:
    records: list[FdcRecord] = []
    for i in range(20):
        after = "90 g" if i < 10 else "110 g"
        records += _provider_pair(100 + 2 * i, f"6{i:03d}", after, 2021, "LI", f"A{i}")
    for i in range(20):
        after = "90 g" if i < 15 else "110 g"
        records += _provider_pair(200 + 2 * i, f"7{i:03d}", after, 2022, "LI", f"B{i}")
    for i in range(4):
        records += _provider_pair(300 + 2 * i, f"8{i:03d}", "110 g", 2022, "GDSN", f"C{i}")

    res = analyze_records(records)
    rates = compute_study_rates(res, replicates=200, seed=42)
    rows = {(row.source, row.label): row for row in rates.providers}

    assert rows[("LI", "2021")].reduction_share_pct == 50.0
    assert rows[("LI", "2022-2023")].reduction_share_pct == 75.0
    assert rows[("LI", "2022-2023")].updated_pairs == 20
    assert rows[("GDSN", "2022-2023")].is_suppressed is True
    assert rates.provider_rise is not None
    assert rates.provider_rise.source == "LI"
    assert rates.provider_rise.points == 25.0
    assert rates.provider_rise.ci_low < 25.0 < rates.provider_rise.ci_high
    assert rates.cross_source_events == 0

    payload = build_study_payload(res, rates)
    assert {row["source"] for row in payload["by_source"]} == {"LI", "GDSN"}
    assert payload["source_rise"]["points"] == 25.0


def test_filled_verification_sheet_is_never_overwritten(tmp_path: Path) -> None:
    res = analyze_records(
        [
            _make_record(1, "901", "100 g", "2021-01-01"),
            _make_record(2, "901", "90 g", "2022-01-01"),
        ]
    )
    path = tmp_path / "sheet.csv"
    write_verification_csv(res.primary_events, path)
    filled = path.read_text(encoding="utf-8").rstrip("\r\n") + "correct,checked\r\n"
    path.write_text(filled.replace(",,correct", ",correct"), encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        write_verification_csv(res.primary_events, path)
    assert path.read_bytes() == before


def test_quart_plus_fluid_ounces_is_one_compound_volume() -> None:
    for before, after in (("1 QT/1.8 FL OZ", "1 LTR"), ("3 Quart/5.4 fl oz", "101.4 fl oz/3 L")):
        assert compare_package_sizes(before, after).changed is False
    equivalent_forms = [value for value, _ in parse_all_sizes("1 qt/32 fl oz")]
    assert equivalent_forms == pytest.approx([946.353, 946.353], rel=1e-3)


def test_mixed_fraction_is_read_as_one_amount() -> None:
    assert [value for value, _ in parse_all_sizes("8 1/2 oz")] == pytest.approx([240.97], rel=1e-3)
    assert [value for value, _ in parse_all_sizes("1-1/2 lb")] == pytest.approx([680.39], rel=1e-3)
    result = compare_package_sizes("8 1/2 oz", "9 oz")
    assert result.direction == "enlargement"
    assert result.pct_change == pytest.approx(0.0588, rel=1e-2)

