"""Evaluate complete blind labels against the frozen candidate pool."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from services.package_sizes.barcode_pair_sampling import IMMUTABLE_COLUMNS, MANIFEST, SHEET_COLUMNS
from services.package_sizes.barcode_reference import SCORE_FIELDS
from services.package_sizes.precision import _write_text_atomic

LABELS = {"same_product", "different_product", "unsure"}
KS = (10, 20, 35)
FOLDS = 5


def read_label_sheet(path: Path) -> list[dict[str, str]]:
    """Read the exact sheet schema without printing notes or row contents."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != SHEET_COLUMNS:
            raise ValueError("Sheet columns differ from the frozen contract")
        rows = list(reader)
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError("Malformed label sheet")
    return rows


def validated_labels(
    rows: list[dict[str, str]], manifest: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Require every frozen ID, exact metadata, and one allowed human label per row."""
    sample = manifest["sample"]
    expected = {row["pair_id"]: row for row in sample}
    actual = {row.get("pair_id"): row for row in rows}
    if (
        manifest["schema_version"] != 1
        or len(expected) != manifest["sample_size"] or len(sample) != len(expected)
        or len(actual) != len(rows) or actual.keys() != expected.keys()
    ):
        raise ValueError("Missing, duplicate or foreign frozen pair IDs")
    labels = []
    for frozen in sample:
        row = actual[frozen["pair_id"]]
        if any(row.get(key) != frozen[key] for key in IMMUTABLE_COLUMNS):
            raise ValueError("Immutable sheet metadata differs from the manifest")
        label = row.get("owner_label", "").strip()
        if label not in LABELS:
            raise ValueError("Every label must be same_product, different_product or unsure")
        labels.append(label)
    return sample, labels


def precision_at_k(
    pair_ids: list[str], scores: list[float], labels: list[int], ks: tuple[int, ...] = KS
) -> list[dict[str, Any]]:
    """Report precision and pooled-sample recall using deterministic score ties."""
    if not (len(pair_ids) == len(scores) == len(labels)) or not pair_ids:
        raise ValueError("Ranking inputs must cover the same nonempty sample")
    if len(set(pair_ids)) != len(pair_ids) or set(labels) - {0, 1} or any(k < 1 for k in ks):
        raise ValueError("Invalid ranking IDs, labels or cutoff")
    order = sorted(range(len(pair_ids)), key=lambda i: (-scores[i], pair_ids[i]))
    positives = sum(labels)
    result = []
    for k in ks:
        selected = order[:k]
        hits = sum(labels[i] for i in selected)
        result.append({
            "k": k, "labelled_pairs": len(selected), "positive_pairs": hits,
            "precision": hits / len(selected),
            "pooled_positive_pairs": positives,
            "recall_relative_to_pool": hits / positives if positives else None,
        })
    return result


def pair_features(row: dict[str, Any]) -> list[float]:
    """Use only frozen text similarity, size change, date gap and title length ratio."""
    lengths = [len(row[f"description_{side}"]) for side in ("older", "newer")]
    date_gap = int(row["modified_date_newer"][:4]) - int(row["modified_date_older"][:4])
    return [
        *(float(row["scores"][key]) for key in SCORE_FIELDS),
        -float(row["change_pct"]) / 100,
        float(date_gap),
        min(lengths) / max(lengths),
    ]


def grouped_folds(
    groups: list[str], labels: list[int], *, folds: int = FOLDS
) -> list[tuple[list[int], list[int]]]:
    """Freeze owner-disjoint splits and reject any train or validation single-class fold."""
    from sklearn.model_selection import GroupKFold

    if len(groups) != len(labels) or len(set(groups)) < folds or folds < 2:
        raise ValueError("Insufficient owner groups for grouped evaluation")
    splits = []
    for train, validation in GroupKFold(n_splits=folds).split(groups, labels, groups=groups):
        a, b = train.tolist(), validation.tolist()
        if set(labels[i] for i in a) != {0, 1} or set(labels[i] for i in b) != {0, 1}:
            raise ValueError("An owner-grouped fold lacks both classes")
        if {groups[i] for i in a} & {groups[i] for i in b}:
            raise ValueError("Owner leakage across a fold")
        splits.append((a, b))
    return splits


def grouped_logistic_scores(
    sample: list[dict[str, Any]], labels: list[int], *, folds: int = FOLDS
) -> tuple[list[float], list[dict[str, int]]]:
    """Fit standardization and L2 logistic regression inside each training fold only."""
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    groups = [row["owner_key"] for row in sample]
    splits = grouped_folds(groups, labels, folds=folds)
    features = np.asarray([pair_features(row) for row in sample], dtype=float)
    y = np.asarray(labels)
    predictions = np.full(len(labels), np.nan)
    counts = []
    for train, validation in splits:
        model = make_pipeline(
            StandardScaler(),
            LogisticRegression(C=1.0, solver="lbfgs", max_iter=1000, random_state=42),
        )
        model.fit(features[train], y[train])
        predictions[validation] = model.predict_proba(features[validation])[:, 1]
        counts.append({
            "train_pairs": len(train), "validation_pairs": len(validation),
            "train_owners": len({groups[i] for i in train}),
            "validation_owners": len({groups[i] for i in validation}),
        })
    if not np.isfinite(predictions).all():
        raise ValueError("Incomplete out-of-fold ranking")
    return predictions.tolist(), counts


def evaluate(
    rows: list[dict[str, str]], manifest: dict[str, Any], *, ks: tuple[int, ...] = KS,
    folds: int = FOLDS,
) -> dict[str, Any]:
    """Evaluate both unsure treatments without extrapolating recall or training a final model."""
    sample, labels = validated_labels(rows, manifest)
    ids = [row["pair_id"] for row in sample]
    outcomes: dict[str, Any] = {}
    for unsure_correct in (False, True):
        binary = [int(label == "same_product" or (label == "unsure" and unsure_correct))
                  for label in labels]
        methods = {
            key: precision_at_k(ids, [row["scores"][key] for row in sample], binary, ks)
            for key in SCORE_FIELDS
        }
        ridge: dict[str, Any]
        try:
            oof, counts = grouped_logistic_scores(sample, binary, folds=folds)
        except ValueError as error:
            ridge = {"status": "blocked", "reason": str(error)}
        else:
            ridge = {
                "status": "evaluated", "folds": counts,
                "metrics": precision_at_k(ids, oof, binary, ks),
            }
        outcomes["unsure_correct" if unsure_correct else "unsure_wrong"] = {
            "reference_methods": methods, "ridge_logistic_oof": ridge,
        }
    return {
        "sample_size": len(sample), "label_counts": dict(Counter(labels)),
        "scope": (
            "Reference ranking and out-of-fold logistic ranking on the frozen pooled sample. "
            "Recall is relative to the pooled sample only. Scores are not calibrated probabilities."
        ),
        "ridge_configuration": {
            "regularization": "L2", "C": 1.0, "solver": "lbfgs", "max_iter": 1000,
            "random_state": 42, "n_splits": folds, "group": "normalized brand owner",
            "scaling": "training fold StandardScaler",
        },
        "scenarios": outcomes,
    }


def label_summary(rows: list[dict[str, str]], manifest: dict[str, Any]) -> dict[str, Any]:
    """Count labels per ranking top list and in the random draw, without row identities."""
    sample, labels = validated_labels(rows, manifest)
    label_of = {row["pair_id"]: label for row, label in zip(sample, labels, strict=True)}
    # The sample holds each method's whole top list, so these are top k of the full pair table.
    k = manifest["top_per_method"]
    methods = {}
    for key in SCORE_FIELDS:
        top = sorted(sample, key=lambda row: (-row["scores"][key], row["pair_id"]))[:k]
        counts = Counter(label_of[row["pair_id"]] for row in top)
        methods[key] = {"same": counts["same_product"], "unsure": counts["unsure"]}
    drawn = [label_of[row["pair_id"]] for row in sample if row["origin"] == ["random_rest"]]
    return {
        "top_k": k, "methods": methods, "random_pairs": len(drawn),
        "random_same": drawn.count("same_product"), "random_unsure": drawn.count("unsure"),
    }


def publish_labels(
    rows: list[dict[str, str]], manifest: dict[str, Any], check_path: Path
) -> dict[str, Any]:
    """Add the aggregate review counts to the public pair check of the same archive."""
    check = json.loads(check_path.read_text("utf-8"))
    if check.get("zip_sha256") != manifest["zip_sha256"]:
        raise ValueError("Public check and manifest come from a different archive")
    check["labelled"] = label_summary(rows, manifest)
    check["human_labelled_pairs"] = manifest["sample_size"]
    _write_text_atomic(check_path, json.dumps(check, indent=2) + "\n")
    return check


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--sheet", type=Path, required=True)
    parser.add_argument("--publish", type=Path, help="public pair check to add review counts to")
    args = parser.parse_args(argv)
    try:
        manifest = json.loads(args.manifest.read_text("utf-8"))
        rows = read_label_sheet(args.sheet)
        result = evaluate(rows, manifest)
        if args.publish:
            publish_labels(rows, manifest, args.publish)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
