"""Tests for bounded matching queue generation, provenance checks, and unavailability guards."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from services.ml.matching.captures import capture_cohort_snapshot
from services.ml.matching.cohort import COHORT_ID
from services.ml.matching.experiment import FEATURE_NAMES
from services.ml.matching.frozen_scoring import DEFAULT_FROZEN_BUNDLE_PATH
from services.ml.matching.model_bundle import (
    FEATURE_CODE_PATHS,
    FrozenModelBundle,
    ModelBundleProvenance,
    PilotModelDiagnostics,
    compute_bundle_content_sha256,
    compute_bundle_model_parameters_sha256,
    compute_feature_implementation_digest_from_map,
    compute_split_assignments_sha256,
)
from services.ml.matching.prospective_eval import (
    FEATURE_VERSION,
    compute_feature_schema_sha256,
)
from services.ml.matching.queue_builder import (
    QueueArtifactV2,
    build_matching_queue,
    write_queue_build_result,
)
from services.ml.matching.schema import LabeledPair


def _build_test_bundle_file(
    path: Path,
    *,
    train_pairs: tuple[str, ...] = ("1::2",),
    cal_pairs: tuple[str, ...] = (),
    test_pairs: tuple[str, ...] = (),
    unknown_pairs: tuple[str, ...] = (),
    frozen_threshold: float = 0.7,
) -> tuple[Path, str, str]:
    """Create a cryptographically signed explicit test-fixture FrozenModelBundle in tmp_path."""
    placeholder = "0" * 64
    split_assignments = {
        "train_tune": train_pairs,
        "calibration": cal_pairs,
        "final_test": test_pairs,
        "unknown_excluded": unknown_pairs,
    }
    code_digests = {rel: "a" * 64 for rel in FEATURE_CODE_PATHS}
    impl_sha = compute_feature_implementation_digest_from_map(code_digests)
    split_sha = compute_split_assignments_sha256(split_assignments)
    n_feat = len(FEATURE_NAMES)

    bundle = FrozenModelBundle(
        bundle_id="test-fixture-logreg-bundle-v1",
        model_version="test-fixture-logreg-c1.0-v1",
        cohort=COHORT_ID,
        feature_version=FEATURE_VERSION,
        feature_names=FEATURE_NAMES,
        feature_schema_sha256=compute_feature_schema_sha256(FEATURE_NAMES),
        scaler_mean=(0.0,) * n_feat,
        scaler_scale=(1.0,) * n_feat,
        coefficients=(0.5,) * n_feat,
        intercept=-1.0,
        frozen_threshold=frozen_threshold,
        gate_status="shadow_only",
        gate_reasons=("test_fixture_shadow_only",),
        provenance=ModelBundleProvenance(
            trained_at=datetime(2026, 12, 6, 0, 0, tzinfo=UTC),
            cohort=COHORT_ID,
            data_version="test-fixture-cohort",
            label_version="test-fixture-labels",
            source_state_sha256="b" * 64,
            cohort_sha256="c" * 64,
            labels_sha256="d" * 64,
            split_seed=42,
            split_assignments=split_assignments,
            split_assignments_sha256=split_sha,
            code_file_digests=code_digests,
            feature_implementation_sha256=impl_sha,
            base_git_commit="unknown",
            working_tree_dirty=False,
            dirty_paths=(),
            training_environment={
                "python_version": "3.11.0",
                "sklearn_version": "test-fixture",
                "numpy_version": "test-fixture",
                "platform": "test",
            },
            hyperparameters={"C": 1.0},
            pilot_diagnostics=PilotModelDiagnostics(
                train_tune_pairs=max(1, len(train_pairs)),
                calibration_pairs=max(1, len(cal_pairs)),
                final_test_pairs=max(1, len(test_pairs)),
                final_test_families=1,
                logreg_calibration_ap=0.85,
                logreg_test_ap=0.90,
                logreg_test_p10=0.80,
                logreg_test_p20=0.75,
                logreg_test_hp_yield=1,
                logreg_test_hp_precision=1.0,
                logreg_test_hp_lcb_95=None,
                baseline_test_ap=0.70,
                offline_challenger_test_ap=None,
            ),
        ),
        model_parameters_sha256=placeholder,
        bundle_content_sha256=placeholder,
    )
    params_sha = compute_bundle_model_parameters_sha256(bundle)
    bundle = bundle.model_copy(update={"model_parameters_sha256": params_sha})
    content_sha = compute_bundle_content_sha256(bundle)
    bundle = bundle.model_copy(update={"bundle_content_sha256": content_sha})

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(bundle.model_dump_json(indent=2) + "\n", encoding="utf-8")
    import hashlib

    file_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return path, file_sha, params_sha


def _create_fixture_sqlite(
    db_path: Path,
    products: list[dict[str, object]],
    *,
    downloaded_at: str | None = "2026-12-06T20:00:00+00:00",
) -> Path:
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE source_snapshots (
            kind TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            metadata TEXT NOT NULL,
            PRIMARY KEY(kind, sha256)
        );
        CREATE TABLE current_records (
            kind TEXT NOT NULL,
            record_key TEXT NOT NULL,
            fact_hash TEXT NOT NULL,
            payload TEXT NOT NULL,
            snapshot TEXT NOT NULL,
            active INTEGER NOT NULL,
            PRIMARY KEY (kind, record_key)
        );
        """
    )
    snap_sha = "e" * 64
    meta: dict[str, str] = {"kind": "products", "license": "ODbL-1.0"}
    if downloaded_at is not None:
        meta["downloaded_at"] = downloaded_at
    conn.execute(
        "INSERT INTO source_snapshots VALUES (?, ?, ?)",
        ("products", snap_sha, json.dumps(meta)),
    )
    rows: list[tuple[str, str, str, str, str, int]] = [
        ("locations", "100", "f0", '{"osm_address_country_code": "US"}', "s1", 1)
    ]
    for idx, prod in enumerate(products, start=1):
        pid = int(prod["product_id"])  # type: ignore[arg-type]
        rows.append(
            (
                "prices",
                str(1000 + idx),
                f"fp{idx}",
                json.dumps({"product_id": pid, "location_id": 100, "date": "2026-12-05"}),
                "s1",
                1,
            )
        )
        payload = {k: v for k, v in prod.items() if k != "product_id"}
        rows.append(("products", str(pid), f"fprod{idx}", json.dumps(payload), snap_sha, 1))
    conn.executemany("INSERT INTO current_records VALUES (?, ?, ?, ?, ?, ?)", rows)
    conn.commit()
    conn.close()
    return db_path


