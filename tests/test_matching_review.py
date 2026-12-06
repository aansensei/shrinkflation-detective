"""Tests for append-only review events, authority boundaries, staleness, and evidence guards."""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from services.ingestion.quantity_evidence import (
    DEFAULT_REGISTRY_PATH,
    load_and_validate_registry,
    validate_registry_payload,
)
from services.ml.matching.review_events import (
    ReviewEvent,
    ReviewEventError,
    ReviewLog,
    export_review_bundle_json,
    import_review_bundle_json,
    load_review_log_jsonl,
    save_review_log_jsonl,
)

_ART_SHA = "a" * 64
_STATE_SHA = "b" * 64
_OTHER_SHA = "c" * 64


def _make_event(
    event_id: str = "ev-1",
    *,
    left_id: int = 10,
    right_id: int = 20,
    pair_id: str | None = None,
    decision: str = "comparable_variant",
    reviewer_id: str = "op-alice",
    reviewer_role: str = "operator",
    provenance: str = "local_operator_review",
    rationale: str = "Same brand and flavor; missing size on right.",
    supersedes_event_id: str | None = None,
    artifact_sha: str = _ART_SHA,
    state_sha: str = _STATE_SHA,
    source_links: tuple[str, str] = (
        "https://world.openfoodfacts.org/product/0012000001010",
        "https://world.openfoodfacts.org/product/0012000002020",
    ),
    active_duration_ms: int | None = 12_500,
    evidence_case_id: str | None = None,
    evidence_confirmed: bool | None = None,
) -> ReviewEvent:
    return ReviewEvent(
        schema_version=1,
        event_id=event_id,
        pair_id=pair_id or f"{left_id}::{right_id}",
        left_product_id=left_id,
        right_product_id=right_id,
        source_artifact_id="US:en:beverages@hist-gbdt-shallow-v1",
        source_artifact_sha256=artifact_sha,
        source_state_sha256=state_sha,
        source_links=source_links,
        decision=decision,  # type: ignore[arg-type]
        reviewer_id=reviewer_id,
        reviewer_role=reviewer_role,  # type: ignore[arg-type]
        rationale=rationale,
        recorded_at=datetime(2026, 12, 6, 10, 0, tzinfo=UTC),
        supersedes_event_id=supersedes_event_id,
        provenance=provenance,  # type: ignore[arg-type]
        active_duration_ms=active_duration_ms,
        evidence_case_id=evidence_case_id,
        evidence_confirmed=evidence_confirmed,
    )


def test_event_schema_rejects_bad_urls_naive_timestamps_and_role_mismatch() -> None:
    with pytest.raises(ValidationError):
        _make_event(
            source_links=(
                "https://world.openfoodfacts.org.attacker.test/product/001",
                "https://world.openfoodfacts.org/product/002",
            )
        )

    with pytest.raises(ValidationError):
        ReviewEvent(
            schema_version=1,
            event_id="ev-naive",
            pair_id="10::20",
            left_product_id=10,
            right_product_id=20,
            source_artifact_id="art-1",
            source_artifact_sha256=_ART_SHA,
            source_state_sha256=_STATE_SHA,
            source_links=(
                "https://world.openfoodfacts.org/product/001",
                "https://world.openfoodfacts.org/product/002",
            ),
            decision="unknown",
            reviewer_id="op-alice",
            reviewer_role="operator",
            rationale="Missing timezone should be rejected.",
            recorded_at=datetime(2026, 12, 6, 10, 0),
            provenance="local_operator_review",
        )

    with pytest.raises(ValidationError):
        _make_event(reviewer_role="operator", provenance="independent_adjudication")


def test_idempotent_replay_and_conflicting_duplicate_rejection() -> None:
    log = ReviewLog()
    ev1 = _make_event("ev-1")
    assert log.append(ev1) == "appended"
    assert log.append(_make_event("ev-1")) == "idempotent_replay"
    assert len(log.events) == 1

    with pytest.raises(ReviewEventError) as exc_info:
        log.append(_make_event("ev-1", decision="different_variant"))
    assert exc_info.value.code == "duplicate_event_conflict"


def test_explicit_supersession_chain_and_conflict_rejection() -> None:
    log = ReviewLog()
    ev1 = _make_event("ev-1", decision="comparable_variant")
    log.append(ev1)

    with pytest.raises(ReviewEventError) as missing_ref:
        log.append(_make_event("ev-missing", supersedes_event_id="does-not-exist"))
    assert missing_ref.value.code == "missing_supersedes_reference"

    with pytest.raises(ReviewEventError) as unlinked_conflict:
        log.append(_make_event("ev-2", decision="different_variant", supersedes_event_id=None))
    assert unlinked_conflict.value.code == "conflicting_correction_without_supersedes"

    ev2 = _make_event(
        "ev-2",
        decision="different_variant",
        rationale="Updated after reading flavor token.",
        supersedes_event_id="ev-1",
    )
    assert log.append(ev2) == "appended"

    with pytest.raises(ReviewEventError) as forked:
        log.append(_make_event("ev-3", decision="unknown", supersedes_event_id="ev-1"))
    assert forked.value.code == "forked_supersedes_conflict"

    resolved = log.resolve_pair("10::20")
    assert resolved.decision == "different_variant"
    assert resolved.is_comparable is False
    assert resolved.correction_count == 1
    assert resolved.history_event_ids == ("ev-1", "ev-2")
    # Original event in log remains immutable.
    assert log.events[0].decision == "comparable_variant"


