"""Blinded two-arm matching study readiness, randomization, and pack generation."""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from services.ml.macro_bridge.interface import ensure_utc
from services.ml.matching.baseline import generate_baseline_candidates
from services.ml.matching.captures import (
    DEFAULT_CAPTURE_DIR,
    OPEN_PRICES_LICENSE,
    CaptureConsistencyError,
    CaptureManifest,
    load_capture_products,
)
from services.ml.matching.cohort import COHORT_ID
from services.ml.matching.frozen_scoring import (
    DEFAULT_FROZEN_BUNDLE_PATH,
    FrozenScoringError,
    VerifiedFrozenBundle,
    load_and_verify_frozen_bundle,
    score_cohort_pairs,
    verify_frozen_bundle,
)
from services.ml.matching.labeling import load_labeled_pairs
from services.ml.matching.prospective_eval import (
    DEFAULT_PILOT_LABELS_PATH,
    ProspectiveEvaluationError,
    ProspectiveManifest,
    load_prospective_manifest,
    verify_prospective_manifest,
)
from services.ml.matching.queue_builder import _route_pair
from services.ml.matching.schema import (
    CandidatePair,
    CohortProduct,
    DecisionState,
    MatchingQueueProduct,
    PilotPairStatus,
)

StudyArm = Literal["arm_a_rules", "arm_b_frozen_model"]
StudyMode = Literal["prospective", "practice"]

_HEX64_RE = r"^[0-9a-f]{64}$"
_ARM_B_PRIORITY: dict[DecisionState, int] = {
    "priority_review": 0,
    "review_needed": 1,
    "low_priority": 2,
    "abstain_unresolved": 3,
}

FORBIDDEN_PACK_KEYS: frozenset[str] = frozenset(
    {
        "arm",
        "arm_a",
        "arm_b",
        "arm_a_rules",
        "arm_b_frozen_model",
        "arm_rank",
        "model_score",
        "baseline_score",
        "calibrated_probability",
        "decision_state",
        "reasons",
        "unresolved_reason",
        "family_id",
        "pilot_pair_status",
        "reviewed_label",
        "score_kind",
        "frozen_threshold",
        "seed",
        "component_id",
        "randomization_block_id",
        "randomization_role",
        "bundle_id",
        "model_version",
        "item_mappings",
        "component_assignments",
    }
)

FORBIDDEN_PACK_VALUES: frozenset[str] = frozenset(
    {
        "arm_a_rules",
        "arm_b_frozen_model",
    }
)


class ReviewStudyError(ValueError):
    """Raised when study readiness, randomization, blinding, or validation fails."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _normalize_for_canonical_json(value: Any) -> Any:
    """Normalize whole-number floats to int and sort dict keys recursively for JS/Python parity."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return int(value)
        return value
    if isinstance(value, Mapping):
        return {
            str(k): _normalize_for_canonical_json(v)
            for k, v in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, list | tuple):
        return [_normalize_for_canonical_json(item) for item in value]
    return value


