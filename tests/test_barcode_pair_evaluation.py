"""Only in-memory synthetic labels exercise the evaluation contract."""

from __future__ import annotations

import copy
import csv
import json
from collections import Counter

import pytest

from services.package_sizes.barcode_pair_evaluation import (
    evaluate,
    grouped_folds,
    grouped_logistic_scores,
    label_summary,
    main,
    pair_features,
    precision_at_k,
    publish_labels,
    read_label_sheet,
    validated_labels,
)
from services.package_sizes.barcode_pair_sampling import (
    IMMUTABLE_COLUMNS,
    SHEET_COLUMNS,
    build_blind_manifest,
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


def fixture():
    table, scores = synthetic_tables()
    manifest = build_blind_manifest(table, scores)
    seen = Counter()
    rows = []
    for pair in manifest["sample"]:
        group = pair["owner_key"]
        label = ("same_product", "different_product", "unsure")[seen[group] % 3]
        seen[group] += 1
        rows.append({**{k: pair[k] for k in IMMUTABLE_COLUMNS}, "owner_label": label,
                     "owner_notes": ""})
    return manifest, rows


@pytest.mark.parametrize(
    "damage", ["missing", "duplicate", "edited", "foreign", "blank", "invalid"]
)
def test_label_validation_refuses_invalid_rows(damage):
    manifest, rows = fixture()
    sample, labels = validated_labels(rows, manifest)
    assert len(sample) == len(labels) == 150
    rows = copy.deepcopy(rows)
    if damage == "missing":
        rows.pop()
    elif damage == "duplicate":
        rows.append(rows[0])
    elif damage == "edited":
        rows[0]["raw_newer"] = "101 g"
    elif damage == "foreign":
        rows[0]["pair_id"] = "unknown"
    else:
        rows[0]["owner_label"] = "" if damage == "blank" else "guess"
    with pytest.raises(ValueError):
        validated_labels(rows, manifest)


def test_read_blank_sheet_never_scores(tmp_path):
    manifest, _ = fixture()
    path = tmp_path / "blank.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=SHEET_COLUMNS)
        writer.writeheader()
        for pair in manifest["sample"]:
            writer.writerow({**{k: pair[k] for k in IMMUTABLE_COLUMNS},
                             "owner_label": "", "owner_notes": ""})
    rows = read_label_sheet(path)
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["--manifest", str(manifest_path), "--sheet", str(path)])
    with pytest.raises(ValueError, match="Every label"):
        validated_labels(rows, manifest)
    path.write_text("pair_id,owner_label\n", encoding="utf-8")
    with pytest.raises(ValueError, match="columns"):
        read_label_sheet(path)


def test_precision_and_relative_recall_tie_breaks():
    result = precision_at_k(["b", "a", "c"], [0.9, 0.9, 0.1], [0, 1, 1], (1, 2, 5))
    assert result[0]["precision"] == 1
    assert result[0]["recall_relative_to_pool"] == 0.5
    assert result[1]["precision"] == 0.5
    assert result[2]["labelled_pairs"] == 3
    assert result[2]["recall_relative_to_pool"] == 1
    assert precision_at_k(["a"], [1], [0], (1,))[0]["recall_relative_to_pool"] is None


def test_grouped_ridge_and_both_unsure_scenarios():
    pytest.importorskip("numpy")
    pytest.importorskip("sklearn")
    manifest, rows = fixture()
    sample, labels = validated_labels(rows, manifest)
    binary = [int(label == "same_product") for label in labels]
    groups = [row["owner_key"] for row in sample]
    splits = grouped_folds(groups, binary)
    validation = []
    for train, test in splits:
        assert not {groups[i] for i in train} & {groups[i] for i in test}
        assert set(binary[i] for i in train) == set(binary[i] for i in test) == {0, 1}
        validation.extend(test)
    assert sorted(validation) == list(range(150))
    assert pair_features(sample[0])[3:5] == [0.1, 2.0]
    prediction, counts = grouped_logistic_scores(sample, binary)
    assert len(prediction) == 150 and all(0 <= p <= 1 for p in prediction)
    assert sum(fold["validation_pairs"] for fold in counts) == 150
    report = evaluate(rows, manifest)
    for scenario in report["scenarios"].values():
        assert scenario["ridge_logistic_oof"]["status"] == "evaluated"
        assert set(scenario["reference_methods"]) == {"jaccard", "tfidf_cosine", "svd_cosine"}
        assert scenario["reference_methods"]["jaccard"][-1]["labelled_pairs"] == 35
    assert report["scenarios"]["unsure_correct"]["reference_methods"]["jaccard"][0][
        "precision"
    ] >= report["scenarios"]["unsure_wrong"]["reference_methods"]["jaccard"][0]["precision"]


def test_single_class_fold_refuses_fit():
    pytest.importorskip("numpy")
    pytest.importorskip("sklearn")
    manifest, rows = fixture()
    sample = manifest["sample"]
    with pytest.raises(ValueError, match="lacks both classes"):
        grouped_logistic_scores(sample, [1] * len(sample))
    for row in rows:
        row["owner_label"] = "same_product"
    report = evaluate(rows, manifest)
    assert report["scenarios"]["unsure_wrong"]["ridge_logistic_oof"]["status"] == "blocked"
    assert report["scenarios"]["unsure_wrong"]["reference_methods"]["jaccard"][0]["precision"] == 1


def test_published_labels_are_aggregate_counts_only(tmp_path):
    manifest, rows = fixture()
    summary = label_summary(rows, manifest)
    label_of = {row["pair_id"]: row["owner_label"] for row in rows}
    top = sorted(manifest["sample"], key=lambda r: (-r["scores"]["jaccard"], r["pair_id"]))[:35]
    assert summary["top_k"] == 35
    assert summary["methods"]["jaccard"] == {
        "same": sum(label_of[r["pair_id"]] == "same_product" for r in top),
        "unsure": sum(label_of[r["pair_id"]] == "unsure" for r in top),
    }
    assert summary["random_pairs"] == sum(
        r["origin"] == ["random_rest"] for r in manifest["sample"]
    )

    check = tmp_path / "check.json"
    check.write_text(json.dumps({"zip_sha256": "a" * 64, "human_labelled_pairs": 0}), "utf-8")
    publish_labels(rows, manifest, check)
    published = json.loads(check.read_text("utf-8"))
    assert published["human_labelled_pairs"] == 150
    assert published["labelled"] == summary
    assert not any(row["pair_id"] in check.read_text("utf-8") for row in rows)

    check.write_text(json.dumps({"zip_sha256": "b" * 64}), "utf-8")
    with pytest.raises(ValueError, match="archive"):
        publish_labels(rows, manifest, check)
