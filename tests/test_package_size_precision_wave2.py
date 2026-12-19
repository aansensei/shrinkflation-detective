"""Wave 2 design tests use fictional events and no completed owner sheet."""

from __future__ import annotations

import copy
import json
from collections import Counter
from pathlib import Path

import pytest

from services.package_sizes import precision_wave2 as wave2
from services.package_sizes.events import FdcRecord, analyze_records
from services.package_sizes.precision import (
    DEFAULT_MANIFEST,
    build_precision_manifest,
    read_sheet,
    score_precision,
)
from services.package_sizes.storage import save_events_to_sqlite
from services.package_sizes.verification import build_verification_sample, verification_row


def fixture(tmp_path):
    records = []
    for i in range(24):
        records += [
            FdcRecord(2 * i, str(i + 1), "Fictional", "", "Snack", "100 g", "2020-01-01", ""),
            FdcRecord(
                2 * i + 1, str(i + 1), "Fictional", "", "Snack",
                "90 g" if i < 18 else "110 g", "2022-01-01", "",
            ),
        ]
    result = analyze_records(records, zip_sha256="a" * 64)
    events = result.primary_events
    rows = [verification_row(k, ev) for k, ev in build_verification_sample(events, sample_size=4)]
    first = build_precision_manifest(events, rows, zip_sha256="a" * 64)
    db = tmp_path / "synthetic.sqlite3"
    save_events_to_sqlite(result, db)
    return events, first, db


def test_wave2_allocation_and_replay(tmp_path):
    events, first, db = fixture(tmp_path)
    assert wave2.load_retained_events(db, first) == events
    second = wave2.build_wave2(events, first, 12)
    assert second == wave2.build_wave2(events, first, 12)
    combined = wave2.combine_manifests(first, second)
    assert combined["sample_size"] == 12
    ids = [row["event_id"] for row in combined["sample"]]
    assert len(ids) == len(set(ids))
    assert Counter(row["stratum"] for row in combined["sample"]) == wave2.allocate_total(first, 12)
    assert all(not {"owner_notes", "owner_verdict"} & set(row) for row in combined["sample"])
    edited = copy.deepcopy(first)
    edited["sample"][0]["brand_name"] = "Different fictional name"
    with pytest.raises(ValueError, match="does not replay"):
        wave2.build_wave2(events, edited, 12)
    with pytest.raises(ValueError, match="population size"):
        wave2.load_retained_events(db, {**first, "zip_sha256": "b" * 64})


def test_freeze_cli_creates_only_blank_external_sheet(tmp_path, monkeypatch, capsys):
    _, first, db = fixture(tmp_path)
    monkeypatch.setattr(wave2, "RECOMMENDED_TOTAL", 12)
    first_path = tmp_path / "first.json"
    first_path.write_text(json.dumps(first), encoding="utf-8")
    frozen = tmp_path / "second.json"
    sheet = tmp_path / "blank.csv"
    args = [
        "--wave1-manifest", str(first_path), "--wave2-manifest", str(frozen),
        "generate", "--sqlite", str(db), "--sheet", str(sheet),
    ]
    assert wave2.main(args) == 0
    assert json.loads(capsys.readouterr().out) == {"exported_rows": 8, "total": 12}
    rows = read_sheet(sheet)
    assert len(rows) == 8
    assert all(not row["owner_verdict"] and not row["owner_notes"] for row in rows)
    assert json.loads(frozen.read_text("utf-8"))["sample_size"] == len(rows)
    with pytest.raises(SystemExit):
        wave2.main(args)
    with pytest.raises(ValueError, match="outside the repository"):
        wave2.require_external_sheet(Path("blank.csv"))
    other_repo = tmp_path / "other"
    (other_repo / ".git").mkdir(parents=True)
    with pytest.raises(ValueError, match="outside the repository"):
        wave2.require_external_sheet(other_repo / "blank.csv")


@pytest.mark.parametrize("damage", ["missing", "duplicate", "edited", "swapped", "manifest"])
def test_combined_scoring_validates_each_wave(tmp_path, damage):
    events, first, _ = fixture(tmp_path)
    second = wave2.build_wave2(events, first, 12)
    a = [{**row, "owner_verdict": "real", "owner_notes": ""} for row in first["sample"]]
    b = [{**row, "owner_verdict": "unsure", "owner_notes": ""} for row in second["sample"]]
    result = wave2.score_combined(a, b, first, second)
    assert result == score_precision(a + b, wave2.combine_manifests(first, second))
    assert result["scenarios"]["unsure_correct"]["precision_pct"] == 100
    if damage == "missing":
        b.pop()
    elif damage == "duplicate":
        b.append(b[0])
    elif damage == "edited":
        b[0]["description_before"] = "Edited"
    elif damage == "swapped":
        a[0], b[0] = b[0], a[0]
    else:
        second["wave1_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        wave2.score_combined(a, b, first, second)


def test_frozen_wave1_public_aggregate_regression_and_planning():
    manifest = json.loads(DEFAULT_MANIFEST.read_text("utf-8"))
    published = json.loads(
        Path("apps/web/public/data/package-size-precision.json").read_text("utf-8")
    )
    # Arbitrary synthetic aggregate counts compatible with the public numbers, not owner labels.
    wrong = (4, 6, 0, 1, 6, 5, 3, 4, 3, 6)
    correct = (5, 6, 4, 6, 6, 6, 5, 6, 6, 6)
    rows = []
    for key, lo, hi in zip(sorted(manifest["stratum_populations"]), wrong, correct, strict=True):
        bucket = [row for row in manifest["sample"] if row["stratum"] == key]
        for i, row in enumerate(bucket):
            verdict = "real" if i < lo else "unsure" if i < hi else "false"
            rows.append({**row, "owner_verdict": verdict, "owner_notes": ""})
    score = score_precision(rows, manifest)
    for scenario, expected in published["scenarios"].items():
        assert {key: score["scenarios"][scenario][key] for key in expected} == expected
    assert score["manifest_sha256"] == published["manifest_sha256"]
    expected_widths = [
        (45.90, 41.03, 30.74),
        (36.16, 31.99, 23.09),
        (30.46, 26.15, 18.78),
    ]
    for target, widths in zip((120, 180, 240), expected_widths, strict=True):
        actual = [round(wave2.planning_width(manifest, target, p), 2) for p in (.75, .85, .95)]
        assert actual == list(widths)
