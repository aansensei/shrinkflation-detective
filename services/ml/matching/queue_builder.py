"""Bounded matching review queue builder backed by immutable captures and frozen scoring."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from services.ml.macro_bridge.interface import ensure_utc
from services.ml.matching.baseline import generate_baseline_candidates
from services.ml.matching.captures import (
    DEFAULT_CAPTURE_DIR,
    CaptureConsistencyError,
    CaptureManifest,
    load_capture_products,
)
from services.ml.matching.cohort import COHORT_ID, _write_text_atomic
from services.ml.matching.experiment import (
    FEATURE_NAMES,
    _build_reasons,
    extract_pair_features,
)
from services.ml.matching.frozen_scoring import (
    DEFAULT_FROZEN_BUNDLE_PATH,
    FrozenScoringError,
    VerifiedFrozenBundle,
    load_and_verify_frozen_bundle,
    score_cohort_pairs,
    verify_frozen_bundle,
)
from services.ml.matching.labeling import load_labeled_pairs
from services.ml.matching.prospective_eval import DEFAULT_PILOT_LABELS_PATH
from services.ml.matching.schema import (
    CohortProduct,
    DecisionState,
    MatchingEvaluationSummary,
    MatchingQueueProduct,
)

MAX_QUEUE_ITEMS = 48
_HEX64_RE = r"^[0-9a-f]{64}$"

PilotPairStatus = Literal["inspected_pilot", "unreviewed_candidate"]


class QueueCohortCoverage(BaseModel):
    """Coverage counts connecting the source capture to the bounded review queue."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_active_products: int = Field(ge=0)
    cohort_products_named_branded: int = Field(ge=0)
    distinct_families: int = Field(ge=0)
    eligible_candidates_total: int = Field(ge=0)
    unreviewed_candidates_in_queue: int = Field(ge=0)
    inspected_pilot_in_queue: int = Field(ge=0)


