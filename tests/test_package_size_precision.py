"""Synthetic grading sheets only; no owner verdict is used by this suite."""

from __future__ import annotations

import copy
import csv
import json
from math import comb
from pathlib import Path

import pytest

from services.package_sizes.events import FdcRecord, analyze_records
from services.package_sizes.precision import (
    DEFAULT_MANIFEST,
    build_precision_manifest,
    export_blank_verification_sheet,
    finite_population_interval,
    main,
    read_sheet,
    score_precision,
)
from services.package_sizes.verification import VERIFICATION_COLUMNS, write_verification_csv


def fixture(tmp_path):
    records = []
    for i in range(12):
        records += [
            FdcRecord(2 * i, str(i), "Fictional", "", "Snack", "100 g", "2020-01-01", ""),
            FdcRecord(
                2 * i + 1,
                str(i),
                "Fictional",
                "",
                "Snack",
                "90 g" if i < 10 else "110 g",
                "2022-01-01",
                "",
            ),
        ]
    result = analyze_records(records)
    path = tmp_path / "synthetic.csv"
    write_verification_csv(result.primary_events, path, sample_size=4)
    rows = read_sheet(path)
    manifest = build_precision_manifest(result.primary_events, rows, zip_sha256="a" * 64)
    for row in rows:
        row["owner_verdict"] = "real" if row["direction"] == "reduction" else "false"
    return rows, manifest, result.primary_events


def test_precision_uses_population_weights_and_non_degenerate_bounds(tmp_path):
    rows, manifest, _ = fixture(tmp_path)
    result = score_precision(rows, manifest)
    weighted = result["scenarios"]["unsure_wrong"]
    assert weighted["precision_pct"] == pytest.approx(100 * 10 / 12, abs=0.0001)
    assert weighted["precision_pct"] != 100 * 2 / 4
    assert weighted["ci_low"] < weighted["precision_pct"] <= weighted["ci_high"]
    for row in rows:
        row["owner_verdict"] = "unsure"
    result = score_precision(rows, manifest)
    assert result["scenarios"]["unsure_wrong"]["precision_pct"] == 0
    assert result["scenarios"]["unsure_correct"]["precision_pct"] == 100
    assert result["scenarios"]["unsure_correct"]["ci_low"] < 100
    assert result["scenarios"]["unsure_wrong"]["ci_high"] > 0


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "duplicate",
        "foreign",
        "blank",
        "invalid",
        "stratum",
        "quantity",
        "raw",
        "population",
    ],
)
def test_precision_rejects_incomplete_or_mismatched_sheets(tmp_path, damage):
    rows, manifest, _ = fixture(tmp_path)
    if damage == "missing":
        rows.pop()
    elif damage == "duplicate":
        rows.append(copy.deepcopy(rows[0]))
    elif damage == "foreign":
        rows[0]["event_id"] = "unknown"
    elif damage in ("blank", "invalid"):
        rows[0]["owner_verdict"] = "" if damage == "blank" else "correct"
    elif damage == "stratum":
        rows[0]["stratum"] = "wrong"
    elif damage == "quantity":
        rows[0]["parsed_after"] = "89.0000"
    elif damage == "raw":
        rows[0]["package_weight_before"] = "99 g"
    else:
        manifest["population_size"] += 1
    with pytest.raises(ValueError):
        score_precision(rows, manifest)


def test_manifest_drops_annotations_and_rejects_stale_sample_values(tmp_path):
    rows, _, events = fixture(tmp_path)
    rows[0]["owner_notes"] = "Synthetic private note"
    manifest = build_precision_manifest(events, rows, zip_sha256="a" * 64)
    assert "owner_notes" not in json.dumps(manifest)
    assert "owner_verdict" not in json.dumps(manifest)
    rows[0]["parsed_after"] = "101.0000"
    with pytest.raises(ValueError):
        build_precision_manifest(events, rows, zip_sha256="a" * 64)


def test_hypergeometric_census_and_exact_small_population_coverage():
    assert finite_population_interval(3, 5, 5, tail_alpha=0.025) == (3, 3)
    for population in range(2, 12):
        for n in range(1, population + 1):
            for k in range(population + 1):
                excluded_probability = 0.0
                for x in range(max(0, n - population + k), min(k, n) + 1):
                    lo, hi = finite_population_interval(x, n, population, tail_alpha=0.025)
                    if not lo <= k <= hi:
                        excluded_probability += (
                            comb(k, x) * comb(population - k, n - x) / (comb(population, n))
                        )
                assert excluded_probability <= 0.05 + 1e-12
    with pytest.raises(ValueError):
        finite_population_interval(2, 1, 3, tail_alpha=0.025)