def _write_pilot_labels(path: Path, pairs: list[LabeledPair]) -> Path:
    path.write_text("".join(p.model_dump_json() + "\n" for p in pairs), encoding="utf-8")
    return path


def test_wrong_or_corrupted_bundle_returns_unavailable(tmp_path: Path) -> None:
    db_path = _create_fixture_sqlite(
        tmp_path / "state.sqlite3",
        [
            {
                "product_id": 1,
                "code": "0012000100001",
                "product_name": "Crisp Lime Soda",
                "brands": "Crisp",
                "categories_tags": ["en:beverages"],
                "quantity": "355 ml",
            },
            {
                "product_id": 2,
                "code": "0012000100002",
                "product_name": "Crisp Lime Soda",
                "brands": "Crisp",
                "categories_tags": ["en:beverages"],
                "quantity": "500 ml",
            },
        ],
    )
    capture_dir = tmp_path / "captures"
    capture_cohort_snapshot(
        db_path, capture_dir=capture_dir, as_of=datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    )

    bundle_path, _file_sha, _params_sha = _build_test_bundle_file(tmp_path / "bundle.json")

    # Wrong expected bundle sha256.
    res_wrong_sha = build_matching_queue(
        capture_dir=capture_dir,
        bundle_path=bundle_path,
        pilot_labels_path=None,
        expected_bundle_sha256="9" * 64,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )
    assert res_wrong_sha.status == "unavailable"
    assert res_wrong_sha.unavailable is not None
    assert res_wrong_sha.unavailable.reason == "invalid_model_bundle:bundle_hash_mismatch"

    # Tampered bundle JSON.
    tampered = json.loads(bundle_path.read_text(encoding="utf-8"))
    tampered["intercept"] = 9.0
    tampered_path = tmp_path / "tampered_bundle.json"
    tampered_path.write_text(json.dumps(tampered), encoding="utf-8")

    res_corrupt = build_matching_queue(
        capture_dir=capture_dir,
        bundle_path=tampered_path,
        pilot_labels_path=None,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )
    assert res_corrupt.status == "unavailable"
    assert res_corrupt.unavailable is not None
    assert res_corrupt.unavailable.reason == "invalid_model_bundle:model_parameters_hash_mismatch"

    # Missing bundle file.
    res_missing = build_matching_queue(
        capture_dir=capture_dir,
        bundle_path=tmp_path / "missing.json",
        pilot_labels_path=None,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )
    assert res_missing.status == "unavailable"
    assert res_missing.unavailable is not None
    assert res_missing.unavailable.reason == "invalid_model_bundle:bundle_not_found"