class QueueItemV2(BaseModel):
    """Single ranked candidate pair with pilot provenance and unit compatibility routing."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    pair_id: str
    rank: int = Field(ge=1)
    decision_state: DecisionState
    model_score: float = Field(ge=0.0, le=1.0)
    calibrated_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    baseline_score: float = Field(ge=0.0, le=1.0)
    family_id: str
    discovery_source: str
    pilot_pair_status: PilotPairStatus
    reasons: tuple[str, ...]
    unresolved_reason: str | None = None
    reviewed_label: str | None = None
    left: MatchingQueueProduct
    right: MatchingQueueProduct

    @model_validator(mode="after")
    def validate_pair(self) -> QueueItemV2:
        if self.left.product_id >= self.right.product_id:
            raise ValueError("Queue pair must be canonical")
        if self.pair_id != f"{self.left.product_id}::{self.right.product_id}":
            raise ValueError("Queue pair identity must match product references")
        if self.decision_state == "abstain_unresolved" and not self.unresolved_reason:
            raise ValueError("Abstention requires a reason")
        return self


class QueueArtifactV2(BaseModel):
    """Bounded review queue artifact carrying full capture and frozen-model provenance."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    is_experimental: Literal[True] = True
    is_synthetic: Literal[False] = False
    generated_at: datetime
    expires_at: datetime
    cohort: str
    source: str = "Open Prices / Open Food Facts"
    license: Literal["ODbL-1.0"] = "ODbL-1.0"
    capture_id: str = Field(min_length=4, max_length=120)
    capture_sha256: str = Field(pattern=_HEX64_RE)
    source_state_sha256: str = Field(pattern=_HEX64_RE)
    source_fetched_at: datetime | None = None
    data_version: str
    label_version: str
    model_version: str
    bundle_id: str = Field(min_length=3, max_length=160)
    bundle_sha256: str = Field(pattern=_HEX64_RE)
    model_parameters_sha256: str = Field(pattern=_HEX64_RE)
    feature_version: str = Field(min_length=1)
    feature_schema_sha256: str = Field(pattern=_HEX64_RE)
    feature_implementation_sha256: str = Field(pattern=_HEX64_RE)
    score_kind: Literal["uncalibrated_logistic_score"] = "uncalibrated_logistic_score"
    threshold_scale: Literal["uncalibrated_logistic_score"] = "uncalibrated_logistic_score"
    baseline_name: str
    frozen_threshold: float = Field(ge=0.0, le=1.0)
    gate_status: Literal["shadow_only", "blocked", "ready_for_review"]
    gate_reasons: tuple[str, ...]
    probability_calibrated: bool
    calibration_note: str
    cohort_coverage: QueueCohortCoverage
    evaluation_summary: MatchingEvaluationSummary
    items: tuple[QueueItemV2, ...]

    @field_validator("generated_at", "expires_at", "source_fetched_at")
    @classmethod
    def _require_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return ensure_utc(value)

    @model_validator(mode="after")
    def validate_artifact(self) -> QueueArtifactV2:
        if self.expires_at <= self.generated_at:
            raise ValueError("Artifact expiry must follow generation")
        if len(self.items) > MAX_QUEUE_ITEMS:
            raise ValueError(f"Queue cannot exceed {MAX_QUEUE_ITEMS} items")
        if len({i.pair_id for i in self.items}) != len(self.items):
            raise ValueError("Queue pair identities must be unique")
        if len({i.rank for i in self.items}) != len(self.items):
            raise ValueError("Queue ranks must be unique")
        if any(
            (i.calibrated_probability is not None) != self.probability_calibrated
            for i in self.items
        ):
            raise ValueError("Queue probabilities must match calibration status")
        if self.gate_status == "ready_for_review":
            s = self.evaluation_summary
            if (
                self.gate_reasons
                or not self.probability_calibrated
                or not s.high_priority_yield
                or s.high_priority_precision is None
                or s.high_priority_precision < 0.95
                or s.high_priority_lcb_95 is None
                or s.high_priority_lcb_95 < 0.90
            ):
                raise ValueError("Review promotion lacks required evidence")
        elif not self.gate_reasons:
            raise ValueError("Non-promoted queue requires gate reasons")
        return self

    def artifact_sha256(self) -> str:
        """Compute canonical SHA-256 over the serialized queue artifact."""
        payload = self.model_dump(mode="json")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class QueueUnavailablePayload(BaseModel):
    """Explicit unavailability response emitted instead of synthetic or rule fallbacks."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    availability: Literal["unavailable"] = "unavailable"
    reason: str = Field(min_length=1)
    details: str = Field(min_length=1)
    cohort: str = Field(min_length=1)
    generated_at: datetime

    @field_validator("generated_at")
    @classmethod
    def _require_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class QueueBuildResult(BaseModel):
    """Result union returned by build_matching_queue."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    status: Literal["ready", "unavailable"]
    artifact: QueueArtifactV2 | None = None
    artifact_sha256: str | None = Field(default=None, pattern=_HEX64_RE)
    unavailable: QueueUnavailablePayload | None = None

    @model_validator(mode="after")
    def _check_union(self) -> QueueBuildResult:
        if self.status == "ready":
            if (
                self.artifact is None
                or self.artifact_sha256 is None
                or self.unavailable is not None
            ):
                raise ValueError("Ready QueueBuildResult requires artifact and artifact_sha256")
        elif (
            self.unavailable is None
            or self.artifact is not None
            or self.artifact_sha256 is not None
        ):
            raise ValueError("Unavailable QueueBuildResult requires unavailable payload only")
        return self


def _unavailable_result(
    *,
    reason: str,
    details: str,
    cohort: str,
    generated_at: datetime,
) -> QueueBuildResult:
    return QueueBuildResult(
        status="unavailable",
        unavailable=QueueUnavailablePayload(
            reason=reason,
            details=details,
            cohort=cohort,
            generated_at=generated_at,
        ),
    )


