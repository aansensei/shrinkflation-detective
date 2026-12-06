"""Tests for M1/M2 product-matching cohort extraction, labeling, splits, and experiment."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from services.ml.matching.baseline import generate_baseline_candidates
from services.ml.matching.cohort import COHORT_ID, extract_us_beverages_cohort
from services.ml.matching.experiment import (
    FEATURE_NAMES,
    _route_queue_item,
    cluster_bootstrap_precision_lcb,
    compute_average_precision,
    compute_brier_and_log_loss,
    compute_precision_at_k,
    extract_pair_features,
    run_matching_experiment,
)
from services.ml.matching.labeling import (
    PilotSplit,
    build_group_disjoint_splits,
    load_labeled_pairs,
    summarize_labels,
    verify_split_integrity,
)
from services.ml.matching.schema import CohortProduct, LabeledPair

_FAKE_SHA = "a" * 64


def _make_product(
    pid: int,
    *,
    code: str | None = None,
    name: str = "Sparkling Water Lime",
    brand: str = "Crisp Spring",
    norm_brand: str = "crispspring",
    family_id: str = "fam-1",
    qty_raw: str | None = "355 ml",
    norm_qty: float | None = 355.0,
    base_unit: str | None = "ml",
) -> CohortProduct:
    return CohortProduct(
        product_id=pid,
        code=code or f"0012345{pid:06d}",
        product_name=name,
        brands=brand,
        normalized_brand=norm_brand,
        family_id=family_id,
        categories_tags=("en:beverages", "en:waters"),
        quantity_raw=qty_raw,
        normalized_quantity=norm_qty,
        base_unit=base_unit,  # type: ignore[arg-type]
        us_price_count=2,
        snapshot_sha256=_FAKE_SHA,
    )


def _make_labeled_pair(
    left_id: int,
    right_id: int,
    *,
    family_id: str = "fam-1",
    label: str = "comparable_variant",
    is_comparable: bool | None = True,
    hard_negative_type: str | None = None,
    discovery_source: str = "brand_block",
) -> LabeledPair:
    return LabeledPair(
        pair_id=f"{left_id}::{right_id}",
        cohort=COHORT_ID,
        left_product_id=left_id,
        right_product_id=right_id,
        left_code=f"0012345{left_id:06d}",
        right_code=f"0012345{right_id:06d}",
        left_name="Test Drink 12 oz",
        right_name="Test Drink 16 oz",
        left_brand="TestBrand",
        right_brand="TestBrand",
        left_quantity="12 fl oz",
        right_quantity="16 fl oz",
        family_id=family_id,
        discovery_source=discovery_source,  # type: ignore[arg-type]
        label=label,  # type: ignore[arg-type]
        is_comparable=is_comparable,
        is_confirmed_successor=False,
        hard_negative_type=hard_negative_type,
        reviewer="test_reviewer",
        reviewed_at="2026-12-06T00:00:00Z",
        rationale="Synthetic fixture checking split and validation invariants.",
        source_snapshot_sha256=_FAKE_SHA,
    )


def test_labeled_pair_enforces_canonical_order_and_binary_mapping() -> None:
    with pytest.raises(ValidationError):
        _make_labeled_pair(20, 10)

    with pytest.raises(ValidationError):
        LabeledPair(
            pair_id="10::20",
            cohort=COHORT_ID,
            left_product_id=10,
            right_product_id=20,
            left_code="001",
            right_code="002",
            left_name="Drink A",
            right_name="Drink B",
            left_brand="Brand",
            right_brand="Brand",
            family_id="fam-1",
            discovery_source="brand_block",
            label="comparable_variant",
            is_comparable=True,
            is_confirmed_successor=True,
            reviewer="rev",
            reviewed_at="2026-12-06T00:00:00Z",
            rationale="Similarity cannot auto promote to confirmed successor.",
            source_snapshot_sha256=_FAKE_SHA,
        )

    unknown = _make_labeled_pair(10, 20, label="unknown", is_comparable=None)
    assert unknown.is_comparable is None


def test_group_disjoint_splits_prevent_product_and_family_leakage() -> None:
    # Two families share product 5 so union-find merges them into the same split.
    pairs = [
        _make_labeled_pair(1, 5, family_id="fam-a", label="comparable_variant", is_comparable=True),
        _make_labeled_pair(5, 9, family_id="fam-b", label="different_variant", is_comparable=False),
        _make_labeled_pair(
            11, 12, family_id="fam-c", label="comparable_variant", is_comparable=True
        ),
        _make_labeled_pair(
            13, 14, family_id="fam-d", label="different_variant", is_comparable=False
        ),
        _make_labeled_pair(
            15, 16, family_id="fam-e", label="comparable_variant", is_comparable=True
        ),
        _make_labeled_pair(
            17, 18, family_id="fam-f", label="different_variant", is_comparable=False
        ),
        _make_labeled_pair(19, 20, family_id="fam-g", label="unknown", is_comparable=None),
    ]
    split = build_group_disjoint_splits(pairs, seed=7)
    verify_split_integrity(split)
    assert len(split.unknown_excluded) == 1
    assert split.unknown_excluded[0].pair_id == "19::20"

    all_buckets = [split.train_tune, split.calibration, split.final_test]
    containing = [b for b in all_buckets if any(p.pair_id in {"1::5", "5::9"} for p in b)]
    assert len(containing) == 1
    assert any(p.pair_id == "1::5" for p in containing[0])
    assert any(p.pair_id == "5::9" for p in containing[0])

    # Manual tampered split linking the same family across train and test fails verification.
    bad_split = PilotSplit(
        train_tune=(pairs[0],),
        calibration=(pairs[2],),
        final_test=(pairs[1],),
        unknown_excluded=(),
    )
    with pytest.raises(ValueError, match="Shared"):
        verify_split_integrity(bad_split)


def test_tracked_pilot_labels_meet_m1_contract() -> None:
    labels_path = Path("services/ml/matching/pilot_labels.v1.jsonl")
    assert labels_path.exists()
    pairs = load_labeled_pairs(labels_path)
    summary = summarize_labels(pairs)

    assert int(summary["total_pairs"]) >= 200  # type: ignore[arg-type]
    assert int(summary["comparable_true"]) >= 60  # type: ignore[arg-type]
    assert int(summary["comparable_false"]) >= 100  # type: ignore[arg-type]
    assert int(summary["unknown_unresolved"]) >= 15  # type: ignore[arg-type]
    assert int(summary["confirmed_successor_count"]) == 0  # type: ignore[arg-type]

    split = build_group_disjoint_splits(pairs, seed=42)
    verify_split_integrity(split)
    assert len(split.train_tune) >= 80
    assert len(split.calibration) >= 35
    assert len(split.final_test) >= 50


def test_baseline_candidates_are_deterministic_and_canonical() -> None:
    p1 = _make_product(10, name="Crisp Lime Sparkler", code="0049000001011")
    p2 = _make_product(
        20, name="Crisp Lime Sparkler", code="0049000002025", qty_raw="500 ml", norm_qty=500.0
    )
    p3 = _make_product(30, name="Crisp Cherry Soda", code="0099999003039")

    cands, summary = generate_baseline_candidates([p3, p2, p1], min_score=0.0)
    assert summary.emitted_candidates >= 1
    assert summary.runtime_seconds >= 0.0
    pair_ids = [c.pair_id for c in cands]
    assert len(pair_ids) == len(set(pair_ids))
    assert "10::20" in pair_ids
    for c in cands:
        assert c.left_product_id < c.right_product_id


def test_feature_signals_and_abstention_routing() -> None:
    cola = _make_product(1, name="Cola Classic", norm_brand="cola", code="0012000111111")
    diet_cola = _make_product(2, name="Diet Cola Classic", norm_brand="cola", code="0012000111222")
    feats_diet = dict(zip(FEATURE_NAMES, extract_pair_features(cola, diet_cola), strict=True))
    assert feats_diet["dietary_conflict"] == 1.0

    mango = _make_product(3, name="Mango Seltzer", norm_brand="fizz", code="0055500111111")
    cherry = _make_product(4, name="Cherry Seltzer", norm_brand="fizz", code="0055500111222")
    feats_flav = dict(zip(FEATURE_NAMES, extract_pair_features(mango, cherry), strict=True))
    assert feats_flav["flavor_mismatch"] == 1.0

    # Generic same-brand title triggers abstention even at high score.
    generic_l = _make_product(
        5, name="Pepsi Cola", brand="Pepsi", norm_brand="pepsi", code="0012000504051"
    )
    generic_r = _make_product(
        6, name="Pepsi cola", brand="Pepsi", norm_brand="pepsi", code="0012000002304"
    )
    state_gen, reason_gen = _route_queue_item(0.96, 0.97, 0.70, generic_l, generic_r)
    assert state_gen == "abstain_unresolved"
    assert reason_gen == "generic_product_title_missing_variant_detail"

    # Distinct brand + distinct UPC prefix triggers abstention.
    other_brand = _make_product(
        7, name="Store Brand Cola", brand="Value", norm_brand="value", code="0088800999999"
    )
    state_brand, reason_brand = _route_queue_item(0.80, 0.80, 0.70, generic_l, other_brand)
    assert state_brand == "abstain_unresolved"
    assert reason_brand == "distinct_brands_without_upc_family_link"

    # Clean matching variant without conflicts routes to priority_review.
    clean_l = _make_product(
        8, name="Organic Unsweetened Soymilk Plain", norm_brand="westlife", code="0074873960150"
    )
    clean_r = _make_product(
        9, name="Organic Unsweetened Soymilk Plain", norm_brand="westlife", code="0074873970951"
    )
    state_ok, reason_ok = _route_queue_item(0.95, 0.97, 0.70, clean_l, clean_r)
    assert state_ok == "priority_review"
    assert reason_ok is None


def test_scoring_and_cluster_bootstrap_metrics() -> None:
    y_true = [1, 0, 1, 0]
    y_score = [0.9, 0.8, 0.7, 0.1]
    # Positives at ranks 1 (prec 1/1=1.0) and 3 (prec 2/3=0.6667) -> AP = 0.83333
    assert compute_average_precision(y_true, y_score) == pytest.approx(5.0 / 6.0, rel=1e-4)
    assert compute_precision_at_k(y_true, y_score, 2) == pytest.approx(0.5)
    brier, log_loss = compute_brier_and_log_loss([1, 0], [0.9, 0.1])
    assert brier == pytest.approx(0.01)
    assert log_loss == pytest.approx(-(0.9 * 0 + 1.0 * -0.1053605), abs=0.05)

    obs, lcb = cluster_bootstrap_precision_lcb(
        [1, 1, 1, 1, 0, 0],
        [True, True, True, True, True, True],
        ["fam-a", "fam-b", "fam-c", "fam-d", "fam-e", "fam-f"],
        seed=42,
    )
    assert obs == pytest.approx(4.0 / 6.0, abs=1e-4)
    assert lcb is not None
    assert 0.0 < lcb < obs


@pytest.mark.parametrize(
    ("truth", "flags", "families", "expected"),
    [
        ([1] * 19, [True] * 19, [str(i) for i in range(19)], 1.0),
        ([0, 0], [True, True], ["a", "b"], 0.0),
        ([1, 0], [True, True], ["a", "a"], 0.5),
        ([1, 0], [False, False], ["a", "b"], None),
    ],
)
def test_precision_bound_is_unavailable_without_resampling_support(
    truth: list[int], flags: list[bool], families: list[str], expected: float | None
) -> None:
    precision, bound = cluster_bootstrap_precision_lcb(truth, flags, families)
    assert precision == expected
    assert bound is None


def test_cohort_extraction_is_read_only_on_sqlite(tmp_path: Path) -> None:
    db_path = tmp_path / "mini_state.sqlite3"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE source_snapshots (
            kind TEXT,
            sha256 TEXT,
            metadata TEXT
        );
        CREATE TABLE current_records (
            kind TEXT,
            record_key TEXT,
            payload TEXT,
            snapshot TEXT,
            active INTEGER
        );
        """
    )
    snap_sha = "b" * 64
    conn.execute(
        "INSERT INTO source_snapshots VALUES (?, ?, ?)",
        ("products", snap_sha, '{"downloaded_at": "2026-12-02T00:00:00Z"}'),
    )
    rows = [
        ("locations", "100", '{"osm_address_country_code": "US"}', "s1", 1),
        ("prices", "1001", '{"product_id": 1, "location_id": 100, "date": "2026-11-01"}', "s1", 1),
        ("prices", "1002", '{"product_id": 2, "location_id": 100, "date": "2026-11-05"}', "s1", 1),
        ("prices", "1003", '{"product_id": 3, "location_id": 100, "date": "2026-11-06"}', "s1", 1),
        (
            "products",
            "1",
            '{"code": "0012000100001", "product_name": "Crisp Lime Fizz", "brands": "Crisp", '
            '"categories_tags": ["en:beverages"], "labels_tags": [], "quantity": "355 ml", '
            '"product_quantity": 355.0, "product_quantity_unit": "ml"}',
            snap_sha,
            1,
        ),
        (
            "products",
            "2",
            '{"code": "0012000100002", "product_name": "Crisp Lime Fizz", "brands": "Crisp", '
            '"categories_tags": ["en:beverages"], "labels_tags": [], "quantity": "500 ml", '
            '"product_quantity": 500.0, "product_quantity_unit": "ml"}',
            snap_sha,
            1,
        ),
        (
            "products",
            "3",
            '{"code": "0099900100003", "product_name": "Other Snack Chips", "brands": "Other", '
            '"categories_tags": ["en:snacks"], "labels_tags": [], "quantity": "200 g", '
            '"product_quantity": 200.0, "product_quantity_unit": "g"}',
            snap_sha,
            1,
        ),
    ]
    conn.executemany("INSERT INTO current_records VALUES (?, ?, ?, ?, ?)", rows)
    conn.commit()
    conn.close()

    before_sha = hashlib.sha256(db_path.read_bytes()).hexdigest()
    products, coverage = extract_us_beverages_cohort(
        db_path, as_of=datetime(2026, 12, 6, tzinfo=UTC)
    )
    after_sha = hashlib.sha256(db_path.read_bytes()).hexdigest()

    assert before_sha == after_sha
    assert coverage.cohort_products_named_branded == 2
    assert len(products) == 2
    assert {p.family_id for p in products} == {"fam-1"}


def test_real_experiment_end_to_end_when_cohort_and_sklearn_available() -> None:
    pytest.importorskip("sklearn")
    cohort_path = Path("data/open_prices/matching/us_beverages_cohort.jsonl")
    labels_path = Path("services/ml/matching/pilot_labels.v1.jsonl")
    if not cohort_path.exists():
        pytest.skip("Real cohort artifact not staged locally.")

    output = run_matching_experiment(
        cohort_path=cohort_path,
        labels_path=labels_path,
        as_of=datetime(2026, 12, 6, tzinfo=UTC),
    )
    report = output.report
    queue = output.queue_artifact

    assert report.gate_status == "shadow_only"
    assert report.model_test.average_precision > report.baseline_test.average_precision
    assert queue.is_experimental is True
    assert queue.is_synthetic is False
    assert any(item.decision_state == "abstain_unresolved" for item in queue.items)
    assert all(item.reviewed_label != "confirmed_successor" for item in queue.items)
