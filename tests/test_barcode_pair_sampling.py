"""Synthetic candidate pools test manifest freezing without recording any labels."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from services.package_sizes.barcode_pair_sampling import (
    IMMUTABLE_COLUMNS,
    SHEET_COLUMNS,
    build_blind_manifest,
    main,
    reserve_sheet_path,
)


def synthetic_tables(n=180):
    pairs = []
    scores = []
    for i in range(n):
        ident = f"fictional-{i:03}"
        pairs.append({
            "pair_id": ident, "description_older": "Fictional vanilla snack",
            "description_newer": f"Fictional snack {i}", "raw_older": "100 g", "raw_newer": "90 g",
            "modified_date_older": "2021-01-01", "modified_date_newer": "2023-01-01",
            "fdc_url_older": f"https://example.invalid/{i}/a",
            "fdc_url_newer": f"https://example.invalid/{i}/b",
            "gtin_older": f"fictional-{i}-a", "gtin_newer": f"fictional-{i}-b",
            "owner_key": f"FICTIONAL OWNER {i % 18}", "category": "Fictional",
            "unit": "g", "change_pct": -10.0,
        })
        scores.append({
            "pair_id": ident, "jaccard": i / n, "tfidf_cosine": 1 - i / n,
            "svd_cosine": (i % 17) / 17,
        })
    return {"zip_sha256": "a" * 64, "pairs": pairs}, {"zip_sha256": "a" * 64, "scores": scores}


def test_pool_includes_top_lists_and_random_remainder():
    table, reference = synthetic_tables()
    manifest = build_blind_manifest(table, reference)
    assert manifest == build_blind_manifest(table, reference)
    assert manifest["sample_size"] == 150
    records = {row["pair_id"]: row for row in manifest["sample"]}
    assert len(records) == 150
    assert list(records) != sorted(records)
    for key in ("jaccard", "tfidf_cosine", "svd_cosine"):
        top = sorted(reference["scores"], key=lambda row: (-row[key], row["pair_id"]))[:35]
        for row in top:
            assert f"top_{key}" in records[row["pair_id"]]["origin"]
    assert any(row["origin"] == ["random_rest"] for row in records.values())
    assert not any("owner_label" in row or "owner_notes" in row for row in records.values())
    with pytest.raises(ValueError, match="provenance"):
        build_blind_manifest(table, {**reference, "zip_sha256": "b" * 64})


def test_cli_blank_sheet_and_path_guards(tmp_path, capsys):
    table, reference = synthetic_tables()
    pairs, scores, manifest, sheet = [
        tmp_path / name for name in ("pairs.json", "scores.json", "manifest.json", "sheet.csv")
    ]
    pairs.write_text(json.dumps(table), encoding="utf-8")
    scores.write_text(json.dumps(reference), encoding="utf-8")
    args = [
        "--pairs", str(pairs), "--scores", str(scores), "--manifest", str(manifest),
        "--sheet", str(sheet),
    ]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["sample_size"] == 150
    frozen = json.loads(manifest.read_text("utf-8"))
    with sheet.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert tuple(reader.fieldnames) == SHEET_COLUMNS
        rows = list(reader)
    assert all(not row["owner_label"] and not row["owner_notes"] for row in rows)
    assert [{key: row[key] for key in IMMUTABLE_COLUMNS} for row in rows] == [
        {key: row[key] for key in IMMUTABLE_COLUMNS} for row in frozen["sample"]
    ]
    with pytest.raises(SystemExit):
        main(args)
    with pytest.raises(ValueError, match="outside"):
        reserve_sheet_path(Path("blank.csv"))
    outside = tmp_path / "another_repository"
    (outside / ".git").mkdir(parents=True)
    with pytest.raises(ValueError, match="outside"):
        reserve_sheet_path(outside / "sheet.csv")