def test_wrong_capture_state_hash_and_stale_capture_unavailable(tmp_path: Path) -> None:
    db_path = _create_fixture_sqlite(
        tmp_path / "state.sqlite3",
        [
            {
                "product_id": 1,
                "code": "0012000100001",
                "product_name": "Crisp Lime Soda",
                "brands": "Crisp",
                "categories_tags": ["en:beverages"],
                "quantity": "355 ml",
            },
            {
                "product_id": 2,
                "code": "0012000100002",
                "product_name": "Crisp Lime Soda",
                "brands": "Crisp",
                "categories_tags": ["en:beverages"],
                "quantity": "500 ml",
            },
        ],
        downloaded_at="2026-10-01T00:00:00+00:00",
    )
    capture_dir = tmp_path / "captures"
    capture_cohort_snapshot(
        db_path, capture_dir=capture_dir, as_of=datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    )
    bundle_path, _, _ = _build_test_bundle_file(tmp_path / "bundle.json")

    res_wrong_state = build_matching_queue(
        capture_dir=capture_dir,
        bundle_path=bundle_path,
        pilot_labels_path=None,
        expected_source_state_sha256="1" * 64,
        as_of=datetime(2026, 10, 5, 0, 0, tzinfo=UTC),
    )
    assert res_wrong_state.status == "unavailable"
    assert res_wrong_state.unavailable is not None
    assert res_wrong_state.unavailable.reason == "source_state_sha256_mismatch"

    # Aged capture beyond max_capture_age_days=30.
    res_stale = build_matching_queue(
        capture_dir=capture_dir,
        bundle_path=bundle_path,
        pilot_labels_path=None,
        max_capture_age_days=30,
        as_of=datetime(2026, 12, 7, 0, 0, tzinfo=UTC),
    )
    assert res_stale.status == "unavailable"
    assert res_stale.unavailable is not None
    assert res_stale.unavailable.reason == "stale_capture"

    # Unknown source_fetched_at when freshness is required.
    unknown_db = _create_fixture_sqlite(
        tmp_path / "unknown.sqlite3",
        [
            {
                "product_id": 1,
                "code": "0012000100001",
                "product_name": "Crisp Lime Soda",
                "brands": "Crisp",
                "categories_tags": ["en:beverages"],
                "quantity": "355 ml",
            },
            {
                "product_id": 2,
                "code": "0012000100002",
                "product_name": "Crisp Lime Soda",
                "brands": "Crisp",
                "categories_tags": ["en:beverages"],
                "quantity": "500 ml",
            },
        ],
        downloaded_at=None,
    )
    unknown_dir = tmp_path / "unknown_captures"
    capture_cohort_snapshot(
        unknown_db, capture_dir=unknown_dir, as_of=datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    )
    res_unknown_fresh = build_matching_queue(
        capture_dir=unknown_dir,
        bundle_path=bundle_path,
        pilot_labels_path=None,
        require_fresh_capture=True,
        as_of=datetime(2026, 12, 7, 0, 0, tzinfo=UTC),
    )
    assert res_unknown_fresh.status == "unavailable"
    assert res_unknown_fresh.unavailable is not None
    assert res_unknown_fresh.unavailable.reason == "unknown_capture_freshness"


