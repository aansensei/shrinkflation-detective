"""Tests for blinded two-arm matching study builder, readiness, and cluster analysis."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from services.ml.matching.captures import DEFAULT_CAPTURE_DIR, CaptureManifest
from services.ml.matching.cohort import COHORT_ID, normalize_brand_key
from services.ml.matching.experiment import FEATURE_NAMES
from services.ml.matching.frozen_scoring import (
    DEFAULT_FROZEN_BUNDLE_PATH,
    load_and_verify_frozen_bundle,
    score_cohort_pair,
)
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
    DEFAULT_PILOT_LABELS_PATH,
    FEATURE_VERSION,
    build_prospective_manifest,
    compute_feature_schema_sha256,
)
from services.ml.matching.review_events import ReviewDecision, ReviewEvent
from services.ml.matching.review_study import (
    BlindReviewPack,
    ReviewStudyError,
    assert_pack_is_blinded,
    assess_study_readiness,
    build_blind_review_study,
    compute_pack_content_sha256,
    load_blind_review_pack,
    load_evaluator_manifest,
    verify_blind_review_pack_payload,
)
from services.ml.matching.review_study_metrics import (
    BlindReviewSessionExport,
    ReviewStudyAnalysisError,
    analyze_blind_review_study,
    load_blind_review_session,
)
from services.ml.matching.schema import CohortProduct

_STATE_SHA = "a" * 64
_SNAP_SHA = "b" * 64
_CAP_SHA = "c" * 64


def test_temporal_guard_requires_cutoff_before_building_prospective_pack(tmp_path: Path) -> None:
    now = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)
    products = _build_multi_component_products(available_at=now)
    kwargs = dict(
        study_id="temporal-missing-cutoff",
        study_mode="prospective",
        capture_manifest=_make_capture_manifest(
            products, captured_at=now, source_fetched_at=now
        ),
        products=products,
        bundle_path=_make_bundle_file(tmp_path / "bundle.json"),
        pilot_labels_path=_make_pilot_labels(tmp_path / "pilot.jsonl", [(1, 2, "pilot")]),
        as_of=now,
    )
    report = assess_study_readiness(**kwargs)
    assert report.ready is False
    assert "missing_prospective_cutoff" in report.reasons
    output = tmp_path / "study"
    with pytest.raises(ReviewStudyError, match="missing_prospective_cutoff"):
        build_blind_review_study(**kwargs, budget_per_arm=3, out_dir=output)
    assert not output.exists()


@pytest.mark.parametrize(
    "clock", ["unknown", "naive", "before", "boundary", "future", "after_capture"]
)
def test_temporal_guard_excludes_unproved_product_availability(tmp_path: Path, clock: str) -> None:
    now = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)
    cutoff = now - timedelta(hours=2)
    invalid_at = {
        "unknown": None,
        "naive": now.replace(tzinfo=None),
        "before": cutoff - timedelta(seconds=1),
        "boundary": cutoff,
        "future": now + timedelta(seconds=1),
        "after_capture": now,
    }[clock]
    captured_at = now - timedelta(minutes=1)
    products = _build_multi_component_products(available_at=captured_at)
    invalid = _build_multi_component_products(
        num_components=1, start_id=90000, available_at=invalid_at
    )
    invalid = [p.model_copy(update={"family_id": "invalid-clock-family"}) for p in invalid]
    report = assess_study_readiness(
        study_mode="prospective",
        capture_manifest=_make_capture_manifest(
            products + invalid, captured_at=captured_at, source_fetched_at=captured_at
        ),
        products=products + invalid,
        bundle_path=_make_bundle_file(tmp_path / "bundle.json"),
        pilot_labels_path=_make_pilot_labels(tmp_path / "pilot.jsonl", [(1, 2, "pilot")]),
        cutoff_at=cutoff,
        as_of=now,
    )
    assert report.ready is True
    assert report.eligible_products == 12
    assert report.eligible_candidates == 6
    assert report.exclusion_summary.excluded_product_count == 2
    assert report.exclusion_summary.excluded_pair_count > 0


@pytest.mark.parametrize("clock", ["captured_at", "source_fetched_at", "cutoff_at"])
def test_temporal_guard_rejects_future_capture_clocks(tmp_path: Path, clock: str) -> None:
    now = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)
    products = _build_multi_component_products(available_at=now)
    manifest = _make_capture_manifest(products, captured_at=now, source_fetched_at=now)
    report = assess_study_readiness(
        study_mode="prospective",
        capture_manifest=(
            manifest if clock == "cutoff_at"
            else manifest.model_copy(update={clock: now + timedelta(seconds=1)})
        ),
        products=products,
        bundle_path=_make_bundle_file(tmp_path / "bundle.json"),
        pilot_labels_path=_make_pilot_labels(tmp_path / "pilot.jsonl", [(1, 2, "pilot")]),
        cutoff_at=(
            now + timedelta(seconds=1) if clock == "cutoff_at" else now - timedelta(hours=2)
        ),
        as_of=now,
    )
    assert report.ready is False
    reason = "future_prospective_cutoff" if clock == "cutoff_at" else f"future_{clock}"
    assert reason in report.reasons


@pytest.mark.parametrize(
    "cutoff_kind",
    ["missing", "future", "mismatch", "future_event", "pre_pack_event", "future_pack"],
)
def test_temporal_guard_blocks_inference_for_invalid_study_clocks(
    tmp_path: Path, cutoff_kind: str
) -> None:
    now = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)
    products = _build_multi_component_products(available_at=now)
    build = build_blind_review_study(
        study_id="temporal-legacy",
        study_mode="prospective",
        budget_per_arm=3,
        capture_manifest=_make_capture_manifest(
            products, captured_at=now, source_fetched_at=now
        ),
        products=products,
        bundle_path=_make_bundle_file(tmp_path / "bundle.json"),
        pilot_labels_path=_make_pilot_labels(tmp_path / "pilot.jsonl", [(1, 2, "pilot")]),
        cutoff_at=now - timedelta(hours=2),
        as_of=now,
    )
    cutoff = build.pack.cutoff_at
    if cutoff_kind == "missing":
        cutoff = None
    elif cutoff_kind in {"future", "mismatch"}:
        cutoff = now + timedelta(seconds=1)
    manifest = build.manifest.model_copy(update={"cutoff_at": cutoff})
    pack = build.pack.model_copy(update={
        "cutoff_at": build.pack.cutoff_at if cutoff_kind == "mismatch" else cutoff,
        "evaluator_manifest_sha256": manifest.compute_manifest_sha256(),
    })
    pack = pack.model_copy(update={"pack_content_sha256": pack.compute_content_sha256()})
    manifest = manifest.model_copy(update={"reviewer_pack_sha256": pack.pack_content_sha256})
    if cutoff_kind == "mismatch":
        with pytest.raises(ReviewStudyAnalysisError) as exc:
            analyze_blind_review_study(pack=pack, manifest=manifest)
        assert exc.value.code == "cutoff_at_mismatch"
        return
    recorded_at = now + timedelta(hours=1)
    if cutoff_kind == "future_event":
        recorded_at = now + timedelta(hours=3)
    elif cutoff_kind == "pre_pack_event":
        recorded_at = now - timedelta(seconds=1)
    events = [
        _make_event(
            event_id=f"temporal-adj-{i}", pack=pack, pair_id=item.pair_id,
            decision="comparable_variant", reviewer_role="adjudicator",
            provenance="independent_adjudication", recorded_at=recorded_at,
        )
        for i, item in enumerate(pack.items)
    ]
    result = analyze_blind_review_study(
        pack=pack, manifest=manifest, adjudication_events=events,
        as_of=(
            now - timedelta(seconds=1) if cutoff_kind == "future_pack" else now + timedelta(hours=2)
        ),
    )
    assert result.independent_adjudication_complete is True
    assert result.can_support_inference is False
    reason = {
        "missing": "missing_prospective_cutoff",
        "future": "cutoff_after_pack_creation",
        "future_event": "future_review_events",
        "pre_pack_event": "review_event_before_pack",
        "future_pack": "future_study_pack",
    }[cutoff_kind]
    assert reason in result.insufficiency_reasons
    assert result.contrast.yield_ci_95 is None
    assert result.contrast.yield_p_value is None
    assert result.promotion_gate_status == "shadow_only"


def _make_bundle_file(
    path: Path,
    *,
    train_pairs: tuple[str, ...] = ("1::2",),
    cal_pairs: tuple[str, ...] = (),
    frozen_threshold: float = 0.65,
) -> Path:
    placeholder = "0" * 64
    split_assignments = {
        "train_tune": train_pairs,
        "calibration": cal_pairs,
        "final_test": (),
        "unknown_excluded": (),
    }
    code_digests = {rel: "d" * 64 for rel in FEATURE_CODE_PATHS}
    n_feat = len(FEATURE_NAMES)
    bundle = FrozenModelBundle(
        bundle_id="test-study-bundle-v1",
        model_version="test-study-logreg-v1",
        cohort=COHORT_ID,
        feature_version=FEATURE_VERSION,
        feature_names=FEATURE_NAMES,
        feature_schema_sha256=compute_feature_schema_sha256(FEATURE_NAMES),
        scaler_mean=(0.0,) * n_feat,
        scaler_scale=(1.0,) * n_feat,
        coefficients=(0.5,) * n_feat,
        intercept=-0.8,
        frozen_threshold=frozen_threshold,
        gate_status="shadow_only",
        gate_reasons=("test_shadow_only",),
        provenance=ModelBundleProvenance(
            trained_at=datetime(2026, 12, 1, 0, 0, tzinfo=UTC),
            cohort=COHORT_ID,
            data_version="test-cohort",
            label_version="test-labels",
            source_state_sha256=_STATE_SHA,
            cohort_sha256=_SNAP_SHA,
            labels_sha256="e" * 64,
            split_seed=42,
            split_assignments=split_assignments,
            split_assignments_sha256=compute_split_assignments_sha256(split_assignments),
            code_file_digests=code_digests,
            feature_implementation_sha256=compute_feature_implementation_digest_from_map(
                code_digests
            ),
            base_git_commit="unknown",
            working_tree_dirty=False,
            dirty_paths=(),
            training_environment={
                "python_version": "3.11.0",
                "sklearn_version": "test",
                "numpy_version": "test",
                "platform": "test",
            },
            hyperparameters={"C": 1.0},
            pilot_diagnostics=PilotModelDiagnostics(
                train_tune_pairs=max(1, len(train_pairs)),
                calibration_pairs=max(1, len(cal_pairs)),
                final_test_pairs=1,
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
    bundle = bundle.model_copy(
        update={"model_parameters_sha256": compute_bundle_model_parameters_sha256(bundle)}
    )
    bundle = bundle.model_copy(
        update={"bundle_content_sha256": compute_bundle_content_sha256(bundle)}
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(bundle.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def _make_product(
    product_id: int,
    *,
    code: str,
    name: str,
    brand: str,
    family_id: str,
    quantity_raw: str | None = "355 ml",
    normalized_quantity: float | None = 355.0,
    base_unit: str | None = "ml",
    available_at: datetime | None = None,
) -> CohortProduct:
    return CohortProduct(
        product_id=product_id,
        code=code,
        product_name=name,
        brands=brand,
        normalized_brand=normalize_brand_key(brand),
        family_id=family_id,
        categories_tags=("en:beverages",),
        quantity_raw=quantity_raw,
        normalized_quantity=normalized_quantity,
        base_unit=base_unit,  # type: ignore[arg-type]
        us_price_count=3,
        snapshot_sha256=_SNAP_SHA,
        available_at=available_at,
    )


def _make_capture_manifest(
    products: list[CohortProduct],
    *,
    captured_at: datetime,
    source_fetched_at: datetime | None,
    source_state_sha256: str = _STATE_SHA,
) -> CaptureManifest:
    return CaptureManifest(
        capture_id="cap-test-20261206T200000Z",
        cohort=COHORT_ID,
        country="US",
        category_tag="en:beverages",
        captured_at=captured_at,
        source_state_sha256=source_state_sha256,
        source_snapshot_sha256=_SNAP_SHA,
        source_fetched_at=source_fetched_at,
        cohort_content_sha256=_CAP_SHA,
        total_active_products=len(products),
        country_priced_products=len(products),
        cohort_products_all=len(products),
        cohort_products_named_branded=len(products),
        distinct_normalized_brands=len({p.normalized_brand for p in products}),
        distinct_families=len({p.family_id for p in products}),
        products_with_quantity_raw=sum(1 for p in products if p.quantity_raw),
        products_with_parsed_quantity=sum(1 for p in products if p.normalized_quantity is not None),
        product_version_keys=tuple(f"{p.product_id}:{'f' * 64}" for p in products),
    )


def _make_pilot_labels(path: Path, pairs: list[tuple[int, int, str]]) -> Path:
    lines = []
    for left_id, right_id, fam_id in pairs:
        payload = {
            "pair_id": f"{left_id}::{right_id}",
            "cohort": COHORT_ID,
            "left_product_id": left_id,
            "right_product_id": right_id,
            "left_code": f"000000{left_id}",
            "right_code": f"000000{right_id}",
            "left_name": "Pilot Left Drink",
            "right_name": "Pilot Right Drink",
            "left_brand": "PilotBrand",
            "right_brand": "PilotBrand",
            "left_quantity": "355 ml",
            "right_quantity": "355 ml",
            "family_id": fam_id,
            "discovery_source": "brand_block",
            "label": "comparable_variant",
            "is_comparable": True,
            "is_confirmed_successor": False,
            "label_source": "source_metadata_review",
            "reviewer": "pilot-reviewer",
            "reviewed_at": "2026-12-01T00:00:00Z",
            "rationale": "Pilot training label for exclusion test.",
            "source_snapshot_sha256": _SNAP_SHA,
        }
        lines.append(json.dumps(payload))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _build_multi_component_products(
    *,
    num_components: int = 6,
    pairs_per_component: int = 1,
    start_id: int = 50000,
    available_at: datetime | None = None,
) -> list[CohortProduct]:
    """Create disjoint brand-blocked components with configurable pair density."""
    products: list[CohortProduct] = []
    pid = start_id
    for comp_idx in range(num_components):
        brand = f"StudyBrand{comp_idx:02d}X"
        fam = f"fam-study-{comp_idx:02d}"
        if pairs_per_component == 1:
            n_items = 2
        elif pairs_per_component == 3:
            n_items = 3
        else:
            n_items = pairs_per_component + 1
        for item_idx in range(n_items):
            code = f"{900 + comp_idx:03d}{item_idx:07d}"
            products.append(
                _make_product(
                    pid,
                    code=code,
                    name=f"{brand} Flavor{comp_idx:02d} Batch{comp_idx:02d} 355 ml",
                    brand=brand,
                    family_id=fam,
                    available_at=available_at,
                )
            )
            pid += 1
    return products


def _make_event(
    *,
    event_id: str,
    pack: BlindReviewPack,
    pair_id: str,
    decision: ReviewDecision,
    reviewer_role: str = "operator",
    provenance: str = "local_operator_review",
    reviewer_id: str = "op-1",
    rationale: str = "Verified flavor and package quantity match on both records.",
    recorded_at: datetime | None = None,
    supersedes_event_id: str | None = None,
    active_duration_ms: int | None = 4200,
    evidence_case_id: str | None = None,
    evidence_confirmed: bool | None = None,
) -> ReviewEvent:
    item = next(it for it in pack.items if it.pair_id == pair_id)
    ts = recorded_at or datetime(2026, 12, 6, 22, 0, tzinfo=UTC)
    return ReviewEvent(
        event_id=event_id,
        pair_id=item.pair_id,
        left_product_id=item.left.product_id,
        right_product_id=item.right.product_id,
        source_artifact_id=f"{pack.cohort}:{pack.pack_content_sha256[:12]}",
        source_artifact_sha256=pack.pack_content_sha256,
        source_state_sha256=pack.source_state_sha256,
        source_links=(item.left.source_url, item.right.source_url),
        decision=decision,
        reviewer_id=reviewer_id,
        reviewer_role=reviewer_role,  # type: ignore[arg-type]
        rationale=rationale,
        recorded_at=ts,
        supersedes_event_id=supersedes_event_id,
        provenance=provenance,  # type: ignore[arg-type]
        active_duration_ms=active_duration_ms,
        evidence_case_id=evidence_case_id,
        evidence_confirmed=evidence_confirmed,
    )


def test_cross_language_canonical_hash_matches_frontend_fixture() -> None:
    sample = {
        "schema_version": 1,
        "kind": "matching_blind_review_pack",
        "study_id": "study-us-bev-2026-12",
        "study_mode": "prospective",
        "created_at": "2026-12-06T20:00:00Z",
        "cutoff_at": "2026-12-02T23:59:59Z",
        "cohort": "US:en:beverages",
        "source": "open-prices-and-openfoodfacts",
        "license": "ODbL-1.0",
        "capture_id": "cap-20261206-01",
        "capture_sha256": "1" * 64,
        "source_state_sha256": "2" * 64,
        "candidate_generator": "normalized-brand-block+title-jaccard",
        "min_candidate_score": 0.05,
        "budget_per_arm": 1,
        "total_assigned_items": 2,
        "evaluator_manifest_sha256": "3" * 64,
        "items": [
            {
                "assignment_item_id": "item-001",
                "presentation_order": 1,
                "pair_id": "101::205",
                "left": {
                    "product_id": 101,
                    "code": "0012000001010",
                    "name": "Cà phê sữa đá Original",
                    "brand": "SunSip",
                    "quantity": "355 ml",
                    "source_url": "https://world.openfoodfacts.org/product/0012000001010",
                },
                "right": {
                    "product_id": 205,
                    "code": "0012000002050",
                    "name": "Ca phe sua da Zero Sugar",
                    "brand": "SunSip",
                    "quantity": None,
                    "source_url": "https://world.openfoodfacts.org/product/0012000002050",
                },
            },
            {
                "assignment_item_id": "item-002",
                "presentation_order": 2,
                "pair_id": "301::405",
                "left": {
                    "product_id": 301,
                    "code": "0078000003010",
                    "name": "Sparkling Water Lime 12 fl oz",
                    "brand": "SunSip",
                    "quantity": "355 ml",
                    "source_url": "https://world.openfoodfacts.org/product/0078000003010",
                },
                "right": {
                    "product_id": 405,
                    "code": "0078000004050",
                    "name": "Sparkling Water Lime 355 ml",
                    "brand": "SunSip",
                    "quantity": "355 ml",
                    "source_url": "https://world.openfoodfacts.org/product/0078000004050",
                },
            },
        ],
    }
    expected = "84d28a7486a4c3b823c281900ae3466684d092042d7adbd8a57eb77624b772c8"
    assert compute_pack_content_sha256(sample) == expected

    # Whole-number float normalization matches JS Number semantics (0.0 -> 0).
    sample_zero_float = {**sample, "min_candidate_score": 0.0}
    sample_zero_int = {**sample, "min_candidate_score": 0}
    assert compute_pack_content_sha256(sample_zero_float) == compute_pack_content_sha256(
        sample_zero_int
    )


def test_readiness_enforces_freshness_cutoff_pilot_exclusions_and_component_support(
    tmp_path: Path,
) -> None:
    bundle_path = _make_bundle_file(tmp_path / "bundle.json", train_pairs=("100::101",))
    pilot_path = _make_pilot_labels(
        tmp_path / "pilot.jsonl",
        [(100, 101, "fam-pilot-01")],
    )
    now = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)
    cutoff = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)

    fresh_prods = _build_multi_component_products(
        num_components=6, pairs_per_component=1, start_id=2000, available_at=now
    )
    # Add pilot-overlapping products (by product_id and by family_id) and pre-cutoff product.
    leaked_prod = _make_product(
        100,
        code="1110000001",
        name="PilotBrand Citrus Soda Classic 355 ml",
        brand="PilotBrand",
        family_id="fam-unrelated-name",
        available_at=now,
    )
    leaked_partner = _make_product(
        102,
        code="1110000002",
        name="PilotBrand Citrus Soda Classic 355 ml",
        brand="PilotBrand",
        family_id="fam-unrelated-name",
        available_at=now,
    )
    leaked_fam_l = _make_product(
        103,
        code="2220000001",
        name="OtherBrand Orange Soda 355 ml",
        brand="OtherBrand",
        family_id="fam-pilot-01",
        available_at=now,
    )
    leaked_fam_r = _make_product(
        104,
        code="2220000002",
        name="OtherBrand Orange Soda 355 ml",
        brand="OtherBrand",
        family_id="fam-pilot-01",
        available_at=now,
    )
    pre_cut_l = _make_product(
        105,
        code="3330000001",
        name="OldBrand Cola 355 ml",
        brand="OldBrand",
        family_id="fam-old",
        available_at=cutoff - timedelta(hours=1),
    )
    pre_cut_r = _make_product(
        106,
        code="3330000002",
        name="OldBrand Cola 355 ml",
        brand="OldBrand",
        family_id="fam-old",
        available_at=cutoff - timedelta(hours=1),
    )

    all_prods = [
        *fresh_prods,
        leaked_prod,
        leaked_partner,
        leaked_fam_l,
        leaked_fam_r,
        pre_cut_l,
        pre_cut_r,
    ]
    manifest = _make_capture_manifest(all_prods, captured_at=now, source_fetched_at=now)

    ready_report = assess_study_readiness(
        study_mode="prospective",
        capture_manifest=manifest,
        products=all_prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        cutoff_at=cutoff,
        as_of=now,
        budget_per_arm=3,
    )
    assert ready_report.ready is True
    assert ready_report.eligible_components == 6
    assert ready_report.arm_a_components == 3
    assert ready_report.arm_b_components == 3
    assert ready_report.max_equal_budget_per_arm == 3
    assert ready_report.exclusion_summary.excluded_product_count == 5
    assert ready_report.exclusion_summary.excluded_pair_count == 3

    # Pre-cutoff capture timestamp is rejected honestly.
    pre_cap_manifest = _make_capture_manifest(
        all_prods, captured_at=cutoff - timedelta(minutes=5), source_fetched_at=now
    )
    pre_report = assess_study_readiness(
        study_mode="prospective",
        capture_manifest=pre_cap_manifest,
        products=all_prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        cutoff_at=cutoff,
        as_of=now,
    )
    assert pre_report.ready is False
    assert "pre_cutoff_capture" in pre_report.reasons

    # Stale capture (> max_capture_age_days) is rejected.
    stale_report = assess_study_readiness(
        study_mode="prospective",
        capture_manifest=manifest,
        products=all_prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        cutoff_at=cutoff,
        as_of=now + timedelta(days=31),
        max_capture_age_days=30,
    )
    assert stale_report.ready is False
    assert "stale_capture" in stale_report.reasons

    # Fewer than 3 components per arm fails readiness with default min_components_per_arm=3.
    small_prods = _build_multi_component_products(num_components=4, start_id=4000, available_at=now)
    small_manifest = _make_capture_manifest(small_prods, captured_at=now, source_fetched_at=now)
    small_report = assess_study_readiness(
        study_mode="prospective",
        capture_manifest=small_manifest,
        products=small_prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        cutoff_at=cutoff,
        as_of=now,
    )
    assert small_report.ready is False
    assert "insufficient_components_per_arm" in small_report.reasons

    # Budget exceeding arm capacity fails readiness and raises ReviewStudyError on build.
    with pytest.raises(ReviewStudyError) as exc_info:
        build_blind_review_study(
            study_id="study-overbudget",
            study_mode="prospective",
            budget_per_arm=4,
            capture_manifest=manifest,
            products=all_prods,
            bundle_path=bundle_path,
            pilot_labels_path=pilot_path,
            cutoff_at=cutoff,
            as_of=now,
        )
    assert exc_info.value.code == "insufficient_arm_capacity"

    # Pilot state reuse against ProspectiveManifest is rejected.
    prosp_manifest = build_prospective_manifest(
        manifest_id="m2-prosp",
        source_state_sha256=_STATE_SHA,
        pilot_labels_path=pilot_path,
        bundle_path=bundle_path,
        created_at=cutoff - timedelta(hours=2),
        cutoff_at=cutoff,
    )
    reuse_report = assess_study_readiness(
        study_mode="prospective",
        capture_manifest=manifest,
        products=all_prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        prospective_manifest=prosp_manifest,
        as_of=now,
    )
    assert reuse_report.ready is False
    assert "pilot_state_reuse" in reuse_report.reasons


def test_union_find_clustering_arm_ranking_blinding_and_atomic_write(tmp_path: Path) -> None:
    bundle_path = _make_bundle_file(tmp_path / "bundle.json", frozen_threshold=0.55)
    pilot_path = _make_pilot_labels(tmp_path / "pilot.jsonl", [(1, 2, "fam-pilot")])
    now = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)

    # Create 6 components: component 0 bridges two different brand families via shared product 1002.
    prods = _build_multi_component_products(
        num_components=6, pairs_per_component=3, start_id=6000, available_at=now
    )
    # Add bridging product sharing title shingles across two nominal families.
    bridge_a = _make_product(
        7000,
        code="7770000001",
        name="BridgeCola Sparkling Berry Twist 355 ml",
        brand="BridgeAlpha",
        family_id="fam-bridge-a",
        available_at=now,
    )
    bridge_b = _make_product(
        7001,
        code="7770000002",
        name="BridgeCola Sparkling Berry Twist 355 ml",
        brand="BridgeAlpha",
        family_id="fam-bridge-b",
        available_at=now,
    )
    prods.extend([bridge_a, bridge_b])
    manifest = _make_capture_manifest(prods, captured_at=now, source_fetched_at=now)
    out_dir = tmp_path / "study_out"

    res1 = build_blind_review_study(
        study_id="study-blind-01",
        study_mode="prospective",
        cutoff_at=now - timedelta(hours=2),
        budget_per_arm=4,
        capture_manifest=manifest,
        products=prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        as_of=now,
        seed=42,
        out_dir=out_dir,
    )
    res2 = build_blind_review_study(
        study_id="study-blind-01",
        study_mode="prospective",
        cutoff_at=now - timedelta(hours=2),
        budget_per_arm=4,
        capture_manifest=manifest,
        products=prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        as_of=now,
        seed=42,
    )
    assert res1.pack.model_dump() == res2.pack.model_dump()
    assert res1.manifest.model_dump() == res2.manifest.model_dump()

    # Cross-arm product, family, and component disjointness.
    arm_a_comps = [c for c in res1.manifest.component_assignments if c.arm == "arm_a_rules"]
    arm_b_comps = [c for c in res1.manifest.component_assignments if c.arm == "arm_b_frozen_model"]
    assert not (
        {p for c in arm_a_comps for p in c.product_ids}
        & {p for c in arm_b_comps for p in c.product_ids}
    )
    assert not (
        {f for c in arm_a_comps for f in c.family_ids}
        & {f for c in arm_b_comps for f in c.family_ids}
    )
    assert not ({c.component_id for c in arm_a_comps} & {c.component_id for c in arm_b_comps})

    # Bridging pair kept fam-bridge-a and fam-bridge-b inside one single component.
    bridge_comps = [c for c in res1.manifest.component_assignments if 7000 in c.product_ids]
    assert len(bridge_comps) == 1
    assert set(bridge_comps[0].family_ids) == {"fam-bridge-a", "fam-bridge-b"}

    # Arm A has zero model leakage; Arm B uses frozen model scores.
    arm_a_maps = sorted(
        [m for m in res1.manifest.item_mappings if m.arm == "arm_a_rules"],
        key=lambda m: m.arm_rank,
    )
    arm_b_maps = sorted(
        [m for m in res1.manifest.item_mappings if m.arm == "arm_b_frozen_model"],
        key=lambda m: m.arm_rank,
    )
    assert len(arm_a_maps) == 4
    assert len(arm_b_maps) == 4
    assert all(m.model_score is None and m.decision_state is None for m in arm_a_maps)
    assert [m.baseline_score for m in arm_a_maps] == sorted(
        [m.baseline_score for m in arm_a_maps], reverse=True
    )
    assert all(m.model_score is not None and m.decision_state is not None for m in arm_b_maps)

    # Verify atomic disk artifacts and strict blinding.
    assert res1.pack_path is not None and res1.pack_path.is_file()
    assert res1.manifest_path is not None and res1.manifest_path.is_file()
    assert res1.readiness_path is not None and res1.readiness_path.is_file()

    reloaded_pack = load_blind_review_pack(res1.pack_path)
    reloaded_manifest = load_evaluator_manifest(res1.manifest_path)
    assert reloaded_pack.pack_content_sha256 == res1.pack.pack_content_sha256
    assert reloaded_manifest.reviewer_pack_sha256 == res1.pack.pack_content_sha256

    pack_raw = json.loads(res1.pack_path.read_text(encoding="utf-8"))
    assert_pack_is_blinded(pack_raw)

    # Evaluator manifest is rejected if passed as a blind review pack.
    manifest_raw = json.loads(res1.manifest_path.read_text(encoding="utf-8"))
    with pytest.raises(ReviewStudyError) as kind_exc:
        verify_blind_review_pack_payload(manifest_raw)
    assert kind_exc.value.code == "invalid_pack_kind"

    # Injecting any forbidden key into pack JSON fails blinding check.
    leaked_raw = dict(pack_raw)
    leaked_raw["items"] = [dict(pack_raw["items"][0], arm="arm_a_rules"), *pack_raw["items"][1:]]
    with pytest.raises(ReviewStudyError) as leak_exc:
        verify_blind_review_pack_payload(leaked_raw)
    assert leak_exc.value.code == "blind_leakage_detected"

    # Tampering pack metadata without recomputing hash fails pack_hash_mismatch.
    tampered_raw = dict(pack_raw, study_id="tampered-id")
    with pytest.raises(ReviewStudyError) as hash_exc:
        verify_blind_review_pack_payload(tampered_raw)
    assert hash_exc.value.code == "pack_hash_mismatch"


def test_analysis_rejects_tampered_cross_study_sessions_and_double_counting(
    tmp_path: Path,
) -> None:
    bundle_path = _make_bundle_file(tmp_path / "bundle.json")
    pilot_path = _make_pilot_labels(tmp_path / "pilot.jsonl", [(1, 2, "fam-pilot")])
    now = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)
    prods = _build_multi_component_products(num_components=6, start_id=8000, available_at=now)
    manifest = _make_capture_manifest(prods, captured_at=now, source_fetched_at=now)

    build = build_blind_review_study(
        study_id="study-sec-01",
        study_mode="prospective",
        cutoff_at=now - timedelta(hours=2),
        budget_per_arm=3,
        capture_manifest=manifest,
        products=prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        as_of=now,
    )
    other_build = build_blind_review_study(
        study_id="study-sec-02",
        study_mode="prospective",
        cutoff_at=now - timedelta(hours=2),
        budget_per_arm=3,
        capture_manifest=manifest,
        products=prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        as_of=now,
        seed=99,
    )

    # Cross-study session export is rejected.
    wrong_session = BlindReviewSessionExport(
        study_id=other_build.pack.study_id,
        study_mode=other_build.pack.study_mode,
        cohort=other_build.pack.cohort,
        source_state_sha256=other_build.pack.source_state_sha256,
        pack_content_sha256=other_build.pack.pack_content_sha256,
        evaluator_manifest_sha256=other_build.pack.evaluator_manifest_sha256,
        session_status="completed",
        assigned_total=other_build.pack.total_assigned_items,
        completed_unique_pairs=0,
        started_at=now,
        exported_at=now + timedelta(minutes=5),
        events=(),
    )
    with pytest.raises(ReviewStudyAnalysisError) as mismatch_exc:
        analyze_blind_review_study(
            pack=build.pack,
            manifest=build.manifest,
            sessions=[wrong_session],
        )
    assert mismatch_exc.value.code == "session_binding_mismatch"

    # Superseding revisions resolve to ONE final decision per pair (no double counting).
    first_item = build.pack.items[0]
    ev1 = _make_event(
        event_id="ev-1",
        pack=build.pack,
        pair_id=first_item.pair_id,
        decision="unknown",
        reviewer_role="operator",
        provenance="local_operator_review",
        active_duration_ms=10000,
    )
    ev2 = _make_event(
        event_id="ev-2",
        pack=build.pack,
        pair_id=first_item.pair_id,
        decision="comparable_variant",
        reviewer_role="operator",
        provenance="local_operator_review",
        supersedes_event_id="ev-1",
        active_duration_ms=4000,
        recorded_at=now + timedelta(minutes=1),
    )
    sess = BlindReviewSessionExport(
        study_id=build.pack.study_id,
        study_mode=build.pack.study_mode,
        cohort=build.pack.cohort,
        source_state_sha256=build.pack.source_state_sha256,
        pack_content_sha256=build.pack.pack_content_sha256,
        evaluator_manifest_sha256=build.pack.evaluator_manifest_sha256,
        session_status="incomplete_export",
        assigned_total=build.pack.total_assigned_items,
        completed_unique_pairs=1,
        started_at=now,
        exported_at=now + timedelta(minutes=2),
        events=(ev1, ev2),
    )
    sess_path = tmp_path / "session.json"
    sess_path.write_text(sess.model_dump_json(indent=2) + "\n", encoding="utf-8")
    loaded_sess = load_blind_review_session(sess_path)
    assert isinstance(loaded_sess, BlindReviewSessionExport)

    analysis = analyze_blind_review_study(
        pack=build.pack,
        manifest=build.manifest,
        session_paths=[sess_path],
    )
    assert analysis.correction_events == 1
    assert (
        analysis.arm_a_rules.reviewed_pairs_count
        + analysis.arm_b_frozen_model.reviewed_pairs_count
        == 1
    )
    assert (
        analysis.arm_a_rules.usable_positive_pairs
        + analysis.arm_b_frozen_model.usable_positive_pairs
        == 1
    )
    assert analysis.independent_adjudication_complete is False
    assert analysis.can_support_inference is False
    assert analysis.promotion_gate_status == "shadow_only"
    assert analysis.contrast.yield_p_value is None
    assert analysis.contrast.yield_ci_95 is None
    assert analysis.contrast.median_active_duration_p_value is None


def test_analysis_gates_practice_incomplete_adjudication_and_valid_prospective(
    tmp_path: Path,
) -> None:
    bundle_path = _make_bundle_file(tmp_path / "bundle.json")
    pilot_path = _make_pilot_labels(tmp_path / "pilot.jsonl", [(1, 2, "fam-pilot")])
    now = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)
    prods = _build_multi_component_products(num_components=6, start_id=9000, available_at=now)
    manifest = _make_capture_manifest(prods, captured_at=now, source_fetched_at=now)

    # Practice mode study with full independent adjudication still blocks inference.
    practice_build = build_blind_review_study(
        study_id="study-practice-01",
        study_mode="practice",
        budget_per_arm=3,
        capture_manifest=manifest,
        products=prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        as_of=now,
    )
    practice_events = [
        _make_event(
            event_id=f"adj-prac-{idx}",
            pack=practice_build.pack,
            pair_id=item.pair_id,
            decision="comparable_variant",
            reviewer_role="adjudicator",
            provenance="independent_adjudication",
            reviewer_id="adj-1",
            active_duration_ms=3000 + idx * 100,
        )
        for idx, item in enumerate(practice_build.pack.items)
    ]
    practice_analysis = analyze_blind_review_study(
        pack=practice_build.pack,
        manifest=practice_build.manifest,
        adjudication_events=practice_events,
    )
    assert practice_analysis.study_mode == "practice"
    assert practice_analysis.independent_adjudication_complete is True
    assert practice_analysis.can_support_inference is False
    assert "practice_mode_non_inferential" in practice_analysis.insufficiency_reasons
    assert practice_analysis.promotion_gate_status == "shadow_only"
    assert practice_analysis.contrast.yield_p_value is None
    assert practice_analysis.contrast.yield_ci_95 is None
    assert practice_analysis.contrast.permutation_method == "unavailable"

    # Prospective study with full independent adjudication across 3 components per arm.
    prosp_build = build_blind_review_study(
        study_id="study-prosp-exact",
        study_mode="prospective",
        cutoff_at=now - timedelta(hours=2),
        budget_per_arm=3,
        capture_manifest=manifest,
        products=prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        as_of=now,
    )
    prosp_map = {m.pair_id: m for m in prosp_build.manifest.item_mappings}
    op_events = []
    adj_events = []
    for idx, item in enumerate(prosp_build.pack.items):
        arm = prosp_map[item.pair_id].arm
        op_events.append(
            _make_event(
                event_id=f"op-{idx}",
                pack=prosp_build.pack,
                pair_id=item.pair_id,
                decision="comparable_variant",
                reviewer_role="operator",
                provenance="local_operator_review",
                active_duration_ms=5000 if arm == "arm_a_rules" else 3000,
            )
        )
        adj_decision: ReviewDecision = (
            "comparable_variant" if arm == "arm_b_frozen_model" else "different_variant"
        )
        adj_events.append(
            _make_event(
                event_id=f"adj-{idx}",
                pack=prosp_build.pack,
                pair_id=item.pair_id,
                decision=adj_decision,
                reviewer_role="adjudicator",
                provenance="independent_adjudication",
                reviewer_id="adj-1",
                active_duration_ms=None,
            )
        )

    op_session = BlindReviewSessionExport(
        study_id=prosp_build.pack.study_id,
        study_mode=prosp_build.pack.study_mode,
        cohort=prosp_build.pack.cohort,
        source_state_sha256=prosp_build.pack.source_state_sha256,
        pack_content_sha256=prosp_build.pack.pack_content_sha256,
        evaluator_manifest_sha256=prosp_build.pack.evaluator_manifest_sha256,
        session_status="completed",
        assigned_total=prosp_build.pack.total_assigned_items,
        completed_unique_pairs=len(op_events),
        started_at=now,
        exported_at=now + timedelta(minutes=10),
        events=tuple(op_events),
    )
    adj_jsonl = tmp_path / "adjudications.jsonl"
    adj_jsonl.write_text(
        "".join(ev.model_dump_json() + "\n" for ev in adj_events), encoding="utf-8"
    )

    out_analysis_path = tmp_path / "analysis.json"
    exact_analysis = analyze_blind_review_study(
        pack=prosp_build.pack,
        manifest=prosp_build.manifest,
        sessions=[op_session],
        adjudication_paths=[adj_jsonl],
        out_path=out_analysis_path,
    )
    assert out_analysis_path.is_file()
    assert exact_analysis.promotion_gate_status == "shadow_only"
    assert exact_analysis.independent_adjudication_complete is True
    assert exact_analysis.can_support_inference is True
    assert exact_analysis.insufficiency_reasons == ()
    assert exact_analysis.arm_a_rules.usable_comparable_yield == 0.0
    assert exact_analysis.arm_b_frozen_model.usable_comparable_yield == 1.0
    assert exact_analysis.contrast.delta_usable_comparable_yield == 1.0
    assert exact_analysis.contrast.delta_median_active_duration_ms == -2000.0
    assert exact_analysis.contrast.permutation_method == "exact"
    assert exact_analysis.contrast.permutation_count == 20
    assert exact_analysis.contrast.yield_p_value == pytest.approx(0.1)
    assert exact_analysis.contrast.yield_ci_95 == (1.0, 1.0)
    assert exact_analysis.contrast.median_active_duration_ci_95 == (-2000.0, -2000.0)

    # Missing timings across arms set duration p-value and CI to None without fabricating savings.
    untimed_op_events = [
        _make_event(
            event_id=f"op-untimed-{idx}",
            pack=prosp_build.pack,
            pair_id=item.pair_id,
            decision="comparable_variant",
            reviewer_role="operator",
            provenance="local_operator_review",
            active_duration_ms=None,
        )
        for idx, item in enumerate(prosp_build.pack.items)
    ]
    untimed_session = op_session.model_copy(update={"events": tuple(untimed_op_events)})
    untimed_analysis = analyze_blind_review_study(
        pack=prosp_build.pack,
        manifest=prosp_build.manifest,
        sessions=[untimed_session],
        adjudication_events=adj_events,
    )
    assert untimed_analysis.can_support_inference is True
    assert untimed_analysis.arm_a_rules.timed_coverage_rate == 0.0
    assert untimed_analysis.contrast.median_active_duration_p_value is None
    assert untimed_analysis.contrast.median_active_duration_ci_95 is None

    # > 16 components uses deterministic Monte Carlo permutation.
    large_prods = _build_multi_component_products(
        num_components=18, start_id=12000, available_at=now
    )
    large_manifest = _make_capture_manifest(large_prods, captured_at=now, source_fetched_at=now)
    large_build = build_blind_review_study(
        study_id="study-prosp-mc",
        study_mode="prospective",
        cutoff_at=now - timedelta(hours=2),
        budget_per_arm=9,
        capture_manifest=large_manifest,
        products=large_prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        as_of=now,
    )
    large_map = {m.pair_id: m for m in large_build.manifest.item_mappings}
    large_adj = [
        _make_event(
            event_id=f"adj-mc-{idx}",
            pack=large_build.pack,
            pair_id=item.pair_id,
            decision=(
                "comparable_variant"
                if large_map[item.pair_id].arm == "arm_b_frozen_model"
                else "different_variant"
            ),
            reviewer_role="adjudicator",
            provenance="independent_adjudication",
            reviewer_id="adj-1",
            active_duration_ms=3500,
        )
        for idx, item in enumerate(large_build.pack.items)
    ]
    mc_analysis = analyze_blind_review_study(
        pack=large_build.pack,
        manifest=large_build.manifest,
        adjudication_events=large_adj,
        n_permutations=200,
        n_bootstrap=100,
    )
    assert mc_analysis.can_support_inference is True
    assert mc_analysis.contrast.permutation_method == "monte_carlo"
    assert mc_analysis.contrast.permutation_count == 200
    assert mc_analysis.contrast.yield_p_value is not None


def test_real_frozen_bundle_integrity_and_capture_smoke(tmp_path: Path) -> None:
    verified = load_and_verify_frozen_bundle(DEFAULT_FROZEN_BUNDLE_PATH, verify_code_digests=True)
    assert verified.bundle.gate_status == "shadow_only"

    if DEFAULT_CAPTURE_DIR.is_dir() and DEFAULT_PILOT_LABELS_PATH.is_file():
        practice_ready = assess_study_readiness(
            study_mode="practice",
            capture_dir=DEFAULT_CAPTURE_DIR,
            bundle_path=DEFAULT_FROZEN_BUNDLE_PATH,
            pilot_labels_path=DEFAULT_PILOT_LABELS_PATH,
            verify_code_digests=True,
            require_fresh_capture=False,
            max_capture_age_days=3650,
            budget_per_arm=6,
        )
        assert practice_ready.ready is True

        built = build_blind_review_study(
            study_id="smoke-practice-real-capture",
            study_mode="practice",
            budget_per_arm=6,
            capture_dir=DEFAULT_CAPTURE_DIR,
            bundle_path=DEFAULT_FROZEN_BUNDLE_PATH,
            pilot_labels_path=DEFAULT_PILOT_LABELS_PATH,
            verify_code_digests=True,
            require_fresh_capture=False,
            max_capture_age_days=3650,
            out_dir=tmp_path / "real_smoke",
        )
        assert built.pack.total_assigned_items == 12
        assert_pack_is_blinded(json.loads(built.pack_path.read_text(encoding="utf-8")))  # type: ignore[union-attr]
        score_cohort_pair(
            verified.bundle,
            _make_product(
                1, code="0001", name="Test Cola 355 ml", brand="Test", family_id="f1"
            ),
            _make_product(
                2, code="0002", name="Test Cola 330 ml", brand="Test", family_id="f1"
            ),
        )


def test_arm_b_routing_priority_and_confirmed_successor_evidence_gates(tmp_path: Path) -> None:
    bundle_path = _make_bundle_file(tmp_path / "bundle.json", frozen_threshold=0.50)
    pilot_path = _make_pilot_labels(tmp_path / "pilot.jsonl", [(1, 2, "fam-pilot")])
    now = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)

    # Create 4 components so Arm B gets >= 2 components with differing unit compatibility.
    prods = _build_multi_component_products(
        num_components=4, pairs_per_component=3, start_id=14000, available_at=now
    )
    # Add incompatible unit pair inside component 14000 (ml vs g -> abstain_unresolved).
    incompat_l = _make_product(
        15000,
        code="5550000001",
        name="UnitClash FizzDrink Special 355 ml",
        brand="UnitClash",
        family_id="fam-unitclash",
        quantity_raw="355 ml",
        normalized_quantity=355.0,
        base_unit="ml",
        available_at=now,
    )
    incompat_r = _make_product(
        15001,
        code="5550000002",
        name="UnitClash FizzDrink Special 355 g",
        brand="UnitClash",
        family_id="fam-unitclash",
        quantity_raw="355 g",
        normalized_quantity=355.0,
        base_unit="g",
        available_at=now,
    )
    prods.extend([incompat_l, incompat_r])
    manifest = _make_capture_manifest(prods, captured_at=now, source_fetched_at=now)

    # Build with min_components_per_arm=2 so we test analysis blocking on < 3 components too.
    built = build_blind_review_study(
        study_id="study-priority-gate",
        study_mode="prospective",
        cutoff_at=now - timedelta(hours=2),
        budget_per_arm=2,
        capture_manifest=manifest,
        products=prods,
        bundle_path=bundle_path,
        pilot_labels_path=pilot_path,
        as_of=now,
        min_components_per_arm=2,
    )
    arm_b_maps = sorted(
        [m for m in built.manifest.item_mappings if m.arm == "arm_b_frozen_model"],
        key=lambda m: m.arm_rank,
    )
    rank_map = {
        "priority_review": 0,
        "review_needed": 1,
        "low_priority": 2,
        "abstain_unresolved": 3,
    }
    assert [rank_map[m.decision_state] for m in arm_b_maps if m.decision_state] == sorted(
        rank_map[m.decision_state] for m in arm_b_maps if m.decision_state
    )

    # Analysis with < 3 components per arm refuses to emit inferential p-values or CIs.
    adj_events = [
        _make_event(
            event_id=f"adj-small-{idx}",
            pack=built.pack,
            pair_id=item.pair_id,
            decision="comparable_variant",
            reviewer_role="adjudicator",
            provenance="independent_adjudication",
            reviewer_id="adj-1",
        )
        for idx, item in enumerate(built.pack.items)
    ]
    small_analysis = analyze_blind_review_study(
        pack=built.pack,
        manifest=built.manifest,
        adjudication_events=adj_events,
    )
    assert small_analysis.independent_adjudication_complete is True
    assert small_analysis.can_support_inference is False
    assert "insufficient_components_per_arm" in small_analysis.insufficiency_reasons
    assert small_analysis.contrast.yield_p_value is None
    assert small_analysis.contrast.yield_ci_95 is None

    # Unverified confirmed_successor is rejected against empty/unmatched evidence registry.
    item0 = built.pack.items[0]
    bad_succ = _make_event(
        event_id="adj-bad-succ",
        pack=built.pack,
        pair_id=item0.pair_id,
        decision="confirmed_successor",
        reviewer_role="adjudicator",
        provenance="independent_adjudication",
        reviewer_id="adj-1",
        evidence_case_id="case-missing",
        evidence_confirmed=True,
    )
    with pytest.raises(ReviewStudyAnalysisError) as ev_exc:
        analyze_blind_review_study(
            pack=built.pack,
            manifest=built.manifest,
            adjudication_events=[bad_succ],
            evidence_registry={"is_synthetic": False, "cases": []},
        )
    assert ev_exc.value.code == "missing_evidence_case"

    # Unassigned pair_id in event is rejected cleanly.
    unassigned = ReviewEvent(
        event_id="ev-unassigned",
        pair_id="1::2",
        left_product_id=1,
        right_product_id=2,
        source_artifact_id=f"{built.pack.cohort}:{built.pack.pack_content_sha256[:12]}",
        source_artifact_sha256=built.pack.pack_content_sha256,
        source_state_sha256=built.pack.source_state_sha256,
        source_links=(
            "https://world.openfoodfacts.org/product/111",
            "https://world.openfoodfacts.org/product/222",
        ),
        decision="comparable_variant",
        reviewer_id="op-1",
        reviewer_role="operator",
        rationale="Attempt to inject an event for an unassigned pair.",
        recorded_at=now,
        provenance="local_operator_review",
    )
    with pytest.raises(ReviewStudyAnalysisError) as un_exc:
        analyze_blind_review_study(
            pack=built.pack,
            manifest=built.manifest,
            adjudication_events=[unassigned],
        )
    assert un_exc.value.code == "unassigned_pair_event"