def test_unresolved_outcomes_never_coerce_to_binary_truth() -> None:
    log = ReviewLog()
    log.append(_make_event("ev-u", left_id=1, right_id=2, decision="unknown"))
    log.append(_make_event("ev-s", left_id=3, right_id=4, decision="skip"))
    log.append(_make_event("ev-d", left_id=5, right_id=6, decision="disagreement"))

    for pid, expected in (("1::2", "unknown"), ("3::4", "skip"), ("5::6", "disagreement")):
        res = log.resolve_pair(pid)
        assert res.decision == expected
        assert res.is_comparable is None
        assert res.is_confirmed_successor is False

    summary = log.summarize()
    assert summary["comparable_true_pairs"] == 0
    assert summary["comparable_false_pairs"] == 0
    assert summary["unknown_pairs"] == 1
    assert summary["skip_pairs"] == 1
    assert summary["disagreement_pairs"] == 1


def test_changed_source_hashes_reject_append_and_mark_existing_stale() -> None:
    log = ReviewLog()
    ev1 = _make_event("ev-1", artifact_sha=_ART_SHA, state_sha=_STATE_SHA)
    log.append(ev1, expected_artifact_sha256=_ART_SHA, expected_state_sha256=_STATE_SHA)

    with pytest.raises(ReviewEventError) as stale_append:
        log.append(
            _make_event("ev-2", left_id=30, right_id=40, artifact_sha=_ART_SHA),
            expected_artifact_sha256=_OTHER_SHA,
        )
    assert stale_append.value.code == "stale_source_hash"

    resolved_stale = log.resolve_pair(
        "10::20",
        current_artifact_sha256=_OTHER_SHA,
        current_state_sha256=_STATE_SHA,
    )
    assert resolved_stale.is_stale is True
    assert resolved_stale.stale_reasons == ("artifact_sha256_mismatch",)
    assert log.events[0].source_artifact_sha256 == _ART_SHA


def test_authority_boundary_and_agent_suggestion_isolation() -> None:
    log = ReviewLog()
    log.append(
        _make_event(
            "ev-agent",
            decision="comparable_variant",
            reviewer_id="source-heuristic-bot",
            reviewer_role="agent_suggestion",
            provenance="source_metadata_suggestion",
        )
    )
    # Agent suggestion never becomes human decision.
    before_human = log.resolve_pair("10::20")
    assert before_human.active_event is None
    assert before_human.latest_agent_suggestion is not None
    assert before_human.decision is None

    # Two distinct reviewer names under local_operator_review never establish adjudication.
    log.append(_make_event("ev-op-1", reviewer_id="alice", decision="comparable_variant"))
    log.append(
        _make_event(
            "ev-op-2",
            reviewer_id="bob",
            decision="comparable_variant",
            supersedes_event_id="ev-op-1",
        )
    )
    after_ops = log.resolve_pair("10::20")
    assert after_ops.review_authority == "local_operator"
    assert after_ops.has_independent_adjudication is False
    assert after_ops.distinct_local_reviewer_ids == ("alice", "bob")

    # Agent suggestion cannot supersede human decision.
    with pytest.raises(ReviewEventError) as agent_override:
        log.append(
            _make_event(
                "ev-agent-2",
                reviewer_id="bot",
                reviewer_role="agent_suggestion",
                provenance="source_metadata_suggestion",
                supersedes_event_id="ev-op-2",
            )
        )
    assert agent_override.value.code == "agent_cannot_supersede_human"

    # External independent adjudication is distinct.
    log.append(
        _make_event(
            "ev-adj",
            reviewer_id="adjudicator-1",
            reviewer_role="adjudicator",
            provenance="independent_adjudication",
            decision="coexisting_package_size",
            supersedes_event_id="ev-op-2",
        )
    )
    adjudicated = log.resolve_pair("10::20")
    assert adjudicated.review_authority == "independent_adjudication"
    assert adjudicated.has_independent_adjudication is True
    assert adjudicated.is_confirmed_successor is False