def _route_pair(
    raw_score: float,
    threshold: float,
    left: CohortProduct,
    right: CohortProduct,
) -> tuple[DecisionState, str | None, tuple[str, ...]]:
    base_reasons = list(_build_reasons(left, right))
    if (
        left.base_unit is not None
        and right.base_unit is not None
        and left.base_unit != right.base_unit
    ):
        if "incompatible_package_units" not in base_reasons:
            base_reasons.append("incompatible_package_units")
        return "abstain_unresolved", "incompatible_package_units", tuple(base_reasons)

    feats = dict(zip(FEATURE_NAMES, extract_pair_features(left, right), strict=True))
    if feats["generic_short_title_flag"] == 1.0 and feats["brand_exact_norm"] == 1.0:
        return (
            "abstain_unresolved",
            "generic_product_title_missing_variant_detail",
            tuple(base_reasons),
        )
    if (
        feats["brand_exact_norm"] == 0.0
        and feats["same_upc7_prefix"] == 0.0
        and feats["brand_char3_jaccard"] < 0.35
    ):
        return (
            "abstain_unresolved",
            "distinct_brands_without_upc_family_link",
            tuple(base_reasons),
        )
    if (
        raw_score >= threshold
        and feats["dietary_conflict"] == 0.0
        and feats["flavor_mismatch"] == 0.0
    ):
        return "priority_review", None, tuple(base_reasons)
    if raw_score >= 0.45:
        return "review_needed", None, tuple(base_reasons)
    return "low_priority", None, tuple(base_reasons)


def _select_bounded_entries(
    entries: list[tuple[str, DecisionState, float, PilotPairStatus, str | None]],
    *,
    max_items: int,
    train_cal_ids: set[str],
) -> list[str]:
    """Select up to max_items pair_ids prioritizing unreviewed candidates with balanced states."""
    unreviewed = [e for e in entries if e[3] == "unreviewed_candidate"]
    pilot = [e for e in entries if e[3] == "inspected_pilot"]

    selected_ids: list[str] = []
    seen: set[str] = set()

    state_caps = (
        ("priority_review", 18),
        ("abstain_unresolved", 10),
        ("review_needed", 10),
        ("low_priority", 10),
    )
    unreviewed_sorted = sorted(unreviewed, key=lambda e: (-e[2], e[0]))
    for state_name, cap in state_caps:
        matching = [e for e in unreviewed_sorted if e[1] == state_name]
        for entry in matching[:cap]:
            if len(selected_ids) >= max_items:
                break
            if entry[0] not in seen:
                seen.add(entry[0])
                selected_ids.append(entry[0])

    for entry in unreviewed_sorted:
        if len(selected_ids) >= max_items:
            break
        if entry[0] not in seen:
            seen.add(entry[0])
            selected_ids.append(entry[0])

    if len(selected_ids) < max_items and pilot:
        pilot_sorted = sorted(
            pilot,
            key=lambda e: (1 if e[0] in train_cal_ids else 0, -e[2], e[0]),
        )
        for entry in pilot_sorted:
            if len(selected_ids) >= max_items:
                break
            if entry[0] not in seen:
                seen.add(entry[0])
                selected_ids.append(entry[0])

    return selected_ids[:max_items]


