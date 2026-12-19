"""Synthetic USDA-shaped fixtures for bounded barcode enumeration."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

from services.package_sizes.barcode_pairs import build_pair_table, enumerate_pairs, main
from services.package_sizes.candidates import (
    candidate_blocks,
    load_candidate_records,
    scan_new_barcode_candidates,
)
from services.package_sizes.events import FdcRecord, compute_file_sha256


def records():
    older = FdcRecord(
        1, "101", "Fictional Snacks", "", "Yogurt", "100 g", "2021-01-01", "",
        description="VANILLA CULTURED YOGURT",
    )
    return [
        older, replace(older, fdc_id=2, gtin_normalized="102", package_weight="80 g",
                       modified_date="2022-01-01", description="FICTIONAL UNRELATED FOOD"),
        replace(older, fdc_id=3, gtin_normalized="103", package_weight="90 g",
                modified_date="2023-01-01"),
        replace(older, fdc_id=4, gtin_normalized="104", package_weight="70 g",
                modified_date="2023-01-01"),
        replace(older, fdc_id=5, package_weight="99 g", modified_date="2020-01-01"),
        replace(older, fdc_id=6, gtin_normalized="105", package_weight="200 ml",
                modified_date="2023-01-01"),
    ]


def test_all_eligible_pairs_and_legacy_appendix_contract():
    source = records()
    blocks = candidate_blocks(source, {"Yogurt"})
    assert len(blocks[("FICTIONAL SNACKS", "Yogurt")]) == 5
    pairs, stats = enumerate_pairs(source, {"Yogurt"})
    assert {(p.fdc_id_older, p.fdc_id_newer) for p in pairs} == {(1, 2), (1, 3), (2, 4)}
    assert stats["eligible_pairs"] == 3
    assert len({p.pair_id for p in pairs}) == 3
    assert enumerate_pairs(list(reversed(source)), {"Yogurt"}) == (pairs, stats)
    legacy = scan_new_barcode_candidates(source, zip_sha256="a" * 64, target_categories={"Yogurt"})
    assert legacy.pop("matching_runtime_seconds") >= 0
    assert legacy == {
        "status": "unconfirmed_candidate_appendix",
        "note": (
            "Bounded candidate scan across top reduction categories using "
            "services.ml.matching.baseline. Distinct barcodes may be coexisting sizes "
            "rather than confirmed replacements."
        ),
        "target_categories": ["Yogurt"],
        "scanned_products": 5,
        "scanned_brand_blocks": 1,
        "total_filtered_candidates": 1,
        "candidates": [{
            "status": "unconfirmed_candidate",
            "brand_owner": "Fictional Snacks", "category": "Yogurt",
            "gtin_older": "101", "gtin_newer": "103",
            "description_older": "VANILLA CULTURED YOGURT",
            "description_newer": "VANILLA CULTURED YOGURT",
            "modified_date_older": "2021-01-01", "modified_date_newer": "2023-01-01",
            "raw_older": "100 g", "raw_newer": "90 g",
            "parsed_older_display": "100 g", "parsed_newer_display": "90 g",
            "change_pct": -10.0, "title_jaccard": 1.0,
            "shared_shingles": ["cultured", "cultured yogurt", "vanilla",
                                "vanilla cultured", "yogurt"],
            "fdc_url_older": "https://fdc.nal.usda.gov/fdc-app.html#/food-details/1/nutrients",
            "fdc_url_newer": "https://fdc.nal.usda.gov/fdc-app.html#/food-details/3/nutrients",
        }],
    }


def test_bound_counts_date_comparisons_without_scoring():
    pairs, stats = enumerate_pairs(records(), {"Yogurt"}, block_limit=4)
    assert not pairs
    assert stats == {
        "blocks_examined": 0, "blocks_dropped": 1, "date_pairs_examined": 0,
        "date_pairs_dropped": 7, "eligible_pairs": 0,
    }


def test_archive_hash_and_cli(tmp_path: Path, capsys):
    archive = tmp_path / "synthetic.zip"
    branded = io.StringIO()
    fields = [
        "fdc_id", "gtin_upc", "brand_owner", "brand_name", "branded_food_category",
        "package_weight", "modified_date", "available_date", "market_country",
    ]
    writer = csv.DictWriter(branded, fieldnames=fields)
    writer.writeheader()
    foods = io.StringIO()
    food_writer = csv.DictWriter(foods, fieldnames=["fdc_id", "description", "publication_date"])
    food_writer.writeheader()
    for rec in records()[:2]:
        writer.writerow({
            "fdc_id": rec.fdc_id, "gtin_upc": rec.gtin_normalized,
            "brand_owner": rec.brand_owner, "brand_name": rec.brand_name,
            "branded_food_category": rec.branded_food_category,
            "package_weight": rec.package_weight, "modified_date": rec.modified_date,
            "available_date": rec.available_date, "market_country": "United States",
        })
        food_writer.writerow({
            "fdc_id": rec.fdc_id, "description": rec.description, "publication_date": "",
        })
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("synthetic/branded_food.csv", branded.getvalue())
        z.writestr("synthetic/food.csv", foods.getvalue())
    study = tmp_path / "study.json"
    categories = ["Yogurt", "Fictional A", "Fictional B", "Fictional C", "Fictional D"]
    payload = {
        "provenance": {"zip_sha256": "0" * 64},
        "unconfirmed_new_barcode_candidates": {"target_categories": categories},
    }
    study.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        build_pair_table(archive, study)
    payload["provenance"]["zip_sha256"] = compute_file_sha256(archive)
    study.write_text(json.dumps(payload), encoding="utf-8")
    assert load_candidate_records(archive, set(categories)) == records()[:2]
    out = tmp_path / "pairs.json"
    assert main(["--archive", str(archive), "--study", str(study), "--output", str(out)]) == 0
    assert json.loads(capsys.readouterr().out)["eligible_pairs"] == 1
    assert json.loads(out.read_text("utf-8"))["counts"]["eligible_pairs"] == 1
