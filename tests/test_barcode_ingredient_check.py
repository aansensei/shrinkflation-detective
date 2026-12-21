"""Ingredient agreement rules and the published experimental artifact."""

import json
from pathlib import Path

import pytest

from services.package_sizes.barcode_ingredient_check import (
    agreement,
    ingredient_match,
    ingredient_tokens,
    summarize,
)
from services.package_sizes.barcode_reference import SCORE_FIELDS

ROOT = Path(__file__).resolve().parents[1]


def test_ingredient_rules_ignore_case_punctuation_and_the_field_name() -> None:
    assert ingredient_tokens("INGREDIENTS: Oats, Salt.") == ("oats", "salt")
    assert ingredient_match("Ingredients: OATS, SALT", "oats; salt") == (True, True)
    # Reordering keeps the token set but is not the same list.
    assert ingredient_match("oats, salt", "salt, oats") == (False, True)
    assert ingredient_match("oats, salt", "rice, salt") == (False, False)
    assert ingredient_match("", "oats") is None


def test_agreement_reports_shares_and_distinct_owners() -> None:
    matches = {"a": (True, True), "b": (False, True), "c": (False, False)}
    result = agreement(["a", "b", "c"], matches, {"a": "x", "b": "x", "c": "y"}, 2)
    assert result == {"k": 2, "identical_pct": 50.0, "near_pct": 100.0, "owners": 1}
    with pytest.raises(ValueError):
        agreement([], matches, {}, 1)


def test_summary_ranks_by_each_score_and_excludes_missing_lists() -> None:
    pairs = [
        {"pair_id": "p1", "owner_key": "x", "fdc_id_older": 1, "fdc_id_newer": 2},
        {"pair_id": "p2", "owner_key": "y", "fdc_id_older": 3, "fdc_id_newer": 4},
        {"pair_id": "p3", "owner_key": "z", "fdc_id_older": 5, "fdc_id_newer": 6},
    ]
    scores = [
        {"pair_id": pid, **{field: value for field in SCORE_FIELDS}}
        for pid, value in (("p1", 0.1), ("p2", 0.9), ("p3", 1.0))
    ]
    result = summarize(pairs, scores, {1: "a", 2: "b", 3: "oats", 4: "oats"}, ks=(1, 2, 9))
    assert result["comparable_pairs"] == 2
    assert result["missing_ingredient_pairs"] == 1
    assert result["methods"]["jaccard"] == [
        {"k": 1, "identical_pct": 100.0, "near_pct": 100.0, "owners": 1},
        {"k": 2, "identical_pct": 50.0, "near_pct": 50.0, "owners": 2},
    ]


def test_published_check_matches_the_frozen_pair_manifest() -> None:
    check = json.loads(
        (ROOT / "apps/web/public/data/barcode-pair-check.json").read_text("utf-8")
    )
    manifest = json.loads(
        (ROOT / "services/package_sizes/barcode_pairs_manifest.json").read_text("utf-8")
    )
    assert check["zip_sha256"] == manifest["zip_sha256"]
    assert check["eligible_pairs"] == manifest["population_size"]
    assert check["comparable_pairs"] + check["missing_ingredient_pairs"] == check["eligible_pairs"]
    assert check["human_labelled_pairs"] == manifest["sample_size"]
    union = sum(row["origin"] != ["random_rest"] for row in manifest["sample"])
    assert check["labelled"]["random_pairs"] == manifest["sample_size"] - union
    assert check["labelled"]["top_k"] == manifest["top_per_method"]
    for rows in check["methods"].values():
        assert all(row["identical_pct"] > check["baseline"]["identical_pct"] for row in rows)