def test_missing_capture_and_zero_eligible_pairs_unavailable(tmp_path: Path) -> None:
    bundle_path, _, _ = _build_test_bundle_file(tmp_path / "bundle.json")

    res_missing = build_matching_queue(
        capture_dir=tmp_path / "does_not_exist",
        bundle_path=bundle_path,
        pilot_labels_path=None,
        as_of=datetime(2026, 12, 7, 0, 0, tzinfo=UTC),
    )
    assert res_missing.status == "unavailable"
    assert res_missing.unavailable is not None
    assert res_missing.unavailable.reason == "missing_capture"

    # Single product yields zero candidate pairs.
    db_single = _create_fixture_sqlite(
        tmp_path / "single.sqlite3",
        [
            {
                "product_id": 1,
                "code": "0012000100001",
                "product_name": "Crisp Lime Soda",
                "brands": "Crisp",
                "categories_tags": ["en:beverages"],
                "quantity": "355 ml",
            }
        ],
    )
    single_dir = tmp_path / "single_captures"
    capture_cohort_snapshot(
        db_single, capture_dir=single_dir, as_of=datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    )
    res_zero = build_matching_queue(
        capture_dir=single_dir,
        bundle_path=bundle_path,
        pilot_labels_path=None,
        as_of=datetime(2026, 12, 7, 0, 0, tzinfo=UTC),
    )
    assert res_zero.status == "unavailable"
    assert res_zero.unavailable is not None
    assert res_zero.unavailable.reason == "zero_eligible_candidates"


def test_incompatible_units_leading_zeros_and_pilot_vs_unreviewed(tmp_path: Path) -> None:
    db_path = _create_fixture_sqlite(
        tmp_path / "state.sqlite3",
        [
            {
                "product_id": 1,
                "code": "0001234500001",
                "product_name": "Summit Cold Brew Coffee",
                "brands": "Summit",
                "categories_tags": ["en:beverages", "en:coffees"],
                "quantity": "355 ml",
            },
            {
                "product_id": 2,
                "code": "0001234500002",
                "product_name": "Summit Cold Brew Coffee",
                "brands": "Summit",
                "categories_tags": ["en:beverages", "en:coffees"],
                "quantity": "340 g",
            },
            {
                "product_id": 3,
                "code": "0001234500003",
                "product_name": "Summit Cold Brew Coffee",
                "brands": "Summit",
                "categories_tags": ["en:beverages", "en:coffees"],
                "quantity": "500 ml",
            },
        ],
    )
    capture_dir = tmp_path / "captures"
    capture_cohort_snapshot(
        db_path, capture_dir=capture_dir, as_of=datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    )

    labels_path = _write_pilot_labels(
        tmp_path / "pilot_labels.jsonl",
        [
            LabeledPair(
                pair_id="1::3",
                cohort=COHORT_ID,
                left_product_id=1,
                right_product_id=3,
                left_code="0001234500001",
                right_code="0001234500003",
                left_name="Summit Cold Brew Coffee",
                right_name="Summit Cold Brew Coffee",
                left_brand="Summit",
                right_brand="Summit",
                left_quantity="355 ml",
                right_quantity="500 ml",
                family_id="fam-1",
                discovery_source="brand_block",
                label="coexisting_package_size",
                is_comparable=True,
                reviewer="test",
                reviewed_at="2026-12-06T00:00:00Z",
                rationale="Explicit test fixture pilot pair.",
                source_snapshot_sha256="e" * 64,
            )
        ],
    )
    bundle_path, bundle_sha, params_sha = _build_test_bundle_file(
        tmp_path / "bundle.json", train_pairs=("1::3",)
    )

    res = build_matching_queue(
        capture_dir=capture_dir,
        bundle_path=bundle_path,
        pilot_labels_path=labels_path,
        include_inspected_pilot=True,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )
    assert res.status == "ready"
    assert res.artifact is not None
    art = res.artifact
    assert art.bundle_sha256 == bundle_sha
    assert art.model_parameters_sha256 == params_sha
    assert art.score_kind == "uncalibrated_logistic_score"
    assert art.threshold_scale == "uncalibrated_logistic_score"
    assert art.probability_calibrated is False
    assert art.cohort_coverage.unreviewed_candidates_in_queue == 2
    assert art.cohort_coverage.inspected_pilot_in_queue == 1

    by_id = {item.pair_id: item for item in art.items}
    # 1::2 (ml vs g) and 2::3 (g vs ml) must abstain with incompatible_package_units.
    for incompatible_id in ("1::2", "2::3"):
        item = by_id[incompatible_id]
        assert item.decision_state == "abstain_unresolved"
        assert item.unresolved_reason == "incompatible_package_units"
        assert "incompatible_package_units" in item.reasons
        assert item.pilot_pair_status == "unreviewed_candidate"

    # Leading-zero codes are preserved intact.
    assert by_id["1::2"].left.code == "0001234500001"
    assert by_id["1::2"].right.code == "0001234500002"

    # Unreviewed candidates appear ahead of inspected pilot items.
    assert art.items[0].pilot_pair_status == "unreviewed_candidate"
    assert art.items[1].pilot_pair_status == "unreviewed_candidate"
    assert art.items[2].pair_id == "1::3"
    assert art.items[2].pilot_pair_status == "inspected_pilot"
    assert art.items[2].reviewed_label == "coexisting_package_size"

    # include_inspected_pilot=False excludes 1::3 cleanly.
    res_unreviewed_only = build_matching_queue(
        capture_dir=capture_dir,
        bundle_path=bundle_path,
        pilot_labels_path=labels_path,
        include_inspected_pilot=False,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )
    assert res_unreviewed_only.status == "ready"
    assert res_unreviewed_only.artifact is not None
    assert [i.pair_id for i in res_unreviewed_only.artifact.items] == ["1::2", "2::3"]

    out_path = write_queue_build_result(res_unreviewed_only, tmp_path / "queue.json")
    loaded = QueueArtifactV2.model_validate_json(out_path.read_text(encoding="utf-8"))
    assert loaded.artifact_sha256() == res_unreviewed_only.artifact_sha256