def test_confirmed_successor_requires_validated_quantity_evidence() -> None:
    # Ordinary comparable / coexisting variants cannot carry evidence_confirmed=True.
    with pytest.raises(ValidationError):
        _make_event(
            "ev-bad-flag",
            decision="coexisting_package_size",
            evidence_case_id="sunpat-2024",
            evidence_confirmed=True,
        )

    # Missing evidence_case_id / confirmation fails schema validation.
    with pytest.raises(ValidationError):
        _make_event("ev-no-case", decision="confirmed_successor")

    registry = load_and_validate_registry(DEFAULT_REGISTRY_PATH)
    log = ReviewLog()

    # Unknown case_id rejected against real registry.
    with pytest.raises(ReviewEventError) as missing_case:
        log.append(
            _make_event(
                "ev-unknown-case",
                decision="confirmed_successor",
                evidence_case_id="nonexistent-2026",
                evidence_confirmed=True,
            ),
            evidence_registry=registry,
        )
    assert missing_case.value.code == "missing_evidence_case"

    # Synthetic registry rejected even if case_id matches.
    synthetic_registry = validate_registry_payload(
        {
            "schema_version": 1,
            "is_synthetic": True,
            "cases": [
                {
                    "id": "synth-2025",
                    "product": {
                        "name": "Sample Drink",
                        "brand": "Sample",
                        "variant": None,
                        "market": "US",
                        "barcode": None,
                        "barcode_confirmed": False,
                        "retailer": "Store",
                        "retailer_scope": "named_retailer",
                    },
                    "before": {
                        "raw_quantity_label": "500 ml",
                        "quantity": "500",
                        "unit": "ml",
                        "packs": 1,
                        "price": "2.00",
                        "currency": "USD",
                        "observed_period": {"precision": "year", "value": "2024"},
                    },
                    "after": {
                        "raw_quantity_label": "450 ml",
                        "quantity": "450",
                        "unit": "ml",
                        "packs": 1,
                        "price": "2.00",
                        "currency": "USD",
                        "observed_period": {"precision": "year", "value": "2025"},
                    },
                    "source": {
                        "publisher": "Example",
                        "url": "https://example.org/report",
                        "locator": "Page 1",
                        "published": {"precision": "year", "value": "2025"},
                        "available_at": None,
                    },
                    "review": {
                        "status": "fresh_source_checked",
                        "reviewed_on": "2026-12-06",
                        "verified_claims": ["paired_source_quantities"],
                    },
                }
            ],
        }
    )
    with pytest.raises(ReviewEventError) as synth_err:
        log.append(
            _make_event(
                "ev-synth",
                decision="confirmed_successor",
                evidence_case_id="synth-2025",
                evidence_confirmed=True,
            ),
            evidence_registry=synthetic_registry,
        )
    assert synth_err.value.code == "synthetic_evidence_rejected"

    # A real dated case cannot validate unrelated beverage references.
    with pytest.raises(ReviewEventError) as wrong_product:
        log.append(
            _make_event(
                "ev-wrong-product", decision="confirmed_successor",
                evidence_case_id="sunpat-2024", evidence_confirmed=True,
            ), evidence_registry=registry,
        )
    assert wrong_product.value.code == "evidence_product_mismatch"
    assert log.events == ()

    # Unit-only registry fixture: an explicitly verified same-GTIN transition.
    fixture_registry = deepcopy(registry)
    fixture_case = next(c for c in fixture_registry["cases"] if c["id"] == "sunpat-2024")
    fixture_case["product"].update(barcode="0012000001010", barcode_confirmed=True)
    fixture_link = "https://world.openfoodfacts.org/product/0012000001010"
    assert (
        log.append(
            _make_event(
                "ev-valid-succ",
                decision="confirmed_successor",
                evidence_case_id="sunpat-2024",
                evidence_confirmed=True,
                source_links=(fixture_link, fixture_link),
            ),
            evidence_registry=fixture_registry,
        )
        == "appended"
    )
    assert log.resolve_pair("10::20").is_confirmed_successor is True


def test_jsonl_and_bundle_round_trip_and_malformed_import_rejection(tmp_path: Path) -> None:
    log = ReviewLog()
    log.append(_make_event("ev-1", decision="comparable_variant"))
    log.append(_make_event("ev-2", left_id=30, right_id=40, decision="unknown"))

    jsonl_path = tmp_path / "reviews.jsonl"
    save_review_log_jsonl(jsonl_path, log)
    reloaded = load_review_log_jsonl(jsonl_path)
    assert len(reloaded.events) == 2

    bundle_json = export_review_bundle_json(
        log, exported_at=datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
    )
    merged, appended, replayed = import_review_bundle_json(bundle_json, target_log=reloaded)
    assert len(merged.events) == 2
    assert appended == 0
    assert replayed == 2

    with pytest.raises(ReviewEventError) as bad_json:
        import_review_bundle_json("{not json")
    assert bad_json.value.code == "malformed_import"