def test_precision_csv_command_and_schema_errors(tmp_path, capsys):
    rows, manifest, _ = fixture(tmp_path)
    sheet = tmp_path / "graded.csv"
    with sheet.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=VERIFICATION_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    frozen = tmp_path / "manifest.json"
    frozen.write_text(json.dumps(manifest), encoding="utf-8")
    assert main(["--sheet", str(sheet), "--manifest", str(frozen)]) == 0
    assert json.loads(capsys.readouterr().out)["sample_size"] == 4
    report_out = tmp_path / "score.json"
    code = main(
        ["--sheet", str(sheet), "--manifest", str(frozen), "--output", str(report_out)]
    )
    assert code == 0
    capsys.readouterr()
    assert json.loads(report_out.read_text("utf-8"))["sample_size"] == 4
    with pytest.raises(ValueError, match="tracked path"):
        export_blank_verification_sheet(Path("docs/blank_sheet.csv"), manifest_path=frozen)
    sheet.write_text("event_id,owner_verdict\na,real\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_sheet(sheet)


def test_export_blank_sheet_preserves_60_row_manifest_and_refuses_clobber(tmp_path, capsys):
    blank_copy = tmp_path / "verification_copy.csv"
    assert main(["--export-blank-sheet", str(blank_copy)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["exported_rows"] == 60
    rows = read_sheet(blank_copy)
    assert len(rows) == 60
    assert all(row["owner_verdict"] == "" and row["owner_notes"] == "" for row in rows)
    manifest = json.loads(DEFAULT_MANIFEST.read_text("utf-8"))
    with pytest.raises(ValueError, match="real, false or unsure"):
        score_precision(rows, manifest)
    with pytest.raises(ValueError, match="Refusing to overwrite"):
        export_blank_verification_sheet(blank_copy)
    for row in rows:
        row["owner_verdict"] = "real"
    scored = score_precision(rows, manifest)
    assert scored["sample_size"] == 60
    assert scored["verdict_counts"] == {"real": 60}


def test_precision_publication_replays_synthetic_sheet_and_updates_readme(tmp_path):
    from services.package_sizes.publish_precision import publish_precision

    rows, manifest, _ = fixture(tmp_path)
    rows[0]["owner_verdict"] = "unsure"
    rows[0]["owner_notes"] = "Fictional fixture private annotation"
    sheet = tmp_path / "fixture-sheet.csv"
    manifest_path = tmp_path / "fixture-manifest.json"
    score_path = tmp_path / "fixture-score.json"
    output = tmp_path / "fixture-public.json"
    readme = tmp_path / "fixture-README.md"
    original = (
        "<!-- precision-summary -->Precision unmeasured.<!-- /precision-summary -->\n"
        "<!-- precision-study -->Precision unmeasured.<!-- /precision-study -->\n"
    )
    readme.write_text(original, encoding="utf-8")
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    def write_sheet():
        with sheet.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=VERIFICATION_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)

    write_sheet()
    score = score_precision(rows, manifest)
    score_path.write_text(json.dumps(score), encoding="utf-8")

    def publish():
        return publish_precision(
            score_path, sheet, manifest_path=manifest_path, output=output, readme=readme,
        )

    for damage in ("manifest_sha256", "sample_size", "strata", "interval"):
        invalid = copy.deepcopy(score)
        if damage == "manifest_sha256":
            invalid[damage] = "0" * 64
        elif damage == "sample_size":
            invalid[damage] += 1
        elif damage == "strata":
            invalid["scenarios"]["unsure_wrong"]["strata"][0]["sample"] += 1
        else:
            invalid["scenarios"]["unsure_correct"]["ci_high"] = -1
        score_path.write_text(json.dumps(invalid), encoding="utf-8")
        with pytest.raises(ValueError, match="Score does not match"):
            publish()
        assert not output.exists()
        assert readme.read_text("utf-8") == original
    score_path.write_text(json.dumps(score), encoding="utf-8")
    row = rows.pop()
    write_sheet()
    with pytest.raises(ValueError, match="sample IDs"):
        publish()
    rows.append(row)
    original_value = rows[0]["parsed_before"]
    rows[0]["parsed_before"] = "999"
    write_sheet()
    with pytest.raises(ValueError, match="metadata differs"):
        publish()
    rows[0]["parsed_before"] = original_value
    write_sheet()
    artifact = publish()
    assert artifact == json.loads(output.read_text("utf-8"))
    for scenario in artifact["scenarios"].values():
        assert 0 <= scenario["ci_low"] <= scenario["precision_pct"] <= scenario["ci_high"] <= 100
    assert "unsure as wrong" in readme.read_text("utf-8")
    assert "unsure as correct" in readme.read_text("utf-8")
    assert "unmeasured" not in readme.read_text("utf-8")
    assert "Fictional fixture private annotation" not in output.read_text("utf-8")
    assert "event_id" not in output.read_text("utf-8")
    assert publish() == artifact


def test_publish_cli_dry_run_on_isolated_fixture(tmp_path, monkeypatch, capsys):
    import sys

    from services.package_sizes import publish_precision as publication

    _, manifest, _ = fixture(tmp_path)
    manifest_path = tmp_path / "fixture-manifest.json"
    sheet = tmp_path / "fixture-blank.csv"
    score = tmp_path / "fixture-score.json"
    output = tmp_path / "fixture-aggregate.json"
    readme = tmp_path / "fixture-readme.md"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    readme.write_text(
        "<!-- precision-summary -->Unmeasured.<!-- /precision-summary -->\n"
        "<!-- precision-study -->Unmeasured.<!-- /precision-study -->\n", encoding="utf-8",
    )
    assert main(["--export-blank-sheet", str(sheet), "--manifest", str(manifest_path)]) == 0
    rows = read_sheet(sheet)
    assert all(not row["owner_verdict"] for row in rows)
    for row in rows:
        row["owner_verdict"] = "unsure"
    with sheet.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=VERIFICATION_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    assert main(["--sheet", str(sheet), "--output", str(score),
                 "--manifest", str(manifest_path)]) == 0
    monkeypatch.setattr(publication, "DEFAULT_MANIFEST", manifest_path)
    monkeypatch.setattr(publication, "PUBLIC_PRECISION", output)
    monkeypatch.setattr(publication, "README", readme)
    monkeypatch.setattr(sys, "argv", [
        "publish_precision", "--sheet", str(sheet), "--score", str(score),
    ])
    assert publication.main() == 0
    capsys.readouterr()
    assert json.loads(output.read_text("utf-8"))["sample_size"] == len(rows)
    assert "Unmeasured" not in readme.read_text("utf-8")