def canonical_json_sha256(payload: Any) -> str:
    """Compute cross-language UTF-8 SHA-256 over normalized sorted-key compact JSON."""
    normalized = _normalize_for_canonical_json(payload)
    encoded = json.dumps(
        normalized,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class BlindReviewItem(BaseModel):
    """Single masked pair presented to a blind human reviewer."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    assignment_item_id: str = Field(min_length=3, max_length=32)
    presentation_order: int = Field(ge=1)
    pair_id: str = Field(min_length=3, max_length=64)
    left: MatchingQueueProduct
    right: MatchingQueueProduct

    @model_validator(mode="after")
    def _validate_pair(self) -> BlindReviewItem:
        if self.left.product_id >= self.right.product_id:
            raise ValueError("BlindReviewItem must enforce left.product_id < right.product_id")
        expected = f"{self.left.product_id}::{self.right.product_id}"
        if self.pair_id != expected:
            raise ValueError(f"pair_id must equal {expected}")
        return self


class BlindReviewPack(BaseModel):
    """Publicly readable blind review pack containing zero arm, model, or baseline leakage."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    kind: Literal["matching_blind_review_pack"] = "matching_blind_review_pack"
    study_id: str = Field(min_length=2, max_length=120)
    study_mode: StudyMode
    created_at: datetime
    cutoff_at: datetime | None = None
    cohort: str = Field(min_length=1, max_length=120)
    source: str = "open-prices-and-openfoodfacts"
    license: Literal["ODbL-1.0"] = OPEN_PRICES_LICENSE
    capture_id: str = Field(min_length=4, max_length=120)
    capture_sha256: str = Field(pattern=_HEX64_RE)
    source_state_sha256: str = Field(pattern=_HEX64_RE)
    candidate_generator: str = "normalized-brand-block+title-jaccard"
    min_candidate_score: float = Field(ge=0.0, le=1.0)
    budget_per_arm: int = Field(ge=1)
    total_assigned_items: int = Field(ge=2)
    evaluator_manifest_sha256: str = Field(pattern=_HEX64_RE)
    pack_content_sha256: str = Field(pattern=_HEX64_RE)
    items: tuple[BlindReviewItem, ...]

    @field_validator("created_at", "cutoff_at")
    @classmethod
    def _require_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return ensure_utc(value)

    @model_validator(mode="after")
    def _validate_pack(self) -> BlindReviewPack:
        if self.study_mode == "prospective" and self.cutoff_at is None:
            raise ValueError("prospective blind review pack requires cutoff_at")
        if self.total_assigned_items != 2 * self.budget_per_arm:
            raise ValueError("total_assigned_items must equal 2 * budget_per_arm")
        if len(self.items) != self.total_assigned_items:
            raise ValueError("items length must match total_assigned_items")
        if len({item.assignment_item_id for item in self.items}) != len(self.items):
            raise ValueError("assignment_item_id values must be unique")
        if len({item.pair_id for item in self.items}) != len(self.items):
            raise ValueError("pair_id values must be unique")
        orders = [item.presentation_order for item in self.items]
        if orders != list(range(1, len(self.items) + 1)):
            raise ValueError("presentation_order values must be sequential starting at 1")
        return self

    def compute_content_sha256(self) -> str:
        """Compute canonical SHA-256 over the pack excluding pack_content_sha256."""
        payload = self.model_dump(mode="json")
        payload.pop("pack_content_sha256", None)
        return canonical_json_sha256(payload)


def compute_pack_content_sha256(pack_or_mapping: BlindReviewPack | Mapping[str, Any]) -> str:
    """Compute canonical pack_content_sha256 from a BlindReviewPack or raw JSON mapping."""
    if isinstance(pack_or_mapping, BlindReviewPack):
        return pack_or_mapping.compute_content_sha256()
    payload = dict(pack_or_mapping)
    payload.pop("pack_content_sha256", None)
    return canonical_json_sha256(payload)


def assert_pack_is_blinded(payload: Mapping[str, Any]) -> None:
    """Recursively verify that no arm, score, family, or evaluator fields appear in pack data."""
    if payload.get("kind") != "matching_blind_review_pack":
        raise ReviewStudyError(
            "invalid_pack_kind",
            f"Expected kind 'matching_blind_review_pack', got {payload.get('kind')!r}",
        )

    def _walk(node: Any, path: str) -> None:
        if isinstance(node, Mapping):
            for raw_key, child in node.items():
                key = str(raw_key)
                if key.strip().casefold() in FORBIDDEN_PACK_KEYS:
                    raise ReviewStudyError(
                        "blind_leakage_detected",
                        f"Forbidden unblinded key {key!r} detected at {path}.{key}",
                    )
                _walk(child, f"{path}.{key}")
        elif isinstance(node, list | tuple):
            for idx, child in enumerate(node):
                _walk(child, f"{path}[{idx}]")
        elif isinstance(node, str) and node.strip().casefold() in FORBIDDEN_PACK_VALUES:
            raise ReviewStudyError(
                "blind_leakage_detected",
                f"Forbidden arm identifier {node!r} detected at {path}",
            )

    _walk(payload, "$")


class ComponentAssignment(BaseModel):
    """Pre-outcome connected component assignment to one study arm."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    component_id: str = Field(min_length=3, max_length=64)
    arm: StudyArm
    pair_count: int = Field(ge=1)
    product_ids: tuple[int, ...]
    family_ids: tuple[str, ...]
    max_baseline_score: float = Field(ge=0.0, le=1.0)
    randomization_block_id: str | None = Field(default=None, min_length=3, max_length=64)
    randomization_role: Literal["paired_block", "odd_unpaired"] = "paired_block"


class ItemAssignmentMapping(BaseModel):
    """Private per-item arm assignment, rank, and pre-review scoring metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    assignment_item_id: str = Field(min_length=3, max_length=32)
    presentation_order: int = Field(ge=1)
    pair_id: str = Field(min_length=3, max_length=64)
    component_id: str = Field(min_length=3, max_length=64)
    arm: StudyArm
    arm_rank: int = Field(ge=1)
    family_id: str = Field(min_length=1)
    model_score: float | None = Field(default=None, ge=0.0, le=1.0)
    baseline_score: float = Field(ge=0.0, le=1.0)
    decision_state: DecisionState | None = None
    pilot_pair_status: PilotPairStatus


class ExclusionSummary(BaseModel):
    """Counts and policy flags describing pilot and cutoff exclusions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    exclude_inspected_pilot_products: bool
    exclude_inspected_pilot_families: bool
    excluded_product_count: int = Field(ge=0)
    excluded_family_count: int = Field(ge=0)
    excluded_pair_count: int = Field(ge=0)
    unknown_availability_excluded_count: int = Field(default=0, ge=0)


class EvaluatorAssignmentManifest(BaseModel):
    """Private evaluator manifest binding blind items to arms, components, and frozen bundle."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    kind: Literal["matching_study_evaluator_manifest"] = "matching_study_evaluator_manifest"
    study_id: str = Field(min_length=2, max_length=120)
    study_mode: StudyMode
    created_at: datetime
    cutoff_at: datetime | None = None
    prospective_manifest_id: str | None = Field(default=None, min_length=2, max_length=120)
    prospective_manifest_sha256: str | None = Field(default=None, pattern=_HEX64_RE)
    seed: int
    odd_component_policy: Literal[
        "coin_flip_balance_fallback", "even_paired_only"
    ] = "coin_flip_balance_fallback"
    cohort: str = Field(min_length=1, max_length=120)
    capture_id: str = Field(min_length=4, max_length=120)
    capture_sha256: str = Field(pattern=_HEX64_RE)
    source_state_sha256: str = Field(pattern=_HEX64_RE)
    candidate_pool_sha256: str = Field(pattern=_HEX64_RE)
    reviewer_pack_sha256: str = Field(pattern=_HEX64_RE)
    model_version: str = Field(min_length=1, max_length=120)
    bundle_id: str = Field(min_length=3, max_length=160)
    model_bundle_sha256: str = Field(pattern=_HEX64_RE)
    model_parameters_sha256: str = Field(pattern=_HEX64_RE)
    feature_version: str = Field(min_length=1, max_length=120)
    feature_schema_sha256: str = Field(pattern=_HEX64_RE)
    feature_implementation_sha256: str = Field(pattern=_HEX64_RE)
    frozen_threshold: float = Field(ge=0.0, le=1.0)
    budget_per_arm: int = Field(ge=1)
    arm_a_eligible_pairs: int = Field(default=0, ge=0)
    arm_b_eligible_pairs: int = Field(default=0, ge=0)
    selection_truncation_active: bool = False
    exclusion_policy: ExclusionSummary
    component_assignments: tuple[ComponentAssignment, ...]
    item_mappings: tuple[ItemAssignmentMapping, ...]

    @field_validator("created_at", "cutoff_at")
    @classmethod
    def _require_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return ensure_utc(value)

    @model_validator(mode="after")
    def _validate_manifest(self) -> EvaluatorAssignmentManifest:
        if self.study_mode == "prospective" and self.cutoff_at is None:
            raise ValueError("prospective evaluator manifest requires cutoff_at")
        if len(self.item_mappings) != 2 * self.budget_per_arm:
            raise ValueError("item_mappings length must equal 2 * budget_per_arm")
        arm_a_comps = [c for c in self.component_assignments if c.arm == "arm_a_rules"]
        arm_b_comps = [c for c in self.component_assignments if c.arm == "arm_b_frozen_model"]
        prods_a = {pid for c in arm_a_comps for pid in c.product_ids}
        prods_b = {pid for c in arm_b_comps for pid in c.product_ids}
        fams_a = {fid for c in arm_a_comps for fid in c.family_ids}
        fams_b = {fid for c in arm_b_comps for fid in c.family_ids}
        ids_a = {c.component_id for c in arm_a_comps}
        ids_b = {c.component_id for c in arm_b_comps}
        if prods_a & prods_b or fams_a & fams_b or ids_a & ids_b:
            raise ValueError("Cross-arm product, family, or component overlap is forbidden")
        return self

    def compute_manifest_sha256(self) -> str:
        """Compute canonical SHA-256 over the manifest excluding reviewer_pack_sha256."""
        payload = self.model_dump(mode="json")
        payload.pop("reviewer_pack_sha256", None)
        return canonical_json_sha256(payload)


def compute_evaluator_manifest_sha256(
    manifest_or_mapping: EvaluatorAssignmentManifest | Mapping[str, Any],
) -> str:
    """Compute canonical evaluator_manifest_sha256 excluding reviewer_pack_sha256."""
    if isinstance(manifest_or_mapping, EvaluatorAssignmentManifest):
        return manifest_or_mapping.compute_manifest_sha256()
    payload = dict(manifest_or_mapping)
    payload.pop("reviewer_pack_sha256", None)
    return canonical_json_sha256(payload)


class StudyReadinessReport(BaseModel):
    """Honest pre-build readiness report for prospective or practice blind review studies."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    study_mode: StudyMode
    ready: bool
    reasons: tuple[str, ...]
    cohort: str
    capture_id: str | None = None
    capture_sha256: str | None = None
    source_state_sha256: str | None = None
    captured_at: datetime | None = None
    source_fetched_at: datetime | None = None
    cutoff_at: datetime | None = None
    total_products: int = Field(ge=0)
    eligible_products: int = Field(ge=0)
    total_candidates: int = Field(ge=0)
    eligible_candidates: int = Field(ge=0)
    eligible_components: int = Field(ge=0)
    arm_a_components: int = Field(ge=0)
    arm_b_components: int = Field(ge=0)
    arm_a_candidate_pairs: int = Field(ge=0)
    arm_b_candidate_pairs: int = Field(ge=0)
    max_equal_budget_per_arm: int = Field(ge=0)
    requested_budget_per_arm: int | None = Field(default=None, ge=1)
    min_components_per_arm: int = Field(default=3, ge=1)
    exclusion_summary: ExclusionSummary

    @field_validator("captured_at", "source_fetched_at", "cutoff_at")
    @classmethod
    def _require_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return ensure_utc(value)


class BlindReviewStudyBuildResult(BaseModel):
    """Combined output of building a blinded two-arm study and optional disk artifacts."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    readiness: StudyReadinessReport
    pack: BlindReviewPack
    manifest: EvaluatorAssignmentManifest
    pack_path: Path | None = None
    manifest_path: Path | None = None
    readiness_path: Path | None = None


def _load_capture_inputs(
    *,
    capture_dir: Path | None,
    capture_manifest: CaptureManifest | None,
    products: Sequence[CohortProduct] | None,
) -> tuple[CaptureManifest | None, list[CohortProduct], list[str]]:
    reasons: list[str] = []
    if capture_manifest is not None or products is not None:
        if capture_manifest is None or products is None:
            reasons.append("invalid_capture_input")
            return None, [], reasons
        return capture_manifest, list(products), reasons
    if capture_dir is None:
        reasons.append("missing_capture")
        return None, [], reasons
    try:
        manifest, loaded = load_capture_products(capture_dir)
    except FileNotFoundError:
        reasons.append("missing_capture")
        return None, [], reasons
    except (CaptureConsistencyError, ValueError):
        reasons.append("invalid_capture")
        return None, [], reasons
    return manifest, loaded, reasons


def _load_verified_bundle(
    *,
    bundle_path: Path,
    verified_bundle: VerifiedFrozenBundle | None,
    cohort: str,
    verify_code_digests: bool,
    repo_root: Path | None,
) -> tuple[VerifiedFrozenBundle | None, str | None]:
    try:
        if verified_bundle is not None:
            verify_frozen_bundle(
                verified_bundle.bundle,
                expected_cohort=cohort,
                verify_code_digests=verify_code_digests,
                repo_root=repo_root,
            )
            return verified_bundle, None
        return (
            load_and_verify_frozen_bundle(
                bundle_path,
                expected_cohort=cohort,
                verify_code_digests=verify_code_digests,
                repo_root=repo_root,
            ),
            None,
        )
    except FrozenScoringError as exc:
        return None, f"invalid_model_bundle:{exc.code}"


def _cluster_candidates_union_find(
    candidates: Sequence[CandidatePair],
    prod_by_id: Mapping[int, CohortProduct],
) -> list[tuple[str, list[CandidatePair], tuple[int, ...], tuple[str, ...], float]]:
    """Cluster candidate pairs into connected components across product and family identifiers."""
    parent: dict[str, str] = {}

    def find(node: str) -> str:
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    for cand in candidates:
        left = prod_by_id[cand.left_product_id]
        right = prod_by_id[cand.right_product_id]
        nodes = (
            f"p:{cand.left_product_id}",
            f"p:{cand.right_product_id}",
            f"f:{cand.family_id}",
            f"f:{left.family_id}",
            f"f:{right.family_id}",
        )
        anchor = nodes[0]
        for node in nodes[1:]:
            union(anchor, node)

    grouped: dict[str, list[CandidatePair]] = defaultdict(list)
    for cand in candidates:
        grouped[find(f"p:{cand.left_product_id}")].append(cand)

    components: list[tuple[str, list[CandidatePair], tuple[int, ...], tuple[str, ...], float]] = []
    for group_cands in grouped.values():
        ordered_cands = sorted(group_cands, key=lambda c: c.pair_id)
        product_ids = tuple(
            sorted({pid for c in ordered_cands for pid in (c.left_product_id, c.right_product_id)})
        )
        family_ids = tuple(
            sorted(
                {
                    fid
                    for c in ordered_cands
                    for fid in (
                        c.family_id,
                        prod_by_id[c.left_product_id].family_id,
                        prod_by_id[c.right_product_id].family_id,
                    )
                }
            )
        )
        max_baseline = round(max(c.baseline_score for c in ordered_cands), 6)
        comp_id = f"comp-{product_ids[0]:06d}"
        components.append((comp_id, ordered_cands, product_ids, family_ids, max_baseline))

    components.sort(key=lambda entry: entry[0])
    return components


def _compute_candidate_pool_sha256(candidates: Sequence[CandidatePair]) -> str:
    rows = [
        [c.pair_id, c.family_id, round(c.baseline_score, 6)]
        for c in sorted(candidates, key=lambda c: c.pair_id)
    ]
    return canonical_json_sha256(rows)


def _randomize_components_paired(
    components: Sequence[tuple[str, list[CandidatePair], tuple[int, ...], tuple[str, ...], float]],
    *,
    seed: int,
    study_id: str,
    candidate_pool_sha256: str,
) -> tuple[list[ComponentAssignment], dict[str, list[CandidatePair]]]:
    """Assign connected components to Arm A or Arm B via size-stratified paired randomization."""
    stratified = sorted(
        components,
        key=lambda entry: (-len(entry[1]), -entry[4], entry[0]),
    )
    seed_bytes = f"{seed}:{study_id}:{candidate_pool_sha256}".encode()
    prng_seed = int.from_bytes(hashlib.sha256(seed_bytes).digest(), "big")
    rng = random.Random(prng_seed)

    assignments: list[ComponentAssignment] = []
    arm_cands: dict[str, list[CandidatePair]] = {
        "arm_a_rules": [],
        "arm_b_frozen_model": [],
    }
    arm_pair_counts = {"arm_a_rules": 0, "arm_b_frozen_model": 0}

    def _record(
        comp: tuple[str, list[CandidatePair], tuple[int, ...], tuple[str, ...], float],
        arm: StudyArm,
        *,
        block_id: str,
        role: Literal["paired_block", "odd_unpaired"],
    ) -> None:
        comp_id, cands, pids, fids, max_base = comp
        assignments.append(
            ComponentAssignment(
                component_id=comp_id,
                arm=arm,
                pair_count=len(cands),
                product_ids=pids,
                family_ids=fids,
                max_baseline_score=max_base,
                randomization_block_id=block_id,
                randomization_role=role,
            )
        )
        arm_cands[arm].extend(cands)
        arm_pair_counts[arm] += len(cands)

    limit = len(stratified) - (len(stratified) % 2)
    for block_idx, idx in enumerate(range(0, limit, 2)):
        block_id = f"block-{block_idx:03d}"
        first = stratified[idx]
        second = stratified[idx + 1]
        if rng.random() < 0.5:
            _record(first, "arm_a_rules", block_id=block_id, role="paired_block")
            _record(second, "arm_b_frozen_model", block_id=block_id, role="paired_block")
        else:
            _record(first, "arm_b_frozen_model", block_id=block_id, role="paired_block")
            _record(second, "arm_a_rules", block_id=block_id, role="paired_block")

    if len(stratified) % 2 == 1:
        remainder = stratified[-1]
        odd_block_id = f"block-odd-{len(stratified) // 2:03d}"
        if arm_pair_counts["arm_a_rules"] < arm_pair_counts["arm_b_frozen_model"]:
            rem_arm: StudyArm = "arm_a_rules"
        elif arm_pair_counts["arm_b_frozen_model"] < arm_pair_counts["arm_a_rules"]:
            rem_arm = "arm_b_frozen_model"
        else:
            rem_arm = rng.choice(("arm_a_rules", "arm_b_frozen_model"))
        _record(remainder, rem_arm, block_id=odd_block_id, role="odd_unpaired")

    assignments.sort(key=lambda item: item.component_id)

    arm_a_prods = {p for c in assignments if c.arm == "arm_a_rules" for p in c.product_ids}
    arm_b_prods = {p for c in assignments if c.arm == "arm_b_frozen_model" for p in c.product_ids}
    arm_a_fams = {f for c in assignments if c.arm == "arm_a_rules" for f in c.family_ids}
    arm_b_fams = {f for c in assignments if c.arm == "arm_b_frozen_model" for f in c.family_ids}
    arm_a_ids = {c.component_id for c in assignments if c.arm == "arm_a_rules"}
    arm_b_ids = {c.component_id for c in assignments if c.arm == "arm_b_frozen_model"}
    if arm_a_prods & arm_b_prods or arm_a_fams & arm_b_fams or arm_a_ids & arm_b_ids:
        raise ReviewStudyError(
            "cross_arm_leakage",
            "Randomization produced overlapping products, families, or components across arms",
        )
    return assignments, arm_cands


def _prepare_study_context(
    *,
    study_id: str,
    study_mode: StudyMode,
    capture_dir: Path | None,
    capture_manifest: CaptureManifest | None,
    products: Sequence[CohortProduct] | None,
    bundle_path: Path,
    verified_bundle: VerifiedFrozenBundle | None,
    pilot_labels_path: Path | None,
    prospective_manifest: ProspectiveManifest | None,
    prospective_manifest_path: Path | None,
    extra_excluded_product_ids: Sequence[int],
    extra_excluded_family_ids: Sequence[str],
    cutoff_at: datetime | None,
    as_of: datetime | None,
    max_capture_age_days: int,
    require_fresh_capture: bool,
    expected_source_state_sha256: str | None,
    verify_code_digests: bool,
    repo_root: Path | None,
    min_candidate_score: float,
    budget_per_arm: int | None,
    min_components_per_arm: int,
    seed: int,
) -> tuple[
    StudyReadinessReport,
    CaptureManifest | None,
    dict[int, CohortProduct],
    VerifiedFrozenBundle | None,
    list[ComponentAssignment],
    dict[str, list[CandidatePair]],
    str,
    set[str],
    ProspectiveManifest | None,
]:
    if max_capture_age_days < 0:
        raise ReviewStudyError("invalid_max_capture_age", "max_capture_age_days must be >= 0")
    if not 0.0 <= min_candidate_score <= 1.0:
        raise ReviewStudyError(
            "invalid_min_candidate_score", "min_candidate_score must be in [0, 1]"
        )
    if min_components_per_arm < 1:
        raise ReviewStudyError("invalid_min_components", "min_components_per_arm must be >= 1")
    if budget_per_arm is not None and budget_per_arm < 1:
        raise ReviewStudyError("invalid_budget", "budget_per_arm must be >= 1")

    now_utc = ensure_utc(as_of) if as_of is not None else datetime.now(UTC)
    reasons: list[str] = []

    loaded_prosp_manifest = prospective_manifest
    if loaded_prosp_manifest is None and prospective_manifest_path is not None:
        try:
            loaded_prosp_manifest = load_prospective_manifest(prospective_manifest_path)
        except ProspectiveEvaluationError:
            reasons.append("invalid_prospective_manifest")

    effective_cutoff = ensure_utc(cutoff_at) if cutoff_at is not None else None
    if loaded_prosp_manifest is not None:
        if loaded_prosp_manifest.cutoff_at is None:
            reasons.append("missing_cutoff")
        else:
            manifest_cutoff = ensure_utc(loaded_prosp_manifest.cutoff_at)
            if effective_cutoff is None:
                effective_cutoff = manifest_cutoff
            elif effective_cutoff != manifest_cutoff:
                reasons.append("cutoff_at_mismatch")
    if study_mode == "prospective":
        if effective_cutoff is None:
            reasons.append("missing_prospective_cutoff")
        elif effective_cutoff > now_utc:
            reasons.append("future_prospective_cutoff")

    cap_manifest, loaded_products, cap_reasons = _load_capture_inputs(
        capture_dir=capture_dir,
        capture_manifest=capture_manifest,
        products=products,
    )
    reasons.extend(cap_reasons)

    cohort_name = cap_manifest.cohort if cap_manifest is not None else COHORT_ID
    if cap_manifest is not None:
        if cap_manifest.captured_at > now_utc:
            reasons.append("future_captured_at")
        if cap_manifest.source_fetched_at is not None and cap_manifest.source_fetched_at > now_utc:
            reasons.append("future_source_fetched_at")
        if (
            expected_source_state_sha256 is not None
            and cap_manifest.source_state_sha256 != expected_source_state_sha256
        ):
            reasons.append("source_state_sha256_mismatch")
        if require_fresh_capture and cap_manifest.source_fetched_at is None:
            reasons.append("unknown_capture_freshness")
        if cap_manifest.source_fetched_at is not None and (
            now_utc - cap_manifest.source_fetched_at > timedelta(days=max_capture_age_days)
        ):
            reasons.append("stale_capture")

    verified, bundle_err = _load_verified_bundle(
        bundle_path=bundle_path,
        verified_bundle=verified_bundle,
        cohort=cohort_name,
        verify_code_digests=verify_code_digests,
        repo_root=repo_root,
    )
    if bundle_err is not None:
        reasons.append(bundle_err)

    pilot_by_id = {}
    if pilot_labels_path is not None and pilot_labels_path.is_file():
        pilot_by_id = {pair.pair_id: pair for pair in load_labeled_pairs(pilot_labels_path)}
    elif study_mode == "prospective" and loaded_prosp_manifest is None:
        reasons.append("missing_pilot_labels")

    all_pilot_pair_ids: set[str] = set(pilot_by_id)
    train_cal_pair_ids: set[str] = set()
    if verified is not None:
        split_assignments = verified.bundle.provenance.split_assignments
        for split_ids in split_assignments.values():
            all_pilot_pair_ids.update(split_ids)
        train_cal_pair_ids = set(split_assignments["train_tune"]) | set(
            split_assignments["calibration"]
        )

    excluded_product_ids: set[int] = set(extra_excluded_product_ids)
    excluded_family_ids: set[str] = set(extra_excluded_family_ids)
    if study_mode == "prospective":
        if loaded_prosp_manifest is None and "invalid_prospective_manifest" not in reasons:
            reasons.append("missing_prospective_manifest")
        if effective_cutoff is None:
            reasons.append("missing_cutoff")

        if cap_manifest is not None:
            if cap_manifest.captured_at > now_utc or (
                cap_manifest.source_fetched_at is not None
                and cap_manifest.source_fetched_at > now_utc
            ):
                reasons.append("future_capture_clock")
            if (
                cap_manifest.source_fetched_at is not None
                and cap_manifest.captured_at < cap_manifest.source_fetched_at
            ):
                reasons.append("inconsistent_capture_clocks")

        for pair in pilot_by_id.values():
            excluded_product_ids.add(pair.left_product_id)
            excluded_product_ids.add(pair.right_product_id)
            excluded_family_ids.add(pair.family_id)
        if loaded_prosp_manifest is not None:
            if (
                loaded_prosp_manifest.cutoff_at is not None
                and loaded_prosp_manifest.created_at > loaded_prosp_manifest.cutoff_at
            ):
                reasons.append("inconsistent_manifest_clocks")
            if loaded_prosp_manifest.created_at > now_utc or (
                loaded_prosp_manifest.cutoff_at is not None
                and loaded_prosp_manifest.cutoff_at > now_utc
            ):
                reasons.append("future_manifest_clock")
            if loaded_prosp_manifest.cutoff_at is not None:
                try:
                    verify_prospective_manifest(
                        loaded_prosp_manifest,
                        pilot_labels_path=pilot_labels_path,
                        bundle_path=bundle_path,
                        verified_bundle=verified,
                        verify_code_digests=verify_code_digests,
                        repo_root=repo_root,
                    )
                except ProspectiveEvaluationError as exc:
                    reasons.append(exc.code)
            excluded_product_ids.update(loaded_prosp_manifest.inspected_product_ids)
            excluded_family_ids.update(loaded_prosp_manifest.inspected_family_ids)
            if loaded_prosp_manifest.cohort != cohort_name:
                reasons.append("manifest_cohort_mismatch")
            if (
                cap_manifest is not None
                and loaded_prosp_manifest.evaluation_policy.require_post_cutoff_capture
                and cap_manifest.source_state_sha256 == loaded_prosp_manifest.source_state_sha256
            ):
                reasons.append("pilot_state_reuse")
        if (
            cap_manifest is not None
            and effective_cutoff is not None
            and (
                cap_manifest.captured_at < effective_cutoff
                or (
                    cap_manifest.source_fetched_at is not None
                    and cap_manifest.source_fetched_at < effective_cutoff
                )
            )
        ):
            reasons.append("pre_cutoff_capture")

    prod_by_id = {prod.product_id: prod for prod in loaded_products}
    if loaded_products:
        all_candidates, _ = generate_baseline_candidates(
            loaded_products, min_score=min_candidate_score
        )
    else:
        all_candidates = []

    if study_mode == "prospective":
        unknown_avail_excluded = 0

        def _is_product_excluded(prod: CohortProduct) -> bool:
            if prod.product_id in excluded_product_ids or prod.family_id in excluded_family_ids:
                return True
            # Unknown availability cannot establish that a product follows the frozen cutoff.
            return (
                effective_cutoff is None
                or prod.available_at is None
                or prod.available_at.utcoffset() is None
                or prod.available_at <= effective_cutoff
                or prod.available_at > now_utc
                or (cap_manifest is not None and prod.available_at > cap_manifest.captured_at)
            )

        excluded_products_in_capture: list[CohortProduct] = []
        for prod in loaded_products:
            if _is_product_excluded(prod):
                excluded_products_in_capture.append(prod)
                if prod.available_at is None:
                    unknown_avail_excluded += 1

        excluded_families_in_capture = {
            p.family_id
            for p in excluded_products_in_capture
            if p.family_id in excluded_family_ids or p.product_id in excluded_product_ids
        }
        eligible_candidates: list[CandidatePair] = []
        for cand in all_candidates:
            left = prod_by_id[cand.left_product_id]
            right = prod_by_id[cand.right_product_id]
            if (
                _is_product_excluded(left)
                or _is_product_excluded(right)
                or cand.family_id in excluded_family_ids
                or cand.pair_id in all_pilot_pair_ids
            ):
                if cand.family_id in excluded_family_ids:
                    excluded_families_in_capture.add(cand.family_id)
                continue
            eligible_candidates.append(cand)

        exclusion_summary = ExclusionSummary(
            exclude_inspected_pilot_products=True,
            exclude_inspected_pilot_families=True,
            excluded_product_count=len(excluded_products_in_capture),
            excluded_family_count=len(excluded_families_in_capture),
            excluded_pair_count=len(all_candidates) - len(eligible_candidates),
            unknown_availability_excluded_count=unknown_avail_excluded,
        )
        eligible_product_count = len(loaded_products) - len(excluded_products_in_capture)
    else:
        eligible_candidates = [
            cand for cand in all_candidates if cand.pair_id not in train_cal_pair_ids
        ]
        exclusion_summary = ExclusionSummary(
            exclude_inspected_pilot_products=False,
            exclude_inspected_pilot_families=False,
            excluded_product_count=0,
            excluded_family_count=0,
            excluded_pair_count=len(all_candidates) - len(eligible_candidates),
            unknown_availability_excluded_count=0,
        )
        eligible_product_count = len(loaded_products)

    if not eligible_candidates:
        reasons.append("zero_eligible_candidates")

    components = _cluster_candidates_union_find(eligible_candidates, prod_by_id)
    candidate_pool_sha256 = _compute_candidate_pool_sha256(eligible_candidates)

    component_assignments: list[ComponentAssignment] = []
    arm_cands: dict[str, list[CandidatePair]] = {
        "arm_a_rules": [],
        "arm_b_frozen_model": [],
    }
    if components:
        component_assignments, arm_cands = _randomize_components_paired(
            components,
            seed=seed,
            study_id=study_id,
            candidate_pool_sha256=candidate_pool_sha256,
        )

    arm_a_comp_count = sum(1 for c in component_assignments if c.arm == "arm_a_rules")
    arm_b_comp_count = sum(1 for c in component_assignments if c.arm == "arm_b_frozen_model")
    arm_a_pair_count = len(arm_cands["arm_a_rules"])
    arm_b_pair_count = len(arm_cands["arm_b_frozen_model"])
    max_equal_budget = min(arm_a_pair_count, arm_b_pair_count)

    if len(components) < 2 or arm_a_comp_count == 0 or arm_b_comp_count == 0:
        reasons.append("insufficient_connected_components")
    elif arm_a_comp_count < min_components_per_arm or arm_b_comp_count < min_components_per_arm:
        reasons.append("insufficient_components_per_arm")

    if max_equal_budget < 1:
        reasons.append("zero_equal_arm_budget")
    elif budget_per_arm is not None and max_equal_budget < budget_per_arm:
        reasons.append("insufficient_arm_capacity")

    dedup_reasons = tuple(dict.fromkeys(reasons))
    readiness = StudyReadinessReport(
        study_mode=study_mode,
        ready=len(dedup_reasons) == 0,
        reasons=dedup_reasons,
        cohort=cohort_name,
        capture_id=cap_manifest.capture_id if cap_manifest is not None else None,
        capture_sha256=cap_manifest.capture_sha256() if cap_manifest is not None else None,
        source_state_sha256=(
            cap_manifest.source_state_sha256 if cap_manifest is not None else None
        ),
        captured_at=cap_manifest.captured_at if cap_manifest is not None else None,
        source_fetched_at=cap_manifest.source_fetched_at if cap_manifest is not None else None,
        cutoff_at=effective_cutoff,
        total_products=len(loaded_products),
        eligible_products=eligible_product_count,
        total_candidates=len(all_candidates),
        eligible_candidates=len(eligible_candidates),
        eligible_components=len(components),
        arm_a_components=arm_a_comp_count,
        arm_b_components=arm_b_comp_count,
        arm_a_candidate_pairs=arm_a_pair_count,
        arm_b_candidate_pairs=arm_b_pair_count,
        max_equal_budget_per_arm=max_equal_budget,
        requested_budget_per_arm=budget_per_arm,
        min_components_per_arm=min_components_per_arm,
        exclusion_summary=exclusion_summary,
    )
    return (
        readiness,
        cap_manifest,
        prod_by_id,
        verified,
        component_assignments,
        arm_cands,
        candidate_pool_sha256,
        all_pilot_pair_ids,
        loaded_prosp_manifest,
    )


def assess_study_readiness(
    *,
    study_id: str = "study-v1",
    study_mode: StudyMode = "prospective",
    capture_dir: Path | None = DEFAULT_CAPTURE_DIR,
    capture_manifest: CaptureManifest | None = None,
    products: Sequence[CohortProduct] | None = None,
    bundle_path: Path = DEFAULT_FROZEN_BUNDLE_PATH,
    verified_bundle: VerifiedFrozenBundle | None = None,
    pilot_labels_path: Path | None = DEFAULT_PILOT_LABELS_PATH,
    prospective_manifest: ProspectiveManifest | None = None,
    prospective_manifest_path: Path | None = None,
    extra_excluded_product_ids: Sequence[int] = (),
    extra_excluded_family_ids: Sequence[str] = (),
    cutoff_at: datetime | None = None,
    as_of: datetime | None = None,
    max_capture_age_days: int = 30,
    require_fresh_capture: bool = True,
    expected_source_state_sha256: str | None = None,
    verify_code_digests: bool = False,
    repo_root: Path | None = None,
    min_candidate_score: float = 0.05,
    budget_per_arm: int | None = None,
    min_components_per_arm: int = 3,
    seed: int = 42,
) -> StudyReadinessReport:
    """Assess whether an immutable capture supports an uncontaminated two-arm review study."""
    readiness, *_ = _prepare_study_context(
        study_id=study_id,
        study_mode=study_mode,
        capture_dir=capture_dir,
        capture_manifest=capture_manifest,
        products=products,
        bundle_path=bundle_path,
        verified_bundle=verified_bundle,
        pilot_labels_path=pilot_labels_path,
        prospective_manifest=prospective_manifest,
        prospective_manifest_path=prospective_manifest_path,
        extra_excluded_product_ids=extra_excluded_product_ids,
        extra_excluded_family_ids=extra_excluded_family_ids,
        cutoff_at=cutoff_at,
        as_of=as_of,
        max_capture_age_days=max_capture_age_days,
        require_fresh_capture=require_fresh_capture,
        expected_source_state_sha256=expected_source_state_sha256,
        verify_code_digests=verify_code_digests,
        repo_root=repo_root,
        min_candidate_score=min_candidate_score,
        budget_per_arm=budget_per_arm,
        min_components_per_arm=min_components_per_arm,
        seed=seed,
    )
    return readiness


def _publish_study_artifacts(
    *,
    out_dir: Path,
    pack: BlindReviewPack,
    manifest: EvaluatorAssignmentManifest,
    readiness: StudyReadinessReport,
) -> tuple[Path, Path, Path]:
    """Write blind study freeze artifacts atomically while rejecting conflicts or partial state."""
    pack_path = out_dir / "blind_review_pack.json"
    manifest_path = out_dir / "evaluator_manifest.json"
    readiness_path = out_dir / "study_readiness.json"
    targets = (pack_path, manifest_path, readiness_path)
    existing = [path for path in targets if path.exists()]

    if len(existing) == len(targets):
        try:
            existing_pack = load_blind_review_pack(pack_path)
            existing_manifest = load_evaluator_manifest(manifest_path)
            existing_readiness = StudyReadinessReport.model_validate_json(
                readiness_path.read_text(encoding="utf-8")
            )
        except Exception as exc:
            raise ReviewStudyError(
                "corrupt_existing_study_freeze",
                f"Existing study artifacts under {out_dir} failed validation: {exc}",
            ) from exc

        if (
            existing_manifest.reviewer_pack_sha256 != existing_pack.pack_content_sha256
            or existing_manifest.compute_manifest_sha256()
            != existing_pack.evaluator_manifest_sha256
            or existing_readiness.study_mode != existing_pack.study_mode
        ):
            raise ReviewStudyError(
                "corrupt_existing_study_freeze",
                f"Existing study artifacts under {out_dir} have inconsistent cross-bindings",
            )

        if (
            existing_pack.pack_content_sha256 == pack.pack_content_sha256
            and existing_manifest.compute_manifest_sha256() == manifest.compute_manifest_sha256()
            and existing_manifest.reviewer_pack_sha256 == manifest.reviewer_pack_sha256
            and existing_manifest.seed == manifest.seed
            and existing_manifest.study_id == manifest.study_id
            and existing_manifest.study_mode == manifest.study_mode
            and existing_manifest.prospective_manifest_sha256
            == manifest.prospective_manifest_sha256
        ):
            return pack_path, manifest_path, readiness_path

        raise ReviewStudyError(
            "immutable_study_freeze_conflict",
            f"Refusing to overwrite immutable study freeze under {out_dir} with differing "
            "seed, source, policy, model, or assignment",
        )

    if existing:
        missing_names = ", ".join(path.name for path in targets if not path.exists())
        raise ReviewStudyError(
            "partial_existing_study_freeze",
            f"Incomplete study directory under {out_dir}; missing {missing_names}",
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    nonce = uuid.uuid4().hex
    staged = [
        (
            pack_path,
            pack_path.with_name(f".{pack_path.name}.{nonce}.tmp"),
            pack.model_dump_json(indent=2) + "\n",
        ),
        (
            manifest_path,
            manifest_path.with_name(f".{manifest_path.name}.{nonce}.tmp"),
            manifest.model_dump_json(indent=2) + "\n",
        ),
        (
            readiness_path,
            readiness_path.with_name(f".{readiness_path.name}.{nonce}.tmp"),
            readiness.model_dump_json(indent=2) + "\n",
        ),
    ]
    try:
        for _target, tmp_path, content in staged:
            tmp_path.write_text(content, encoding="utf-8")
        # Verify all staged payloads before committing any final path.
        load_blind_review_pack(staged[0][1])
        load_evaluator_manifest(staged[1][1])
        StudyReadinessReport.model_validate_json(staged[2][1].read_text(encoding="utf-8"))
        for target_path, tmp_path, _content in staged:
            os.replace(tmp_path, target_path)
    finally:
        for _target, tmp_path, _content in staged:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

    return pack_path, manifest_path, readiness_path


def _to_blind_product(product: CohortProduct) -> MatchingQueueProduct:
    return MatchingQueueProduct(
        product_id=product.product_id,
        code=product.code,
        name=product.product_name,
        brand=product.brands,
        quantity=product.quantity_raw,
        source_url=f"https://world.openfoodfacts.org/product/{product.code}",
    )


def build_blind_review_study(
    *,
    study_id: str,
    study_mode: StudyMode = "prospective",
    budget_per_arm: int = 12,
    capture_dir: Path | None = DEFAULT_CAPTURE_DIR,
    capture_manifest: CaptureManifest | None = None,
    products: Sequence[CohortProduct] | None = None,
    bundle_path: Path = DEFAULT_FROZEN_BUNDLE_PATH,
    verified_bundle: VerifiedFrozenBundle | None = None,
    pilot_labels_path: Path | None = DEFAULT_PILOT_LABELS_PATH,
    prospective_manifest: ProspectiveManifest | None = None,
    prospective_manifest_path: Path | None = None,
    extra_excluded_product_ids: Sequence[int] = (),
    extra_excluded_family_ids: Sequence[str] = (),
    cutoff_at: datetime | None = None,
    as_of: datetime | None = None,
    max_capture_age_days: int = 30,
    require_fresh_capture: bool = True,
    expected_source_state_sha256: str | None = None,
    verify_code_digests: bool = False,
    repo_root: Path | None = None,
    min_candidate_score: float = 0.05,
    min_components_per_arm: int = 3,
    seed: int = 42,
    out_dir: Path | None = None,
) -> BlindReviewStudyBuildResult:
    """Build a blinded equal-budget two-arm study pack and private evaluator manifest."""
    if not study_id.strip():
        raise ReviewStudyError("invalid_study_id", "study_id must be non-empty")

    now_utc = ensure_utc(as_of) if as_of is not None else datetime.now(UTC)
    (
        readiness,
        cap_manifest,
        prod_by_id,
        verified,
        component_assignments,
        arm_cands,
        candidate_pool_sha256,
        all_pilot_pair_ids,
        loaded_prosp_manifest,
    ) = _prepare_study_context(
        study_id=study_id,
        study_mode=study_mode,
        capture_dir=capture_dir,
        capture_manifest=capture_manifest,
        products=products,
        bundle_path=bundle_path,
        verified_bundle=verified_bundle,
        pilot_labels_path=pilot_labels_path,
        prospective_manifest=prospective_manifest,
        prospective_manifest_path=prospective_manifest_path,
        extra_excluded_product_ids=extra_excluded_product_ids,
        extra_excluded_family_ids=extra_excluded_family_ids,
        cutoff_at=cutoff_at,
        as_of=now_utc,
        max_capture_age_days=max_capture_age_days,
        require_fresh_capture=require_fresh_capture,
        expected_source_state_sha256=expected_source_state_sha256,
        verify_code_digests=verify_code_digests,
        repo_root=repo_root,
        min_candidate_score=min_candidate_score,
        budget_per_arm=budget_per_arm,
        min_components_per_arm=min_components_per_arm,
        seed=seed,
    )
    if not readiness.ready or cap_manifest is None or verified is None:
        primary_code = readiness.reasons[0] if readiness.reasons else "study_not_ready"
        raise ReviewStudyError(
            primary_code,
            f"Study {study_id!r} ({study_mode}) is not ready: {', '.join(readiness.reasons)}",
        )

    pair_to_component_id: dict[str, str] = {}
    comp_by_id = {comp.component_id: comp for comp in component_assignments}
    prod_to_component_id: dict[int, str] = {}
    for comp in component_assignments:
        for pid in comp.product_ids:
            prod_to_component_id[pid] = comp.component_id
    for arm_list in arm_cands.values():
        for cand in arm_list:
            comp_id = prod_to_component_id[cand.left_product_id]
            pair_to_component_id[cand.pair_id] = comp_id

    # Arm A selects purely by deterministic baseline rule ranking without touching model scores.
    arm_a_sorted = sorted(
        arm_cands["arm_a_rules"],
        key=lambda c: (-round(c.baseline_score, 6), c.pair_id),
    )[:budget_per_arm]

    # Arm B scores only Arm B components with the verified frozen bundle and routes via _route_pair.
    arm_b_pool = sorted(arm_cands["arm_b_frozen_model"], key=lambda c: c.pair_id)
    arm_b_pairs = [
        (prod_by_id[c.left_product_id], prod_by_id[c.right_product_id]) for c in arm_b_pool
    ]
    arm_b_scores = score_cohort_pairs(verified.bundle, arm_b_pairs)
    arm_b_scored: list[tuple[CandidatePair, float, DecisionState]] = []
    for cand, (left, right), raw_score in zip(arm_b_pool, arm_b_pairs, arm_b_scores, strict=True):
        state, _unresolved, _reasons = _route_pair(
            raw_score, verified.bundle.frozen_threshold, left, right
        )
        arm_b_scored.append((cand, raw_score, state))

    arm_b_sorted = sorted(
        arm_b_scored,
        key=lambda row: (_ARM_B_PRIORITY[row[2]], -round(row[1], 6), row[0].pair_id),
    )[:budget_per_arm]

    selected_entries: list[
        tuple[
            StudyArm,
            int,
            CandidatePair,
            float | None,
            DecisionState | None,
        ]
    ] = []
    for rank_idx, cand in enumerate(arm_a_sorted, start=1):
        selected_entries.append(("arm_a_rules", rank_idx, cand, None, None))
    for rank_idx, (cand, raw_score, state) in enumerate(arm_b_sorted, start=1):
        selected_entries.append(
            ("arm_b_frozen_model", rank_idx, cand, round(raw_score, 6), state)
        )

    pres_seed_bytes = f"{seed}:{study_id}:{candidate_pool_sha256}:presentation".encode()
    pres_rng = random.Random(int.from_bytes(hashlib.sha256(pres_seed_bytes).digest(), "big"))
    pres_rng.shuffle(selected_entries)

    id_width = max(3, len(str(len(selected_entries))))
    blind_items: list[BlindReviewItem] = []
    item_mappings: list[ItemAssignmentMapping] = []

    for order_idx, (arm, arm_rank, cand, model_score, item_state) in enumerate(
        selected_entries, start=1
    ):
        assignment_item_id = f"item-{order_idx:0{id_width}d}"
        left = prod_by_id[cand.left_product_id]
        right = prod_by_id[cand.right_product_id]
        comp_id = pair_to_component_id[cand.pair_id]
        assert comp_by_id[comp_id].arm == arm

        blind_items.append(
            BlindReviewItem(
                assignment_item_id=assignment_item_id,
                presentation_order=order_idx,
                pair_id=cand.pair_id,
                left=_to_blind_product(left),
                right=_to_blind_product(right),
            )
        )
        item_mappings.append(
            ItemAssignmentMapping(
                assignment_item_id=assignment_item_id,
                presentation_order=order_idx,
                pair_id=cand.pair_id,
                component_id=comp_id,
                arm=arm,
                arm_rank=arm_rank,
                family_id=cand.family_id,
                model_score=model_score,
                baseline_score=round(cand.baseline_score, 6),
                decision_state=item_state,
                pilot_pair_status=(
                    "inspected_pilot"
                    if cand.pair_id in all_pilot_pair_ids
                    else "unreviewed_candidate"
                ),
            )
        )

    capture_sha = cap_manifest.capture_sha256()
    b = verified.bundle
    placeholder_hash = "0" * 64

    arm_a_eligible_pairs = len(arm_cands["arm_a_rules"])
    arm_b_eligible_pairs = len(arm_cands["arm_b_frozen_model"])
    odd_policy: Literal["coin_flip_balance_fallback", "even_paired_only"] = (
        "coin_flip_balance_fallback"
        if any(c.randomization_role == "odd_unpaired" for c in component_assignments)
        else "even_paired_only"
    )
    manifest_draft = EvaluatorAssignmentManifest(
        study_id=study_id,
        study_mode=study_mode,
        created_at=now_utc,
        cutoff_at=readiness.cutoff_at,
        prospective_manifest_id=(
            loaded_prosp_manifest.manifest_id if loaded_prosp_manifest is not None else None
        ),
        prospective_manifest_sha256=(
            loaded_prosp_manifest.manifest_sha256()
            if loaded_prosp_manifest is not None
            else None
        ),
        seed=seed,
        odd_component_policy=odd_policy,
        cohort=cap_manifest.cohort,
        capture_id=cap_manifest.capture_id,
        capture_sha256=capture_sha,
        source_state_sha256=cap_manifest.source_state_sha256,
        candidate_pool_sha256=candidate_pool_sha256,
        reviewer_pack_sha256=placeholder_hash,
        model_version=b.model_version,
        bundle_id=b.bundle_id,
        model_bundle_sha256=verified.bundle_file_sha256,
        model_parameters_sha256=b.model_parameters_sha256,
        feature_version=b.feature_version,
        feature_schema_sha256=b.feature_schema_sha256,
        feature_implementation_sha256=b.provenance.feature_implementation_sha256,
        frozen_threshold=b.frozen_threshold,
        budget_per_arm=budget_per_arm,
        arm_a_eligible_pairs=arm_a_eligible_pairs,
        arm_b_eligible_pairs=arm_b_eligible_pairs,
        selection_truncation_active=(
            arm_a_eligible_pairs > budget_per_arm or arm_b_eligible_pairs > budget_per_arm
        ),
        exclusion_policy=readiness.exclusion_summary,
        component_assignments=tuple(component_assignments),
        item_mappings=tuple(item_mappings),
    )
    evaluator_manifest_sha256 = manifest_draft.compute_manifest_sha256()

    pack_draft = BlindReviewPack(
        study_id=study_id,
        study_mode=study_mode,
        created_at=now_utc,
        cutoff_at=readiness.cutoff_at,
        cohort=cap_manifest.cohort,
        capture_id=cap_manifest.capture_id,
        capture_sha256=capture_sha,
        source_state_sha256=cap_manifest.source_state_sha256,
        min_candidate_score=min_candidate_score,
        budget_per_arm=budget_per_arm,
        total_assigned_items=len(blind_items),
        evaluator_manifest_sha256=evaluator_manifest_sha256,
        pack_content_sha256=placeholder_hash,
        items=tuple(blind_items),
    )
    pack_sha = pack_draft.compute_content_sha256()
    pack = pack_draft.model_copy(update={"pack_content_sha256": pack_sha})
    assert_pack_is_blinded(pack.model_dump(mode="json"))

    manifest = manifest_draft.model_copy(update={"reviewer_pack_sha256": pack_sha})

    pack_path: Path | None = None
    manifest_path: Path | None = None
    readiness_path: Path | None = None
    if out_dir is not None:
        pack_path, manifest_path, readiness_path = _publish_study_artifacts(
            out_dir=out_dir,
            pack=pack,
            manifest=manifest,
            readiness=readiness,
        )

    return BlindReviewStudyBuildResult(
        readiness=readiness,
        pack=pack,
        manifest=manifest,
        pack_path=pack_path,
        manifest_path=manifest_path,
        readiness_path=readiness_path,
    )


def verify_blind_review_pack_payload(payload: Mapping[str, Any]) -> BlindReviewPack:
    """Verify blinding invariants, canonical pack_content_sha256, and schema for a pack dict."""
    assert_pack_is_blinded(payload)
    expected_sha = payload.get("pack_content_sha256")
    if not isinstance(expected_sha, str):
        raise ReviewStudyError(
            "missing_pack_hash", "BlindReviewPack is missing pack_content_sha256"
        )
    actual_sha = compute_pack_content_sha256(payload)
    if actual_sha != expected_sha:
        raise ReviewStudyError(
            "pack_hash_mismatch",
            f"BlindReviewPack hash mismatch: expected {expected_sha}, computed {actual_sha}",
        )
    try:
        return BlindReviewPack.model_validate(payload)
    except Exception as exc:
        raise ReviewStudyError("invalid_pack_schema", f"Invalid BlindReviewPack: {exc}") from exc


def load_blind_review_pack(path: Path) -> BlindReviewPack:
    """Load and cryptographically verify a BlindReviewPack JSON file."""
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ReviewStudyError("invalid_pack_json", f"Failed to parse pack {path}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ReviewStudyError("invalid_pack_json", f"Pack root must be a JSON object: {path}")
    return verify_blind_review_pack_payload(parsed)


def load_evaluator_manifest(path: Path) -> EvaluatorAssignmentManifest:
    """Load and validate a private EvaluatorAssignmentManifest JSON file."""
    try:
        return EvaluatorAssignmentManifest.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ReviewStudyError(
            "invalid_evaluator_manifest", f"Failed to load evaluator manifest {path}: {exc}"
        ) from exc


__all__ = [
    "FORBIDDEN_PACK_KEYS",
    "FORBIDDEN_PACK_VALUES",
    "BlindReviewItem",
    "BlindReviewPack",
    "BlindReviewStudyBuildResult",
    "ComponentAssignment",
    "EvaluatorAssignmentManifest",
    "ExclusionSummary",
    "ItemAssignmentMapping",
    "ReviewStudyError",
    "StudyArm",
    "StudyMode",
    "StudyReadinessReport",
    "assert_pack_is_blinded",
    "assess_study_readiness",
    "build_blind_review_study",
    "canonical_json_sha256",
    "compute_evaluator_manifest_sha256",
    "compute_pack_content_sha256",
    "load_blind_review_pack",
    "load_evaluator_manifest",
    "verify_blind_review_pack_payload",
]