def build_matching_queue(
    *,
    capture_dir: Path | None = DEFAULT_CAPTURE_DIR,
    capture_manifest: CaptureManifest | None = None,
    products: Sequence[CohortProduct] | None = None,
    bundle_path: Path = DEFAULT_FROZEN_BUNDLE_PATH,
    verified_bundle: VerifiedFrozenBundle | None = None,
    pilot_labels_path: Path | None = DEFAULT_PILOT_LABELS_PATH,
    as_of: datetime | None = None,
    expiry_days: int = 14,
    max_capture_age_days: int = 30,
    require_fresh_capture: bool = True,
    include_inspected_pilot: bool = True,
    expected_source_state_sha256: str | None = None,
    expected_bundle_sha256: str | None = None,
    expected_model_parameters_sha256: str | None = None,
    expected_model_version: str | None = None,
    verify_code_digests: bool = False,
    repo_root: Path | None = None,
    min_candidate_score: float = 0.25,
    max_items: int = MAX_QUEUE_ITEMS,
) -> QueueBuildResult:
    """Build a bounded review queue from an immutable capture and frozen logistic bundle."""
    now_utc = ensure_utc(as_of) if as_of is not None else datetime.now(UTC)
    if expiry_days < 1:
        raise ValueError("expiry_days must be >= 1")
    if max_capture_age_days < 0:
        raise ValueError("max_capture_age_days must be >= 0")
    if not 1 <= max_items <= MAX_QUEUE_ITEMS:
        raise ValueError(f"max_items must be between 1 and {MAX_QUEUE_ITEMS}")

    manifest: CaptureManifest
    loaded_products: list[CohortProduct]
    if capture_manifest is not None or products is not None:
        if capture_manifest is None or products is None:
            return _unavailable_result(
                reason="invalid_capture_input",
                details="Explicit capture_manifest and products must both be provided together.",
                cohort=COHORT_ID,
                generated_at=now_utc,
            )
        manifest = capture_manifest
        loaded_products = list(products)
    else:
        if capture_dir is None:
            return _unavailable_result(
                reason="missing_capture",
                details="No capture_dir or explicit capture snapshot was provided.",
                cohort=COHORT_ID,
                generated_at=now_utc,
            )
        try:
            manifest, loaded_products = load_capture_products(capture_dir)
        except FileNotFoundError as exc:
            return _unavailable_result(
                reason="missing_capture",
                details=str(exc),
                cohort=COHORT_ID,
                generated_at=now_utc,
            )
        except (CaptureConsistencyError, ValueError) as exc:
            return _unavailable_result(
                reason="invalid_capture",
                details=str(exc),
                cohort=COHORT_ID,
                generated_at=now_utc,
            )

    if expected_source_state_sha256 is not None and (
        manifest.source_state_sha256 != expected_source_state_sha256
    ):
        return _unavailable_result(
            reason="source_state_sha256_mismatch",
            details=(
                f"Capture source_state_sha256 {manifest.source_state_sha256} does not match "
                f"expected {expected_source_state_sha256}."
            ),
            cohort=manifest.cohort,
            generated_at=now_utc,
        )

    if require_fresh_capture and manifest.source_fetched_at is None:
        return _unavailable_result(
            reason="unknown_capture_freshness",
            details="Capture source_fetched_at is unknown while capture freshness is required.",
            cohort=manifest.cohort,
            generated_at=now_utc,
        )

    if manifest.source_fetched_at is not None and (
        now_utc - manifest.source_fetched_at > timedelta(days=max_capture_age_days)
    ):
        return _unavailable_result(
            reason="stale_capture",
            details=(
                f"Capture source_fetched_at {manifest.source_fetched_at.isoformat()} exceeds "
                f"max_capture_age_days={max_capture_age_days} as of {now_utc.isoformat()}."
            ),
            cohort=manifest.cohort,
            generated_at=now_utc,
        )

    try:
        if verified_bundle is not None:
            if (
                expected_bundle_sha256 is not None
                and verified_bundle.bundle_file_sha256 != expected_bundle_sha256
            ):
                raise FrozenScoringError(
                    "bundle_hash_mismatch",
                    f"Bundle file SHA-256 mismatch: expected {expected_bundle_sha256}, "
                    f"got {verified_bundle.bundle_file_sha256}",
                )
            verify_frozen_bundle(
                verified_bundle.bundle,
                expected_model_parameters_sha256=expected_model_parameters_sha256,
                expected_model_version=expected_model_version,
                expected_cohort=manifest.cohort,
                verify_code_digests=verify_code_digests,
                repo_root=repo_root,
            )
            verified = verified_bundle
        else:
            verified = load_and_verify_frozen_bundle(
                bundle_path,
                expected_bundle_sha256=expected_bundle_sha256,
                expected_model_parameters_sha256=expected_model_parameters_sha256,
                expected_model_version=expected_model_version,
                expected_cohort=manifest.cohort,
                verify_code_digests=verify_code_digests,
                repo_root=repo_root,
            )
    except FrozenScoringError as exc:
        return _unavailable_result(
            reason=f"invalid_model_bundle:{exc.code}",
            details=str(exc),
            cohort=manifest.cohort,
            generated_at=now_utc,
        )

    if not loaded_products:
        return _unavailable_result(
            reason="zero_eligible_candidates",
            details="Captured cohort contains zero products.",
            cohort=manifest.cohort,
            generated_at=now_utc,
        )

    bundle = verified.bundle
    prod_by_id = {p.product_id: p for p in loaded_products}
    candidates, _ = generate_baseline_candidates(loaded_products, min_score=min_candidate_score)

    pilot_by_id = (
        {p.pair_id: p for p in load_labeled_pairs(pilot_labels_path)}
        if pilot_labels_path is not None and pilot_labels_path.is_file()
        else {}
    )
    split_assignments = bundle.provenance.split_assignments
    all_pilot_ids = set(pilot_by_id)
    for split_ids in split_assignments.values():
        all_pilot_ids.update(split_ids)
    train_cal_ids = set(split_assignments["train_tune"]) | set(split_assignments["calibration"])

    eligible_cands = [
        c
        for c in candidates
        if include_inspected_pilot or c.pair_id not in all_pilot_ids
    ]
    if not eligible_cands:
        return _unavailable_result(
            reason="zero_eligible_candidates",
            details="No eligible candidate pairs remain after blocking and pilot filters.",
            cohort=manifest.cohort,
            generated_at=now_utc,
        )

    pair_tuples = [
        (prod_by_id[c.left_product_id], prod_by_id[c.right_product_id])
        for c in eligible_cands
    ]
    raw_scores = score_cohort_pairs(bundle, pair_tuples)

    routed_by_id: dict[
        str,
        tuple[
            CohortProduct,
            CohortProduct,
            str,
            str,
            float,
            float,
            DecisionState,
            str | None,
            tuple[str, ...],
            PilotPairStatus,
            str | None,
        ],
    ] = {}
    selection_rows: list[tuple[str, DecisionState, float, PilotPairStatus, str | None]] = []

    for cand, (left, right), raw_score in zip(eligible_cands, pair_tuples, raw_scores, strict=True):
        state, unresolved_reason, reasons = _route_pair(
            raw_score, bundle.frozen_threshold, left, right
        )
        pilot_status: PilotPairStatus = (
            "inspected_pilot" if cand.pair_id in all_pilot_ids else "unreviewed_candidate"
        )
        reviewed_label: str | None = (
            pilot_by_id[cand.pair_id].label if cand.pair_id in pilot_by_id else None
        )
        routed_by_id[cand.pair_id] = (
            left,
            right,
            cand.family_id,
            cand.discovery_source,
            cand.baseline_score,
            raw_score,
            state,
            unresolved_reason,
            reasons,
            pilot_status,
            reviewed_label,
        )
        selection_rows.append((cand.pair_id, state, raw_score, pilot_status, reviewed_label))

    selected_ids = _select_bounded_entries(
        selection_rows, max_items=max_items, train_cal_ids=train_cal_ids
    )
    selected_entries = [routed_by_id[pid] for pid in selected_ids]
    selected_entries.sort(
        key=lambda e: (
            0 if e[9] == "unreviewed_candidate" else 1,
            -round(e[5], 4),
            f"{e[0].product_id}::{e[1].product_id}",
        )
    )

    queue_items: list[QueueItemV2] = []
    for rank_idx, entry in enumerate(selected_entries, start=1):
        (
            left,
            right,
            family_id,
            disc_source,
            base_score,
            raw_score,
            state,
            unresolved_reason,
            reasons,
            pilot_status,
            reviewed_label,
        ) = entry
        queue_items.append(
            QueueItemV2(
                pair_id=f"{left.product_id}::{right.product_id}",
                rank=rank_idx,
                decision_state=state,
                model_score=round(raw_score, 4),
                calibrated_probability=None,
                baseline_score=round(base_score, 4),
                family_id=family_id,
                discovery_source=disc_source,
                pilot_pair_status=pilot_status,
                reasons=reasons,
                unresolved_reason=unresolved_reason,
                reviewed_label=reviewed_label,
                left=MatchingQueueProduct(
                    product_id=left.product_id,
                    code=left.code,
                    name=left.product_name,
                    brand=left.brands,
                    quantity=left.quantity_raw,
                    source_url=f"https://world.openfoodfacts.org/product/{left.code}",
                ),
                right=MatchingQueueProduct(
                    product_id=right.product_id,
                    code=right.code,
                    name=right.product_name,
                    brand=right.brands,
                    quantity=right.quantity_raw,
                    source_url=f"https://world.openfoodfacts.org/product/{right.code}",
                ),
            )
        )

    diag = bundle.provenance.pilot_diagnostics
    resolved_binary = diag.train_tune_pairs + diag.calibration_pairs + diag.final_test_pairs
    unknown_count = len(split_assignments["unknown_excluded"])
    evaluation_summary = MatchingEvaluationSummary(
        labeled_pairs_total=resolved_binary + unknown_count,
        resolved_binary_pairs=resolved_binary,
        unknown_pairs=unknown_count,
        test_pairs=diag.final_test_pairs,
        test_families=diag.final_test_families,
        baseline_average_precision=diag.baseline_test_ap,
        model_average_precision=diag.logreg_test_ap,
        baseline_precision_at_k=None,
        model_precision_at_k=diag.logreg_test_p10,
        high_priority_precision=diag.logreg_test_hp_precision,
        high_priority_lcb_95=diag.logreg_test_hp_lcb_95,
        high_priority_yield=diag.logreg_test_hp_yield,
        brier_score=None,
        log_loss=None,
        blocking_recall=None,
    )

    coverage = QueueCohortCoverage(
        total_active_products=manifest.total_active_products,
        cohort_products_named_branded=manifest.cohort_products_named_branded,
        distinct_families=manifest.distinct_families,
        eligible_candidates_total=len(eligible_cands),
        unreviewed_candidates_in_queue=sum(
            1 for item in queue_items if item.pilot_pair_status == "unreviewed_candidate"
        ),
        inspected_pilot_in_queue=sum(
            1 for item in queue_items if item.pilot_pair_status == "inspected_pilot"
        ),
    )

    artifact = QueueArtifactV2(
        generated_at=now_utc,
        expires_at=now_utc + timedelta(days=expiry_days),
        cohort=manifest.cohort,
        capture_id=manifest.capture_id,
        capture_sha256=manifest.capture_sha256(),
        source_state_sha256=manifest.source_state_sha256,
        source_fetched_at=manifest.source_fetched_at,
        data_version=bundle.provenance.data_version,
        label_version=bundle.provenance.label_version,
        model_version=bundle.model_version,
        bundle_id=bundle.bundle_id,
        bundle_sha256=verified.bundle_file_sha256,
        model_parameters_sha256=bundle.model_parameters_sha256,
        feature_version=bundle.feature_version,
        feature_schema_sha256=bundle.feature_schema_sha256,
        feature_implementation_sha256=bundle.provenance.feature_implementation_sha256,
        score_kind=bundle.score_kind,
        threshold_scale=bundle.threshold_scale,
        baseline_name="normalized-brand-block+title-jaccard",
        frozen_threshold=bundle.frozen_threshold,
        gate_status=bundle.gate_status,
        gate_reasons=bundle.gate_reasons,
        probability_calibrated=bundle.probability_calibrated,
        calibration_note=(
            "Uncalibrated frozen logistic score only; calibration and prospective gates "
            "remain unmet."
        ),
        cohort_coverage=coverage,
        evaluation_summary=evaluation_summary,
        items=tuple(queue_items),
    )
    return QueueBuildResult(
        status="ready",
        artifact=artifact,
        artifact_sha256=artifact.artifact_sha256(),
    )


def write_queue_build_result(result: QueueBuildResult, out_path: Path) -> Path:
    """Atomically write either the ready queue artifact or the unavailable payload."""
    if result.status == "ready" and result.artifact is not None:
        content = result.artifact.model_dump_json(indent=2) + "\n"
    elif result.unavailable is not None:
        content = result.unavailable.model_dump_json(indent=2) + "\n"
    else:
        raise ValueError("Invalid QueueBuildResult state")
    _write_text_atomic(out_path, content)
    return out_path