def test_queue_output_is_bounded_to_48_items(tmp_path: Path) -> None:
    products: list[dict[str, object]] = []
    # 12 products in one brand block produce 66 pairs (> 48).
    for pid in range(1, 13):
        products.append(
            {
                "product_id": pid,
                "code": f"00555000{pid:05d}",
                "product_name": f"Glacier Mineral Water Pack {pid}",
                "brands": "Glacier",
                "categories_tags": ["en:beverages", "en:waters"],
                "quantity": f"{250 + pid * 10} ml",
            }
        )
    db_path = _create_fixture_sqlite(tmp_path / "many.sqlite3", products)
    capture_dir = tmp_path / "captures"
    capture_cohort_snapshot(
        db_path, capture_dir=capture_dir, as_of=datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    )
    bundle_path, _, _ = _build_test_bundle_file(tmp_path / "bundle.json")

    res = build_matching_queue(
        capture_dir=capture_dir,
        bundle_path=bundle_path,
        pilot_labels_path=None,
        min_candidate_score=0.0,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )
    assert res.status == "ready"
    assert res.artifact is not None
    assert res.artifact.cohort_coverage.eligible_candidates_total == 66
    assert len(res.artifact.items) == 48
    assert [i.rank for i in res.artifact.items] == list(range(1, 49))


def test_real_dec6_capture_and_real_frozen_bundle_integration(tmp_path: Path) -> None:
    dec6_path = Path("data/open_prices/remote_47699540465/state.sqlite3")
    if not dec6_path.is_file() or not DEFAULT_FROZEN_BUNDLE_PATH.is_file():
        pytest.skip("Local Dec 6 SQLite snapshot or tracked frozen bundle is absent.")

    capture_dir = tmp_path / "real_captures"
    cap_res = capture_cohort_snapshot(
        dec6_path,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )

    queue_res = build_matching_queue(
        capture_dir=capture_dir,
        bundle_path=DEFAULT_FROZEN_BUNDLE_PATH,
        expected_source_state_sha256=cap_res.manifest.source_state_sha256,
        verify_code_digests=True,
        as_of=datetime(2026, 12, 7, 1, 30, tzinfo=UTC),
    )
    assert queue_res.status == "ready"
    assert queue_res.artifact is not None
    art = queue_res.artifact
    assert len(art.items) == 48
    assert art.gate_status == "shadow_only"
    assert art.probability_calibrated is False
    assert art.score_kind == "uncalibrated_logistic_score"
    assert art.threshold_scale == "uncalibrated_logistic_score"
    assert art.capture_id == cap_res.manifest.capture_id
    assert art.capture_sha256 == cap_res.capture_sha256
    assert art.source_state_sha256 == cap_res.manifest.source_state_sha256
    assert art.cohort_coverage.unreviewed_candidates_in_queue > 0
    assert art.items[0].pilot_pair_status == "unreviewed_candidate"
