"""Tests for prospective matching evaluation manifest, exclusions, and blocking recall audit."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from services.ml.matching.cohort import COHORT_ID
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
    EvaluationPolicy,
    ProspectiveEvaluationError,
    build_prospective_manifest,
    compute_blocking_recall_audit,
    compute_feature_schema_sha256,
    evaluate_brand_block_predicate,
    load_prospective_manifest,
    run_prospective_evaluation,
    save_prospective_manifest,
    verify_prospective_manifest,
)
from services.ml.matching.review_events import ReviewEvent
from services.ml.matching.schema import CohortProduct

_PILOT_STATE_SHA = "a" * 64
_PROSPECTIVE_STATE_SHA = "d" * 64
_PROSPECTIVE_ART_SHA = "e" * 64


@pytest.mark.parametrize(
    ("clock", "code"),
    [
        ("unknown", "unknown_product_availability"),
        ("naive", "unknown_product_availability"),
        ("future_product", "future_product_availability"),
        ("future_event", "future_review_event"),
    ],
)
def test_temporal_guard_prospective_runner_rejects_unproved_clocks(
    tmp_path: Path, clock: str, code: str
) -> None:
    bundle_path = _make_test_bundle(tmp_path / "bundle.json")
    now = datetime(2026, 12, 12, 1, 0, tzinfo=UTC)
    manifest = build_prospective_manifest(
        manifest_id="temporal-prospective",
        source_state_sha256=_PILOT_STATE_SHA,
        bundle_path=bundle_path,
        pilot_labels_path=DEFAULT_PILOT_LABELS_PATH,
        created_at=datetime(2026, 12, 6, 10, 0, tzinfo=UTC),
        cutoff_at=datetime(2026, 12, 7, 0, 0, tzinfo=UTC),
    )
    left = _make_prospective_product(90001, family_id="temporal-fresh")
    right = _make_prospective_product(90002, family_id="temporal-fresh")
    if clock == "unknown":
        left = left.model_copy(update={"available_at": None})
    elif clock == "naive":
        left = left.model_copy(update={"available_at": datetime(2026, 12, 10)})
    elif clock == "future_product":
        left = left.model_copy(update={"available_at": now + timedelta(seconds=1)})
    event = _make_adjudicated_event("temporal-adj", left, right)
    if clock == "future_event":
        event = event.model_copy(update={"recorded_at": now + timedelta(seconds=1)})
    with pytest.raises(ProspectiveEvaluationError) as exc:
        run_prospective_evaluation(
            manifest, post_cutoff_products=[left, right], post_cutoff_events=[event],
            prospective_state_sha256=_PROSPECTIVE_STATE_SHA,
            bundle_path=bundle_path, as_of=now,
        )
    assert exc.value.code == code


def _make_test_bundle(path: Path) -> Path:
    placeholder = "0" * 64
    split_assignments = {
        "train_tune": ("1::2",),
        "calibration": (),
        "final_test": (),
        "unknown_excluded": (),
    }
    code_digests = {rel: "a" * 64 for rel in FEATURE_CODE_PATHS}
    n_feat = len(FEATURE_NAMES)
    bundle = FrozenModelBundle(
        bundle_id="test-prosp-logreg-v1",
        model_version="logreg-l2-c0.05-v1",
        cohort=COHORT_ID,
        feature_version=FEATURE_VERSION,
        feature_names=FEATURE_NAMES,
        feature_schema_sha256=compute_feature_schema_sha256(FEATURE_NAMES),
        scaler_mean=(0.0,) * n_feat,
        scaler_scale=(1.0,) * n_feat,
        coefficients=(0.5,) * n_feat,
        intercept=-1.0,
        frozen_threshold=0.7,
        gate_status="shadow_only",
        gate_reasons=("test_shadow_only",),
        provenance=ModelBundleProvenance(
            trained_at=datetime(2026, 12, 6, 0, 0, tzinfo=UTC),
            cohort=COHORT_ID,
            data_version="test-cohort",
            label_version="us-beverages-pilot-v1",
            source_state_sha256=_PILOT_STATE_SHA,
            cohort_sha256="b" * 64,
            labels_sha256="c" * 64,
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
                "sklearn_version": "test-fixture",
                "numpy_version": "test-fixture",
                "platform": "test",
            },
            hyperparameters={"best_c": 0.05},
            pilot_diagnostics=PilotModelDiagnostics(
                train_tune_pairs=1,
                calibration_pairs=1,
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
    params_sha = compute_bundle_model_parameters_sha256(bundle)
    bundle = bundle.model_copy(update={"model_parameters_sha256": params_sha})
    content_sha = compute_bundle_content_sha256(bundle)
    bundle = bundle.model_copy(update={"bundle_content_sha256": content_sha})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(bundle.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def _make_prospective_product(
    pid: int,
    *,
    family_id: str,
    norm_brand: str = "freshbrand",
    brand: str = "FreshBrand",
    name: str = "Sparkling Citrus Water",
    available_at: datetime | None = None,
) -> CohortProduct:
    return CohortProduct(
        product_id=pid,
        code=f"0099880{pid:06d}",
        product_name=name,
        brands=brand,
        normalized_brand=norm_brand,
        family_id=family_id,
        categories_tags=("en:beverages",),
        quantity_raw="355 ml",
        normalized_quantity=355.0,
        base_unit="ml",
        us_price_count=1,
        snapshot_sha256=_PROSPECTIVE_STATE_SHA,
        available_at=available_at or datetime(2026, 12, 10, 0, 0, tzinfo=UTC),
    )


def _make_adjudicated_event(
    event_id: str,
    left: CohortProduct,
    right: CohortProduct,
    *,
    decision: str = "comparable_variant",
    reviewer_role: str = "adjudicator",
    provenance: str = "independent_adjudication",
    recorded_at: datetime | None = None,
) -> ReviewEvent:
    return ReviewEvent(
        schema_version=1,
        event_id=event_id,
        pair_id=f"{left.product_id}::{right.product_id}",
        left_product_id=left.product_id,
        right_product_id=right.product_id,
        source_artifact_id="prospective-cohort-v2",
        source_artifact_sha256=_PROSPECTIVE_ART_SHA,
        source_state_sha256=_PROSPECTIVE_STATE_SHA,
        source_links=(
            f"https://world.openfoodfacts.org/product/{left.code}",
            f"https://world.openfoodfacts.org/product/{right.code}",
        ),
        decision=decision,  # type: ignore[arg-type]
        reviewer_id="adj-1",
        reviewer_role=reviewer_role,  # type: ignore[arg-type]
        rationale="Independent post-cutoff adjudication.",
        recorded_at=recorded_at or datetime(2026, 12, 12, 0, 0, tzinfo=UTC),
        provenance=provenance,  # type: ignore[arg-type]
    )


def test_manifest_freezes_pilot_exclusions_and_detects_tampering(tmp_path: Path) -> None:
    bundle_path = _make_test_bundle(tmp_path / "bundle.json")
    created = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    cutoff = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    manifest = build_prospective_manifest(
        manifest_id="m2-prospective-v2",
        source_state_sha256=_PILOT_STATE_SHA,
        bundle_path=bundle_path,
        pilot_labels_path=DEFAULT_PILOT_LABELS_PATH,
        created_at=created,
        cutoff_at=cutoff,
    )
    assert manifest.schema_version == 2
    assert manifest.model_bundle_sha256 is not None
    assert manifest.model_parameters_sha256 is not None
    assert manifest.feature_implementation_sha256 is not None
    assert manifest.score_kind == "uncalibrated_logistic_score"

    digest = verify_prospective_manifest(
        manifest,
        pilot_labels_path=DEFAULT_PILOT_LABELS_PATH,
        bundle_path=bundle_path,
    )
    manifest_path = tmp_path / "manifest.json"
    save_prospective_manifest(manifest_path, manifest)
    reloaded = load_prospective_manifest(manifest_path)
    assert reloaded.manifest_sha256() == digest
    assert 1018886 in reloaded.inspected_product_ids
    assert "fam-139402" in reloaded.inspected_family_ids

    # Parameter drift or incomplete pilot exclusion fails verification.
    tampered = reloaded.model_copy(update={"frozen_threshold": 0.55})
    with pytest.raises(ProspectiveEvaluationError) as drift:
        verify_prospective_manifest(tampered, expected_manifest_sha256=digest)
    assert drift.value.code == "manifest_hash_mismatch"

    omitted = reloaded.model_copy(update={"inspected_family_ids": ("fam-only-one",)})
    with pytest.raises(ProspectiveEvaluationError) as missing_exc:
        verify_prospective_manifest(omitted, pilot_labels_path=DEFAULT_PILOT_LABELS_PATH)
    assert missing_exc.value.code == "incomplete_pilot_exclusions"

    # Mutating bundle file bytes triggers bundle_hash_mismatch against manifest.
    mutated_bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    mutated_bundle["intercept"] = -0.5
    bad_bundle_path = tmp_path / "bad_bundle.json"
    bad_bundle_path.write_text(json.dumps(mutated_bundle), encoding="utf-8")
    with pytest.raises(ProspectiveEvaluationError) as bad_bundle_exc:
        verify_prospective_manifest(reloaded, bundle_path=bad_bundle_path)
    assert bad_bundle_exc.value.code == "model_parameters_hash_mismatch"


def test_prospective_runner_returns_blocked_when_post_cutoff_data_absent(tmp_path: Path) -> None:
    manifest = build_prospective_manifest(
        manifest_id="m2-prospective-v2",
        source_state_sha256=_PILOT_STATE_SHA,
        bundle_path=DEFAULT_FROZEN_BUNDLE_PATH,
        created_at=datetime(2026, 12, 6, 10, 0, tzinfo=UTC),
        cutoff_at=datetime(2026, 12, 7, 0, 0, tzinfo=UTC),
    )
    res = run_prospective_evaluation(manifest, bundle_path=DEFAULT_FROZEN_BUNDLE_PATH)
    assert res.status == "blocked"
    assert res.certified_evaluation is False
    assert "missing_prospective_state_sha256" in res.block_reasons
    assert "missing_post_cutoff_products" in res.block_reasons
    assert "missing_post_cutoff_review_events" in res.block_reasons


def test_prospective_runner_rejects_inspected_pilot_reuse_and_reshuffling(tmp_path: Path) -> None:
    bundle_path = _make_test_bundle(tmp_path / "bundle.json")
    created = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    cutoff = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    manifest = build_prospective_manifest(
        manifest_id="m2-prospective-v2",
        source_state_sha256=_PILOT_STATE_SHA,
        bundle_path=bundle_path,
        created_at=created,
        cutoff_at=cutoff,
    )
    fresh_l = _make_prospective_product(9000001, family_id="fam-prosp-1")
    fresh_r = _make_prospective_product(9000002, family_id="fam-prosp-1")
    ev = _make_adjudicated_event("ev-p1", fresh_l, fresh_r)

    # Rejects reshuffling the same source_state_sha256 from the pilot.
    with pytest.raises(ProspectiveEvaluationError) as reshuffle:
        run_prospective_evaluation(
            manifest,
            post_cutoff_products=[fresh_l, fresh_r],
            post_cutoff_events=[ev],
            prospective_state_sha256=_PILOT_STATE_SHA,
            bundle_path=bundle_path,
        )
    assert reshuffle.value.code == "pilot_state_reuse"

    # Rejects reusing an inspected pilot product_id.
    leaked_prod = _make_prospective_product(
        manifest.inspected_product_ids[0], family_id="fam-prosp-9"
    )
    with pytest.raises(ProspectiveEvaluationError) as prod_leak:
        run_prospective_evaluation(
            manifest,
            post_cutoff_products=[leaked_prod, fresh_r],
            post_cutoff_events=[ev],
            prospective_state_sha256=_PROSPECTIVE_STATE_SHA,
            bundle_path=bundle_path,
        )
    assert prod_leak.value.code == "inspected_pilot_product_reuse"

    # Rejects reusing an inspected pilot family_id.
    leaked_fam = _make_prospective_product(9000003, family_id=manifest.inspected_family_ids[0])
    with pytest.raises(ProspectiveEvaluationError) as fam_leak:
        run_prospective_evaluation(
            manifest,
            post_cutoff_products=[leaked_fam, fresh_r],
            post_cutoff_events=[ev],
            prospective_state_sha256=_PROSPECTIVE_STATE_SHA,
            bundle_path=bundle_path,
        )
    assert fam_leak.value.code == "inspected_pilot_family_reuse"

    # Rejects pre-cutoff capture timestamp.
    pre_cutoff_prod = _make_prospective_product(
        9000004,
        family_id="fam-prosp-2",
        available_at=cutoff - timedelta(hours=1),
    )
    with pytest.raises(ProspectiveEvaluationError) as pre_cut:
        run_prospective_evaluation(
            manifest,
            post_cutoff_products=[pre_cutoff_prod, fresh_r],
            post_cutoff_events=[ev],
            prospective_state_sha256=_PROSPECTIVE_STATE_SHA,
            bundle_path=bundle_path,
        )
    assert pre_cut.value.code == "pre_cutoff_product_capture"


def test_blocking_predicate_separated_from_discovery_source_and_denominator_limits() -> None:
    p1 = _make_prospective_product(9100001, family_id="fam-b1", norm_brand="sunsettea")
    p2 = _make_prospective_product(9100002, family_id="fam-b1", norm_brand="sunsettea")
    p3 = _make_prospective_product(9100003, family_id="fam-b2", norm_brand="sunsettea")
    p4 = _make_prospective_product(9100004, family_id="fam-b2", norm_brand="sunsetteaco")

    assert evaluate_brand_block_predicate(p1.normalized_brand, p2.normalized_brand) is True
    assert evaluate_brand_block_predicate(p3.normalized_brand, p4.normalized_brand) is False

    # Pair discovered via manual_probe can still pass brand_block predicate.
    audit_selected = compute_blocking_recall_audit(
        [
            (p1, p2, "manual_probe", True),
            (p3, p4, "outside_block_upc_prefix", True),
            (p1, p4, "outside_block_title_shingle", False),
        ],
        denominator_kind="selected_probe_positives",
    )
    assert audit_selected.blocking_predicate == "brand_block"
    assert audit_selected.positives_total == 2
    assert audit_selected.positives_passing_predicate == 1
    assert audit_selected.conditional_recall == 0.5
    assert audit_selected.by_discovery_source["manual_probe"]["passes_brand_block_predicate"] == 1
    assert audit_selected.blind_general_recall_measurable is False

    audit_blind = compute_blocking_recall_audit(
        [(p1, p2, "brand_block", True)],
        denominator_kind="blind_independent_sample",
    )
    assert audit_blind.blind_general_recall_measurable is True


def test_prospective_runner_blocks_local_only_and_evaluates_with_frozen_bundle(
    tmp_path: Path,
) -> None:
    bundle_path = _make_test_bundle(tmp_path / "bundle.json")
    created = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    cutoff = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    policy = EvaluationPolicy(min_prospective_pairs=2, min_prospective_families=2)
    manifest = build_prospective_manifest(
        manifest_id="m2-prospective-v2",
        source_state_sha256=_PILOT_STATE_SHA,
        bundle_path=bundle_path,
        created_at=created,
        cutoff_at=cutoff,
        evaluation_policy=policy,
    )

    p1 = _make_prospective_product(
        9200001, family_id="fam-pr-1", norm_brand="alpha", name="Alpha Cola"
    )
    p2 = _make_prospective_product(
        9200002, family_id="fam-pr-1", norm_brand="alpha", name="Alpha Cola"
    )
    p3 = _make_prospective_product(
        9200003, family_id="fam-pr-2", norm_brand="beta", name="Beta Peach Soda"
    )
    p4 = _make_prospective_product(
        9200004, family_id="fam-pr-2", norm_brand="betaco", name="Other Mango Drink"
    )
    p5 = _make_prospective_product(9200005, family_id="fam-pr-3", norm_brand="gamma")
    p6 = _make_prospective_product(9200006, family_id="fam-pr-3", norm_brand="gamma")

    # Local operator reviews alone cannot pass independent adjudication gate.
    local_only = _make_adjudicated_event(
        "ev-local-1",
        p1,
        p2,
        reviewer_role="operator",
        provenance="local_operator_review",
    )
    blocked_local = run_prospective_evaluation(
        manifest,
        post_cutoff_products=[p1, p2],
        post_cutoff_events=[local_only],
        prospective_state_sha256=_PROSPECTIVE_STATE_SHA,
        prospective_artifact_sha256=_PROSPECTIVE_ART_SHA,
        bundle_path=bundle_path,
    )
    assert blocked_local.status == "blocked"
    assert blocked_local.certified_evaluation is False
    assert "missing_independent_adjudication" in blocked_local.block_reasons
    assert blocked_local.local_operator_only_pairs == 1

    # Valid independent adjudications plus one unknown pair (excluded from binary denominator).
    adj1 = _make_adjudicated_event("ev-adj-1", p1, p2, decision="comparable_variant")
    adj2 = _make_adjudicated_event("ev-adj-2", p3, p4, decision="different_variant")
    adj3 = _make_adjudicated_event("ev-adj-3", p5, p6, decision="unknown")

    # Caller-supplied unbound pair_scores dictionary must be rejected.
    with pytest.raises(ProspectiveEvaluationError) as unbound_exc:
        run_prospective_evaluation(
            manifest,
            post_cutoff_products=[p1, p2, p3, p4, p5, p6],
            post_cutoff_events=[adj1, adj2, adj3],
            prospective_state_sha256=_PROSPECTIVE_STATE_SHA,
            prospective_artifact_sha256=_PROSPECTIVE_ART_SHA,
            bundle_path=bundle_path,
            pair_scores={adj1.pair_id: 0.91, adj2.pair_id: 0.15},
        )
    assert unbound_exc.value.code == "unbound_caller_scores_forbidden"

    # Missing bundle on v2 manifest blocks cleanly rather than evaluating.
    blocked_no_bundle = run_prospective_evaluation(
        manifest,
        post_cutoff_products=[p1, p2, p3, p4, p5, p6],
        post_cutoff_events=[adj1, adj2, adj3],
        prospective_state_sha256=_PROSPECTIVE_STATE_SHA,
        prospective_artifact_sha256=_PROSPECTIVE_ART_SHA,
        bundle_path=None,
    )
    assert blocked_no_bundle.status == "blocked"
    assert blocked_no_bundle.certified_evaluation is False
    assert "missing_frozen_bundle" in blocked_no_bundle.block_reasons

    # Legacy v1 manifest inspects cleanly without fabricated hashes and stays blocked.
    legacy_v1 = build_prospective_manifest(
        manifest_id="m2-legacy-v1",
        source_state_sha256=_PILOT_STATE_SHA,
        model_version="hist-gbdt-shallow-v1",
        frozen_threshold=0.7,
        label_version="us-beverages-pilot-v1",
        created_at=created,
        cutoff_at=cutoff,
        evaluation_policy=policy,
        schema_version=1,
    )
    legacy_path = tmp_path / "legacy_v1.json"
    save_prospective_manifest(legacy_path, legacy_v1)
    reloaded_v1 = load_prospective_manifest(legacy_path)
    assert reloaded_v1.schema_version == 1
    assert reloaded_v1.model_bundle_sha256 is None
    blocked_v1 = run_prospective_evaluation(
        reloaded_v1,
        post_cutoff_products=[p1, p2, p3, p4, p5, p6],
        post_cutoff_events=[adj1, adj2, adj3],
        prospective_state_sha256=_PROSPECTIVE_STATE_SHA,
        prospective_artifact_sha256=_PROSPECTIVE_ART_SHA,
    )
    assert blocked_v1.status == "blocked"
    assert blocked_v1.certified_evaluation is False
    assert "legacy_manifest_missing_frozen_bundle_provenance" in blocked_v1.block_reasons

    # Certified evaluation loads the verified frozen bundle and scores deterministically.
    evaluated = run_prospective_evaluation(
        manifest,
        post_cutoff_products=[p1, p2, p3, p4, p5, p6],
        post_cutoff_events=[adj1, adj2, adj3],
        prospective_state_sha256=_PROSPECTIVE_STATE_SHA,
        prospective_artifact_sha256=_PROSPECTIVE_ART_SHA,
        bundle_path=bundle_path,
        pair_discovery_sources={
            adj1.pair_id: "manual_probe",
            adj2.pair_id: "outside_block_upc_prefix",
        },
    )
    assert evaluated.cohort == COHORT_ID
    assert evaluated.manifest_schema_version == 2
    assert evaluated.status == "evaluated"
    assert evaluated.certified_evaluation is True
    assert evaluated.bundle_id == manifest.bundle_id
    assert evaluated.model_bundle_sha256 == manifest.model_bundle_sha256
    assert evaluated.score_kind == "uncalibrated_logistic_score"
    assert evaluated.brier_score is None
    assert evaluated.log_loss is None
    assert evaluated.resolved_binary_pairs == 2
    assert evaluated.unknown_pairs == 1
    assert evaluated.average_precision is not None
    frozen_bundle = load_and_verify_frozen_bundle(bundle_path).bundle
    assert score_cohort_pair(frozen_bundle, p1, p2) > score_cohort_pair(frozen_bundle, p3, p4)
    assert evaluated.average_precision == 1.0
    assert evaluated.blocking_recall_audit is not None
    assert evaluated.blocking_recall_audit.conditional_recall == 1.0
    assert evaluated.blocking_recall_audit.blind_general_recall_measurable is False
