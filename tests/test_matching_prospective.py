"""Tests for prospective matching evaluation manifest, exclusions, and blocking recall audit."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from services.ml.matching.cohort import COHORT_ID
from services.ml.matching.prospective_eval import (
    DEFAULT_PILOT_LABELS_PATH,
    EvaluationPolicy,
    ProspectiveEvaluationError,
    build_prospective_manifest,
    compute_blocking_recall_audit,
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
    created = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    cutoff = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    manifest = build_prospective_manifest(
        manifest_id="m2-prospective-v1",
        source_state_sha256=_PILOT_STATE_SHA,
        model_version="hist-gbdt-shallow-v1",
        frozen_threshold=0.7,
        label_version="us-beverages-pilot-v1",
        pilot_labels_path=DEFAULT_PILOT_LABELS_PATH,
        created_at=created,
        cutoff_at=cutoff,
    )
    digest = verify_prospective_manifest(manifest, pilot_labels_path=DEFAULT_PILOT_LABELS_PATH)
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


def test_prospective_runner_returns_blocked_when_post_cutoff_data_absent() -> None:
    manifest = build_prospective_manifest(
        manifest_id="m2-prospective-v1",
        source_state_sha256=_PILOT_STATE_SHA,
        model_version="hist-gbdt-shallow-v1",
        frozen_threshold=0.7,
        label_version="us-beverages-pilot-v1",
        created_at=datetime(2026, 12, 6, 10, 0, tzinfo=UTC),
        cutoff_at=datetime(2026, 12, 7, 0, 0, tzinfo=UTC),
    )
    res = run_prospective_evaluation(manifest)
    assert res.status == "blocked"
    assert "missing_prospective_state_sha256" in res.block_reasons
    assert "missing_post_cutoff_products" in res.block_reasons
    assert "missing_post_cutoff_review_events" in res.block_reasons


def test_prospective_runner_rejects_inspected_pilot_reuse_and_reshuffling() -> None:
    created = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    cutoff = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    manifest = build_prospective_manifest(
        manifest_id="m2-prospective-v1",
        source_state_sha256=_PILOT_STATE_SHA,
        model_version="hist-gbdt-shallow-v1",
        frozen_threshold=0.7,
        label_version="us-beverages-pilot-v1",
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


def test_prospective_runner_blocks_local_only_and_evaluates_adjudicated_set() -> None:
    created = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    cutoff = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)
    policy = EvaluationPolicy(min_prospective_pairs=2, min_prospective_families=2)
    manifest = build_prospective_manifest(
        manifest_id="m2-prospective-v1",
        source_state_sha256=_PILOT_STATE_SHA,
        model_version="hist-gbdt-shallow-v1",
        frozen_threshold=0.7,
        label_version="us-beverages-pilot-v1",
        created_at=created,
        cutoff_at=cutoff,
        evaluation_policy=policy,
    )

    p1 = _make_prospective_product(9200001, family_id="fam-pr-1", norm_brand="alpha")
    p2 = _make_prospective_product(9200002, family_id="fam-pr-1", norm_brand="alpha")
    p3 = _make_prospective_product(9200003, family_id="fam-pr-2", norm_brand="beta")
    p4 = _make_prospective_product(9200004, family_id="fam-pr-2", norm_brand="betaco")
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
    )
    assert blocked_local.status == "blocked"
    assert "missing_independent_adjudication" in blocked_local.block_reasons
    assert blocked_local.local_operator_only_pairs == 1

    # Valid independent adjudications plus one unknown pair (excluded from binary denominator).
    adj1 = _make_adjudicated_event("ev-adj-1", p1, p2, decision="comparable_variant")
    adj2 = _make_adjudicated_event("ev-adj-2", p3, p4, decision="different_variant")
    adj3 = _make_adjudicated_event("ev-adj-3", p5, p6, decision="unknown")
    scores = {adj1.pair_id: 0.91, adj2.pair_id: 0.15}
    evaluated = run_prospective_evaluation(
        manifest,
        post_cutoff_products=[p1, p2, p3, p4, p5, p6],
        post_cutoff_events=[adj1, adj2, adj3],
        prospective_state_sha256=_PROSPECTIVE_STATE_SHA,
        prospective_artifact_sha256=_PROSPECTIVE_ART_SHA,
        pair_scores=scores,
        pair_discovery_sources={
            adj1.pair_id: "manual_probe",
            adj2.pair_id: "outside_block_upc_prefix",
        },
    )
    assert evaluated.cohort == COHORT_ID
    assert evaluated.status == "evaluated"
    assert evaluated.resolved_binary_pairs == 2
    assert evaluated.unknown_pairs == 1
    assert evaluated.average_precision == 1.0
    assert evaluated.blocking_recall_audit is not None
    assert evaluated.blocking_recall_audit.conditional_recall == 1.0
    assert evaluated.blocking_recall_audit.blind_general_recall_measurable is False
