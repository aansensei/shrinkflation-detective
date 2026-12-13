"""Blinded two-arm matching study session validation, estimands, and cluster inference."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
import statistics
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from services.ingestion.quantity_evidence import DEFAULT_REGISTRY_PATH
from services.ml.macro_bridge.interface import ensure_utc
from services.ml.matching.cohort import _write_text_atomic
from services.ml.matching.review_events import (
    ReviewEvent,
    ReviewEventBundle,
    ReviewEventError,
    ReviewLog,
    load_review_log_jsonl,
    validate_event_source_codes,
)
from services.ml.matching.review_study import (
    BlindReviewPack,
    ComponentAssignment,
    EvaluatorAssignmentManifest,
    ItemAssignmentMapping,
    ReviewStudyError,
    StudyArm,
    StudyMode,
    assert_pack_is_blinded,
    load_blind_review_pack,
    load_evaluator_manifest,
)

_HEX64_RE = r"^[0-9a-f]{64}$"
_MAX_EXACT_BLOCKS = 13
_MAX_EXACT_COMBINATIONS = 12870
_MAX_EVENT_ACTIVE_MS = 1_800_000


class ReviewStudyAnalysisError(ReviewStudyError):
    """Raised when study analysis inputs fail hash binding, schema, or integrity checks."""


class BlindReviewSessionExport(BaseModel):
    """Browser-exported blind review session payload validated before unblinding."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    kind: Literal["matching_blind_study_session"] = "matching_blind_study_session"
    study_id: str = Field(min_length=2, max_length=120)
    study_mode: StudyMode
    cohort: str = Field(min_length=1, max_length=120)
    source_state_sha256: str = Field(pattern=_HEX64_RE)
    pack_content_sha256: str = Field(pattern=_HEX64_RE)
    evaluator_manifest_sha256: str = Field(pattern=_HEX64_RE)
    session_status: Literal["in_progress", "completed", "incomplete_export"]
    assigned_total: int = Field(ge=1)
    completed_unique_pairs: int = Field(ge=0)
    started_at: datetime
    exported_at: datetime
    events: tuple[ReviewEvent, ...]

    @field_validator("started_at", "exported_at")
    @classmethod
    def _require_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @model_validator(mode="after")
    def _validate_session(self) -> BlindReviewSessionExport:
        if self.exported_at < self.started_at:
            raise ValueError("exported_at cannot precede started_at")
        if self.completed_unique_pairs > self.assigned_total:
            raise ValueError("completed_unique_pairs cannot exceed assigned_total")
        unique_pairs = {ev.pair_id for ev in self.events if ev.reviewer_role != "agent_suggestion"}
        if self.completed_unique_pairs != len(unique_pairs):
            raise ValueError("completed_unique_pairs must match unique pair_ids in events")
        return self


class ArmStudyMetrics(BaseModel):
    """Fixed-budget per-arm review outcomes and active duration statistics."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    arm: StudyArm
    budget_per_arm: int = Field(ge=1)
    assigned_components_count: int = Field(ge=0)
    represented_components_count: int = Field(ge=0)
    assigned_pairs_count: int = Field(ge=0)
    reviewed_pairs_count: int = Field(ge=0)
    independent_adjudicated_pairs_count: int = Field(ge=0)
    local_operator_only_pairs_count: int = Field(ge=0)
    usable_positive_pairs: int = Field(ge=0)
    comparable_false_pairs: int = Field(ge=0)
    confirmed_successor_pairs: int = Field(ge=0)
    adjudicated_usable_positive_pairs: int = Field(default=0, ge=0)
    adjudicated_comparable_false_pairs: int = Field(default=0, ge=0)
    adjudicated_confirmed_successor_pairs: int = Field(default=0, ge=0)
    local_operator_usable_positive_pairs: int = Field(default=0, ge=0)
    local_operator_comparable_false_pairs: int = Field(default=0, ge=0)
    unknown_pairs: int = Field(ge=0)
    skip_pairs: int = Field(ge=0)
    disagreement_pairs: int = Field(ge=0)
    unreviewed_pairs: int = Field(ge=0)
    usable_comparable_yield: float | None = Field(default=None, ge=0.0, le=1.0)
    adjudicated_usable_comparable_yield: float | None = Field(default=None, ge=0.0, le=1.0)
    local_operator_usable_comparable_yield: float | None = Field(default=None, ge=0.0, le=1.0)
    adjudicated_precision_among_reviewed: float | None = Field(default=None, ge=0.0, le=1.0)
    local_operator_precision_among_reviewed: float | None = Field(default=None, ge=0.0, le=1.0)
    unresolved_or_skip_rate: float = Field(ge=0.0, le=1.0)
    timed_pairs_count: int = Field(ge=0)
    timed_coverage_rate: float = Field(ge=0.0, le=1.0)
    total_active_duration_ms: int | None = Field(default=None, ge=0)
    median_active_duration_ms: float | None = Field(default=None, ge=0.0)
    mean_active_duration_ms: float | None = Field(default=None, ge=0.0)


class ArmContrastMetrics(BaseModel):
    """Arm B minus Arm A differences with block-randomized permutation and bootstrap CIs."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    delta_usable_comparable_yield: float | None = None
    delta_adjudicated_usable_comparable_yield: float | None = None
    delta_local_operator_yield: float | None = None
    delta_precision: float | None = None
    delta_median_active_duration_ms: float | None = None
    yield_ci_95: tuple[float, float] | None = None
    precision_ci_95: tuple[float, float] | None = None
    median_active_duration_ci_95: tuple[float, float] | None = None
    yield_p_value: float | None = Field(default=None, ge=0.0, le=1.0)
    precision_p_value: float | None = Field(default=None, ge=0.0, le=1.0)
    median_active_duration_p_value: float | None = Field(default=None, ge=0.0, le=1.0)
    permutation_method: Literal["exact", "monte_carlo", "unavailable"]
    permutation_count: int = Field(ge=0)
    bootstrap_resamples: int = Field(ge=0)


class BlindReviewStudyAnalysis(BaseModel):
    """Honest two-arm study report enforcing mode, adjudication, chronology, and design gates."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    kind: Literal["matching_blind_study_analysis"] = "matching_blind_study_analysis"
    study_id: str
    study_mode: StudyMode
    analyzed_at: datetime
    cohort: str
    capture_id: str
    capture_sha256: str = Field(pattern=_HEX64_RE)
    source_state_sha256: str = Field(pattern=_HEX64_RE)
    pack_content_sha256: str = Field(pattern=_HEX64_RE)
    evaluator_manifest_sha256: str = Field(pattern=_HEX64_RE)
    budget_per_arm: int = Field(ge=1)
    total_assigned_items: int = Field(ge=2)
    session_count: int = Field(ge=0)
    session_statuses: tuple[str, ...]
    total_events_ingested: int = Field(ge=0)
    correction_events: int = Field(ge=0)
    adjudication_events_ingested: int = Field(ge=0)
    first_review_order_follows_protocol: bool = True
    order_deviation_count: int = Field(default=0, ge=0)
    selection_truncation_active: bool = False
    estimand_description: str = ""
    effort_methodology_note: str = (
        "Operator active duration sums bounded visible active inspection ms across "
        "deduplicated initial and correction attempts; missing timings remain None and "
        "adjudicator durations never substitute for operator work."
    )
    promotion_gate_status: Literal["shadow_only"] = "shadow_only"
    independent_adjudication_complete: bool
    can_support_inference: bool
    insufficiency_reasons: tuple[str, ...]
    arm_a_rules: ArmStudyMetrics
    arm_b_frozen_model: ArmStudyMetrics
    contrast: ArmContrastMetrics

    @field_validator("analyzed_at")
    @classmethod
    def _require_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


@dataclass(frozen=True)
class _ComponentStats:
    component_id: str
    selected_n: int
    usable_pos_n: int
    comp_false_n: int
    durations_ms: tuple[int, ...]
    randomization_block_id: str | None = None
    randomization_role: Literal["paired_block", "odd_unpaired"] = "paired_block"


def load_blind_review_session(path: Path) -> BlindReviewSessionExport | ReviewEventBundle:
    """Load and validate a BlindReviewSessionExport or ReviewEventBundle JSON file."""
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ReviewStudyAnalysisError(
            "invalid_session_json", f"Failed to parse session JSON {path}: {exc}"
        ) from exc
    if not isinstance(parsed, dict):
        raise ReviewStudyAnalysisError(
            "invalid_session_json", f"Session root must be a JSON object: {path}"
        )
    kind = parsed.get("kind")
    try:
        if kind == "matching_blind_study_session":
            return BlindReviewSessionExport.model_validate(parsed)
        if kind == "matching_review_log":
            return ReviewEventBundle.model_validate(parsed)
    except Exception as exc:
        raise ReviewStudyAnalysisError(
            "invalid_session_schema", f"Invalid session schema in {path}: {exc}"
        ) from exc
    raise ReviewStudyAnalysisError(
        "invalid_session_kind",
        f"Unsupported session artifact kind {kind!r} in {path}",
    )


def _validate_pack_and_manifest_binding(
    pack: BlindReviewPack,
    manifest: EvaluatorAssignmentManifest,
    *,
    now_utc: datetime,
) -> tuple[dict[str, ItemAssignmentMapping], dict[str, Any]]:
    assert_pack_is_blinded(pack.model_dump(mode="json"))
    if pack.compute_content_sha256() != pack.pack_content_sha256:
        raise ReviewStudyAnalysisError(
            "pack_hash_mismatch", "BlindReviewPack pack_content_sha256 failed verification"
        )
    if pack.created_at > now_utc:
        raise ReviewStudyAnalysisError(
            "future_pack_created_at",
            "BlindReviewPack created_at lies in the future relative to as_of",
        )
    if pack.study_mode == "prospective" and pack.cutoff_at is None:
        raise ReviewStudyAnalysisError(
            "missing_cutoff", "Prospective BlindReviewPack requires cutoff_at"
        )
    if pack.cutoff_at is not None and pack.cutoff_at > now_utc:
        raise ReviewStudyAnalysisError(
            "future_cutoff", "BlindReviewPack cutoff_at lies in the future relative to as_of"
        )
    if manifest.study_id != pack.study_id:
        raise ReviewStudyAnalysisError("study_id_mismatch", "Manifest study_id differs from pack")
    if manifest.study_mode != pack.study_mode:
        raise ReviewStudyAnalysisError(
            "study_mode_mismatch", "Manifest study_mode differs from pack"
        )
    if manifest.cutoff_at != pack.cutoff_at:
        raise ReviewStudyAnalysisError(
            "cutoff_at_mismatch", "Manifest cutoff_at differs from pack"
        )
    if manifest.created_at != pack.created_at:
        raise ReviewStudyAnalysisError(
            "manifest_clock_mismatch", "Manifest created_at differs from pack"
        )
    if manifest.cohort != pack.cohort:
        raise ReviewStudyAnalysisError("cohort_mismatch", "Manifest cohort differs from pack")
    if manifest.capture_id != pack.capture_id or manifest.capture_sha256 != pack.capture_sha256:
        raise ReviewStudyAnalysisError(
            "capture_mismatch", "Manifest capture metadata differs from pack"
        )
    if manifest.source_state_sha256 != pack.source_state_sha256:
        raise ReviewStudyAnalysisError(
            "source_state_sha256_mismatch", "Manifest source_state_sha256 differs from pack"
        )
    if manifest.budget_per_arm != pack.budget_per_arm:
        raise ReviewStudyAnalysisError(
            "budget_mismatch", "Manifest budget_per_arm differs from pack"
        )
    if manifest.reviewer_pack_sha256 != pack.pack_content_sha256:
        raise ReviewStudyAnalysisError(
            "pack_manifest_binding_mismatch",
            "Manifest reviewer_pack_sha256 does not match pack_content_sha256",
        )
    if manifest.compute_manifest_sha256() != pack.evaluator_manifest_sha256:
        raise ReviewStudyAnalysisError(
            "evaluator_manifest_hash_mismatch",
            "Pack evaluator_manifest_sha256 does not match manifest content hash",
        )

    pack_by_pair = {item.pair_id: item for item in pack.items}
    map_by_pair = {m.pair_id: m for m in manifest.item_mappings}
    if set(pack_by_pair) != set(map_by_pair):
        raise ReviewStudyAnalysisError(
            "item_mapping_mismatch", "Manifest item_mappings do not cover exact pack pair_ids"
        )
    for pair_id, item in pack_by_pair.items():
        mapping = map_by_pair[pair_id]
        if (
            mapping.assignment_item_id != item.assignment_item_id
            or mapping.presentation_order != item.presentation_order
        ):
            raise ReviewStudyAnalysisError(
                "item_mapping_mismatch",
                f"Manifest mapping for {pair_id} disagrees with pack item metadata",
            )

    arm_a_count = sum(1 for m in manifest.item_mappings if m.arm == "arm_a_rules")
    arm_b_count = sum(1 for m in manifest.item_mappings if m.arm == "arm_b_frozen_model")
    if arm_a_count != pack.budget_per_arm or arm_b_count != pack.budget_per_arm:
        raise ReviewStudyAnalysisError(
            "unequal_arm_budget",
            f"Expected {pack.budget_per_arm} items per arm, got A={arm_a_count}, B={arm_b_count}",
        )
    return map_by_pair, pack_by_pair


def _quantile(sorted_vals: list[float], q: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = q * (len(sorted_vals) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    weight = pos - lo
    return sorted_vals[lo] * (1.0 - weight) + sorted_vals[hi] * weight


def _compute_arm_metrics(
    *,
    arm: StudyArm,
    budget_per_arm: int,
    assigned_components_count: int,
    mappings: Sequence[ItemAssignmentMapping],
    comp_assignments: Mapping[str, ComponentAssignment],
    op_resolved_by_pair: Mapping[str, Any],
    adj_resolved_by_pair: Mapping[str, Any],
    pair_durations_ms: Mapping[str, int | None],
) -> tuple[ArmStudyMetrics, list[_ComponentStats]]:
    by_comp: dict[str, list[ItemAssignmentMapping]] = defaultdict(list)
    for mapping in mappings:
        by_comp[mapping.component_id].append(mapping)

    reviewed = 0
    adjudicated = 0
    local_only = 0
    usable_pos = 0
    comp_false = 0
    confirmed_succ = 0
    adj_usable_pos = 0
    adj_comp_false = 0
    adj_confirmed_succ = 0
    local_usable_pos = 0
    local_comp_false = 0
    local_reviewed = 0
    unknown = 0
    skip = 0
    disagreement = 0
    unreviewed = 0
    durations_all: list[int] = []
    comp_stats: list[_ComponentStats] = []

    for comp_id in sorted(by_comp):
        comp_items = by_comp[comp_id]
        c_pos = 0
        c_false = 0
        c_durs: list[int] = []

        for mapping in comp_items:
            adj_res = adj_resolved_by_pair.get(mapping.pair_id)
            op_res = op_resolved_by_pair.get(mapping.pair_id)

            if adj_res is not None and adj_res.active_event is not None and not adj_res.is_stale:
                adjudicated += 1
                if adj_res.decision == "confirmed_successor":
                    if adj_res.is_confirmed_successor:
                        adj_usable_pos += 1
                        adj_confirmed_succ += 1
                elif adj_res.is_comparable is True:
                    adj_usable_pos += 1
                elif adj_res.is_comparable is False:
                    adj_comp_false += 1
                has_valid_adj = True
            else:
                has_valid_adj = False

            if op_res is not None and op_res.active_event is not None and not op_res.is_stale:
                local_reviewed += 1
                if op_res.decision == "confirmed_successor":
                    if op_res.is_confirmed_successor:
                        local_usable_pos += 1
                elif op_res.is_comparable is True:
                    local_usable_pos += 1
                elif op_res.is_comparable is False:
                    local_comp_false += 1
                has_valid_op = True
            else:
                has_valid_op = False

            # Primary outcome resolution: independent adjudication takes precedence when present.
            res = adj_res if has_valid_adj else (op_res if has_valid_op else None)
            if res is None or res.active_event is None or res.is_stale:
                unreviewed += 1
            else:
                reviewed += 1
                if not has_valid_adj and has_valid_op:
                    local_only += 1

                if res.decision == "unknown":
                    unknown += 1
                elif res.decision == "skip":
                    skip += 1
                elif res.decision == "disagreement":
                    disagreement += 1
                elif res.is_comparable is True:
                    if res.decision == "confirmed_successor":
                        if res.is_confirmed_successor:
                            usable_pos += 1
                            confirmed_succ += 1
                            c_pos += 1
                        else:
                            unreviewed += 1
                            reviewed -= 1
                    else:
                        usable_pos += 1
                        c_pos += 1
                elif res.is_comparable is False:
                    comp_false += 1
                    c_false += 1

            dur_ms = pair_durations_ms.get(mapping.pair_id)
            if dur_ms is not None:
                durations_all.append(dur_ms)
                c_durs.append(dur_ms)

        comp_meta = comp_assignments.get(comp_id)
        comp_stats.append(
            _ComponentStats(
                component_id=comp_id,
                selected_n=len(comp_items),
                usable_pos_n=c_pos,
                comp_false_n=c_false,
                durations_ms=tuple(c_durs),
                randomization_block_id=(
                    comp_meta.randomization_block_id if comp_meta is not None else None
                ),
                randomization_role=(
                    comp_meta.randomization_role if comp_meta is not None else "paired_block"
                ),
            )
        )

    adj_binary_denom = adj_usable_pos + adj_comp_false
    adj_precision = round(adj_usable_pos / adj_binary_denom, 6) if adj_binary_denom > 0 else None
    adj_yield = round(adj_usable_pos / budget_per_arm, 6) if adjudicated > 0 else None

    local_binary_denom = local_usable_pos + local_comp_false
    local_precision = (
        round(local_usable_pos / local_binary_denom, 6) if local_binary_denom > 0 else None
    )
    local_yield = round(local_usable_pos / budget_per_arm, 6) if local_reviewed > 0 else None

    eff_yield = round(usable_pos / budget_per_arm, 6) if reviewed > 0 else None
    total_dur = sum(durations_all) if durations_all else None
    median_dur = round(float(statistics.median(durations_all)), 2) if durations_all else None
    mean_dur = round(float(statistics.fmean(durations_all)), 2) if durations_all else None

    metrics = ArmStudyMetrics(
        arm=arm,
        budget_per_arm=budget_per_arm,
        assigned_components_count=assigned_components_count,
        represented_components_count=len(comp_stats),
        assigned_pairs_count=len(mappings),
        reviewed_pairs_count=reviewed,
        independent_adjudicated_pairs_count=adjudicated,
        local_operator_only_pairs_count=local_only,
        usable_positive_pairs=usable_pos,
        comparable_false_pairs=comp_false,
        confirmed_successor_pairs=confirmed_succ,
        adjudicated_usable_positive_pairs=adj_usable_pos,
        adjudicated_comparable_false_pairs=adj_comp_false,
        adjudicated_confirmed_successor_pairs=adj_confirmed_succ,
        local_operator_usable_positive_pairs=local_usable_pos,
        local_operator_comparable_false_pairs=local_comp_false,
        unknown_pairs=unknown,
        skip_pairs=skip,
        disagreement_pairs=disagreement,
        unreviewed_pairs=unreviewed,
        usable_comparable_yield=eff_yield,
        adjudicated_usable_comparable_yield=adj_yield,
        local_operator_usable_comparable_yield=local_yield,
        adjudicated_precision_among_reviewed=adj_precision,
        local_operator_precision_among_reviewed=local_precision,
        unresolved_or_skip_rate=round(
            (unknown + skip + disagreement + unreviewed) / budget_per_arm, 6
        ),
        timed_pairs_count=len(durations_all),
        timed_coverage_rate=round(len(durations_all) / budget_per_arm, 6),
        total_active_duration_ms=total_dur,
        median_active_duration_ms=median_dur,
        mean_active_duration_ms=mean_dur,
    )
    return metrics, comp_stats


def _compute_group_metrics(
    comps: Sequence[_ComponentStats],
) -> tuple[float, float | None, float | None]:
    sel = sum(c.selected_n for c in comps)
    pos = sum(c.usable_pos_n for c in comps)
    neg = sum(c.comp_false_n for c in comps)
    durs = [d for c in comps for d in c.durations_ms]
    yield_val = pos / sel if sel > 0 else 0.0
    prec_val = pos / (pos + neg) if (pos + neg) > 0 else None
    med_val = float(statistics.median(durs)) if durs else None
    return yield_val, prec_val, med_val


def _extract_randomization_blocks(
    comps_a: Sequence[_ComponentStats],
    comps_b: Sequence[_ComponentStats],
) -> tuple[
    list[tuple[_ComponentStats, _ComponentStats]],
    list[_ComponentStats],
    bool,
]:
    """Reconstruct matched pair blocks and odd-component status from realized assignments."""
    by_block: dict[str, dict[str, _ComponentStats]] = defaultdict(dict)
    odd_components: list[_ComponentStats] = []

    for comp in comps_a:
        if comp.randomization_role == "odd_unpaired":
            odd_components.append(comp)
        elif comp.randomization_block_id is not None:
            by_block[comp.randomization_block_id]["arm_a"] = comp
        else:
            return [], [], False

    for comp in comps_b:
        if comp.randomization_role == "odd_unpaired":
            odd_components.append(comp)
        elif comp.randomization_block_id is not None:
            by_block[comp.randomization_block_id]["arm_b"] = comp
        else:
            return [], [], False

    paired_blocks: list[tuple[_ComponentStats, _ComponentStats]] = []
    for block_id in sorted(by_block):
        pair = by_block[block_id]
        if set(pair) != {"arm_a", "arm_b"}:
            return [], [], False
        paired_blocks.append((pair["arm_a"], pair["arm_b"]))

    if len(odd_components) > 1 or not paired_blocks:
        return [], [], False
    return paired_blocks, odd_components, True


def _non_degenerate_ci(
    values: Sequence[float],
    *,
    decimals: int,
) -> tuple[float, float] | None:
    if len(values) < 20:
        return None
    lo = round(_quantile(list(values), 0.025), decimals)
    hi = round(_quantile(list(values), 0.975), decimals)
    if abs(hi - lo) <= 1e-12:
        return None
    return (lo, hi)


def _compute_contrast(
    *,
    pack: BlindReviewPack,
    arm_a: ArmStudyMetrics,
    arm_b: ArmStudyMetrics,
    comps_a: Sequence[_ComponentStats],
    comps_b: Sequence[_ComponentStats],
    can_support_inference: bool,
    n_permutations: int,
    n_bootstrap: int,
) -> ArmContrastMetrics:
    delta_yield = (
        round(arm_b.usable_comparable_yield - arm_a.usable_comparable_yield, 6)
        if arm_a.usable_comparable_yield is not None
        and arm_b.usable_comparable_yield is not None
        else None
    )
    delta_adj_yield = (
        round(
            arm_b.adjudicated_usable_comparable_yield
            - arm_a.adjudicated_usable_comparable_yield,
            6,
        )
        if arm_a.adjudicated_usable_comparable_yield is not None
        and arm_b.adjudicated_usable_comparable_yield is not None
        else None
    )
    delta_local_yield = (
        round(
            arm_b.local_operator_usable_comparable_yield
            - arm_a.local_operator_usable_comparable_yield,
            6,
        )
        if arm_a.local_operator_usable_comparable_yield is not None
        and arm_b.local_operator_usable_comparable_yield is not None
        else None
    )
    delta_prec = (
        round(
            arm_b.adjudicated_precision_among_reviewed
            - arm_a.adjudicated_precision_among_reviewed,
            6,
        )
        if arm_a.adjudicated_precision_among_reviewed is not None
        and arm_b.adjudicated_precision_among_reviewed is not None
        else None
    )
    delta_dur = (
        round(arm_b.median_active_duration_ms - arm_a.median_active_duration_ms, 2)
        if arm_a.median_active_duration_ms is not None
        and arm_b.median_active_duration_ms is not None
        else None
    )

    if not can_support_inference or delta_adj_yield is None:
        return ArmContrastMetrics(
            delta_usable_comparable_yield=delta_yield,
            delta_adjudicated_usable_comparable_yield=delta_adj_yield,
            delta_local_operator_yield=delta_local_yield,
            delta_precision=delta_prec,
            delta_median_active_duration_ms=delta_dur,
            yield_ci_95=None,
            precision_ci_95=None,
            median_active_duration_ci_95=None,
            yield_p_value=None,
            precision_p_value=None,
            median_active_duration_p_value=None,
            permutation_method="unavailable",
            permutation_count=0,
            bootstrap_resamples=0,
        )

    blocks, odd_components, blocks_valid = _extract_randomization_blocks(comps_a, comps_b)
    if not blocks_valid:
        return ArmContrastMetrics(
            delta_usable_comparable_yield=delta_yield,
            delta_adjudicated_usable_comparable_yield=delta_adj_yield,
            delta_local_operator_yield=delta_local_yield,
            delta_precision=delta_prec,
            delta_median_active_duration_ms=delta_dur,
            yield_ci_95=None,
            precision_ci_95=None,
            median_active_duration_ci_95=None,
            yield_p_value=None,
            precision_p_value=None,
            median_active_duration_p_value=None,
            permutation_method="unavailable",
            permutation_count=0,
            bootstrap_resamples=0,
        )

    timed_comps_a = sum(1 for c in comps_a if c.durations_ms)
    timed_comps_b = sum(1 for c in comps_b if c.durations_ms)
    can_infer_duration = delta_dur is not None and timed_comps_a >= 3 and timed_comps_b >= 3

    yield_extremes = 0
    yield_valid = 0
    prec_extremes = 0
    prec_valid = 0
    dur_extremes = 0
    dur_valid = 0

    def _eval_partition(
        part_a: Sequence[_ComponentStats], part_b: Sequence[_ComponentStats]
    ) -> None:
        nonlocal yield_extremes, yield_valid, prec_extremes, prec_valid, dur_extremes, dur_valid
        ya, pa, da = _compute_group_metrics(part_a)
        yb, pb, db = _compute_group_metrics(part_b)
        y_diff = yb - ya
        yield_valid += 1
        if abs(y_diff) >= abs(delta_adj_yield) - 1e-12:
            yield_extremes += 1

        if delta_prec is not None and pa is not None and pb is not None:
            p_diff = pb - pa
            prec_valid += 1
            if abs(p_diff) >= abs(delta_prec) - 1e-12:
                prec_extremes += 1

        if can_infer_duration and delta_dur is not None and da is not None and db is not None:
            d_diff = db - da
            dur_valid += 1
            if abs(d_diff) >= abs(delta_dur) - 1e-12:
                dur_extremes += 1

    def _eval_block_assignment(
        flips: Sequence[int],
        *,
        odd_rng: random.Random | None,
        enumerate_odd_tie: bool,
    ) -> None:
        part_a: list[_ComponentStats] = []
        part_b: list[_ComponentStats] = []
        for (c0, c1), flip in zip(blocks, flips, strict=True):
            if flip == 0:
                part_a.append(c0)
                part_b.append(c1)
            else:
                part_a.append(c1)
                part_b.append(c0)

        if not odd_components:
            _eval_partition(part_a, part_b)
            return

        rem = odd_components[0]
        pairs_a = sum(c.selected_n for c in part_a)
        pairs_b = sum(c.selected_n for c in part_b)
        if pairs_a < pairs_b:
            _eval_partition([*part_a, rem], part_b)
        elif pairs_b < pairs_a:
            _eval_partition(part_a, [*part_b, rem])
        elif enumerate_odd_tie:
            _eval_partition([*part_a, rem], part_b)
            _eval_partition(part_a, [*part_b, rem])
        else:
            assert odd_rng is not None
            if odd_rng.randrange(2) == 0:
                _eval_partition([*part_a, rem], part_b)
            else:
                _eval_partition(part_a, [*part_b, rem])

    n_blocks = len(blocks)
    max_feasible = (2 ** n_blocks) * (2 if odd_components else 1)
    use_exact = n_blocks <= _MAX_EXACT_BLOCKS and max_feasible <= _MAX_EXACT_COMBINATIONS

    if use_exact:
        perm_method: Literal["exact", "monte_carlo"] = "exact"
        for bits in itertools.product((0, 1), repeat=n_blocks):
            _eval_block_assignment(bits, odd_rng=None, enumerate_odd_tie=True)
        perm_count = yield_valid
        yield_p = round(yield_extremes / yield_valid, 6) if yield_valid > 0 else None
        prec_p = round(prec_extremes / prec_valid, 6) if prec_valid > 0 else None
        dur_p = round(dur_extremes / dur_valid, 6) if dur_valid > 0 else None
    else:
        perm_method = "monte_carlo"
        perm_count = n_permutations
        perm_seed_bytes = (
            f"{pack.study_id}:{pack.pack_content_sha256}:{pack.evaluator_manifest_sha256}:perm"
        ).encode()
        perm_rng = random.Random(int.from_bytes(hashlib.sha256(perm_seed_bytes).digest(), "big"))
        for _ in range(n_permutations):
            bits = tuple(perm_rng.randrange(2) for _ in range(n_blocks))
            _eval_block_assignment(bits, odd_rng=perm_rng, enumerate_odd_tie=False)
        yield_p = round((1 + yield_extremes) / (1 + yield_valid), 6) if yield_valid > 0 else None
        prec_p = round((1 + prec_extremes) / (1 + prec_valid), 6) if prec_valid > 0 else None
        dur_p = round((1 + dur_extremes) / (1 + dur_valid), 6) if dur_valid > 0 else None

    boot_seed_bytes = (
        f"{pack.study_id}:{pack.pack_content_sha256}:{pack.evaluator_manifest_sha256}:boot"
    ).encode()
    boot_rng = random.Random(int.from_bytes(hashlib.sha256(boot_seed_bytes).digest(), "big"))
    boot_yields: list[float] = []
    boot_precs: list[float] = []
    boot_durs: list[float] = []

    for _ in range(n_bootstrap):
        drawn_blocks = [blocks[boot_rng.randrange(n_blocks)] for _ in range(n_blocks)]
        sample_a = [b[0] for b in drawn_blocks]
        sample_b = [b[1] for b in drawn_blocks]
        ya, pa, da = _compute_group_metrics(sample_a)
        yb, pb, db = _compute_group_metrics(sample_b)
        boot_yields.append(yb - ya)
        if delta_prec is not None and pa is not None and pb is not None:
            boot_precs.append(pb - pa)
        if can_infer_duration and da is not None and db is not None:
            boot_durs.append(db - da)

    boot_yields.sort()
    boot_precs.sort()
    boot_durs.sort()

    yield_ci = _non_degenerate_ci(boot_yields, decimals=6)
    prec_ci = _non_degenerate_ci(boot_precs, decimals=6) if delta_prec is not None else None
    dur_ci = _non_degenerate_ci(boot_durs, decimals=2) if can_infer_duration else None

    return ArmContrastMetrics(
        delta_usable_comparable_yield=delta_yield,
        delta_adjudicated_usable_comparable_yield=delta_adj_yield,
        delta_local_operator_yield=delta_local_yield,
        delta_precision=delta_prec,
        delta_median_active_duration_ms=delta_dur,
        yield_ci_95=yield_ci,
        precision_ci_95=prec_ci,
        median_active_duration_ci_95=dur_ci,
        yield_p_value=yield_p,
        precision_p_value=prec_p,
        median_active_duration_p_value=dur_p,
        permutation_method=perm_method,
        permutation_count=perm_count,
        bootstrap_resamples=n_bootstrap,
    )


def analyze_blind_review_study(
    *,
    pack: BlindReviewPack | None = None,
    pack_path: Path | None = None,
    manifest: EvaluatorAssignmentManifest | None = None,
    manifest_path: Path | None = None,
    session_paths: Sequence[Path] = (),
    sessions: Sequence[BlindReviewSessionExport | ReviewEventBundle] = (),
    adjudication_paths: Sequence[Path] = (),
    adjudication_events: Sequence[ReviewEvent] = (),
    evidence_registry: dict[str, Any] | None = None,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    min_components_per_arm: int = 3,
    n_permutations: int = 2000,
    n_bootstrap: int = 2000,
    as_of: datetime | None = None,
    out_path: Path | None = None,
) -> BlindReviewStudyAnalysis:
    """Analyze completed or partial blind study sessions with strict hash and gate checks."""
    if min_components_per_arm < 1:
        raise ReviewStudyAnalysisError("invalid_min_components", "min_components_per_arm must >= 1")
    if n_permutations < 1 or n_bootstrap < 20:
        raise ReviewStudyAnalysisError(
            "invalid_resampling_config", "n_permutations >= 1 and n_bootstrap >= 20 required"
        )

    if pack is None:
        if pack_path is None:
            raise ReviewStudyAnalysisError("missing_pack", "Provide pack or pack_path")
        resolved_pack = load_blind_review_pack(pack_path)
    else:
        resolved_pack = pack

    if manifest is None:
        if manifest_path is None:
            raise ReviewStudyAnalysisError("missing_manifest", "Provide manifest or manifest_path")
        resolved_manifest = load_evaluator_manifest(manifest_path)
    else:
        resolved_manifest = manifest

    now_utc = ensure_utc(as_of) if as_of is not None else datetime.now(UTC)
    map_by_pair, pack_by_pair = _validate_pack_and_manifest_binding(
        resolved_pack, resolved_manifest, now_utc=now_utc
    )

    loaded_sessions: list[BlindReviewSessionExport | ReviewEventBundle] = list(sessions)
    for spath in session_paths:
        loaded_sessions.append(load_blind_review_session(spath))

    session_statuses: list[str] = []
    session_events: list[ReviewEvent] = []
    for sess in loaded_sessions:
        if isinstance(sess, BlindReviewSessionExport):
            if (
                sess.study_id != resolved_pack.study_id
                or sess.study_mode != resolved_pack.study_mode
                or sess.cohort != resolved_pack.cohort
                or sess.pack_content_sha256 != resolved_pack.pack_content_sha256
                or sess.evaluator_manifest_sha256 != resolved_pack.evaluator_manifest_sha256
                or sess.source_state_sha256 != resolved_pack.source_state_sha256
                or sess.assigned_total != resolved_pack.total_assigned_items
            ):
                raise ReviewStudyAnalysisError(
                    "session_binding_mismatch",
                    f"Session for study {sess.study_id!r} does not match pack hashes or metadata",
                )
            if sess.started_at < resolved_pack.created_at:
                raise ReviewStudyAnalysisError(
                    "session_before_pack_creation",
                    "Session started_at precedes pack created_at",
                )
            if sess.exported_at > now_utc:
                raise ReviewStudyAnalysisError(
                    "future_session_export",
                    "Session exported_at lies in the future relative to analysis time",
                )
            if (
                sess.session_status == "completed"
                and sess.completed_unique_pairs < sess.assigned_total
            ):
                raise ReviewStudyAnalysisError(
                    "incomplete_session_marked_completed",
                    "Session marked completed before all assigned pairs had active reviews",
                )

            seen_sess_event_ids: set[str] = set()
            sess_active_ms = 0
            for ev in sess.events:
                if ev.reviewer_role != "operator" or ev.provenance != "local_operator_review":
                    raise ReviewStudyAnalysisError(
                        "invalid_session_authority",
                        f"Session event {ev.event_id!r} must record local_operator_review only",
                    )
                if ev.recorded_at < resolved_pack.created_at:
                    raise ReviewStudyAnalysisError(
                        "event_before_pack_creation",
                        f"Session event {ev.event_id!r} precedes pack created_at",
                    )
                if ev.recorded_at < sess.started_at:
                    raise ReviewStudyAnalysisError(
                        "event_before_session_start",
                        f"Session event {ev.event_id!r} precedes session started_at",
                    )
                if ev.recorded_at > sess.exported_at:
                    raise ReviewStudyAnalysisError(
                        "event_after_session_export",
                        f"Session event {ev.event_id!r} occurs after session exported_at",
                    )
                if ev.recorded_at > now_utc:
                    raise ReviewStudyAnalysisError(
                        "future_review_event",
                        f"Session event {ev.event_id!r} lies in the future relative to as_of",
                    )
                if ev.active_duration_ms is not None:
                    if ev.active_duration_ms > _MAX_EVENT_ACTIVE_MS:
                        raise ReviewStudyAnalysisError(
                            "implausible_active_duration",
                            f"Event {ev.event_id!r} active_duration_ms exceeds maximum bound",
                        )
                    if ev.event_id not in seen_sess_event_ids:
                        seen_sess_event_ids.add(ev.event_id)
                        sess_active_ms += ev.active_duration_ms

            wall_ms = int((sess.exported_at - sess.started_at).total_seconds() * 1000)
            if sess_active_ms > wall_ms + 5_000:
                raise ReviewStudyAnalysisError(
                    "implausible_active_duration",
                    "Summed session active duration exceeds session elapsed wall clock window",
                )
            session_statuses.append(sess.session_status)
            session_events.extend(sess.events)
        else:
            if sess.exported_at < resolved_pack.created_at:
                raise ReviewStudyAnalysisError(
                    "bundle_before_pack_creation",
                    "ReviewEventBundle exported_at precedes pack created_at",
                )
            if sess.exported_at > now_utc:
                raise ReviewStudyAnalysisError(
                    "future_session_export",
                    "ReviewEventBundle exported_at lies in the future relative to analysis time",
                )
            if not sess.events:
                raise ReviewStudyAnalysisError(
                    "empty_review_bundle",
                    "ReviewEventBundle session input contains no events",
                )
            for ev in sess.events:
                if ev.reviewer_role != "operator" or ev.provenance != "local_operator_review":
                    raise ReviewStudyAnalysisError(
                        "invalid_session_authority",
                        f"Bundle event {ev.event_id!r} must record local_operator_review only",
                    )
                if (
                    ev.source_artifact_sha256 != resolved_pack.pack_content_sha256
                    or ev.source_state_sha256 != resolved_pack.source_state_sha256
                ):
                    raise ReviewStudyAnalysisError(
                        "session_binding_mismatch",
                        f"Bundle event {ev.event_id!r} does not match pack hashes",
                    )
                if ev.recorded_at < resolved_pack.created_at:
                    raise ReviewStudyAnalysisError(
                        "event_before_pack_creation",
                        f"Bundle event {ev.event_id!r} precedes pack created_at",
                    )
                if ev.recorded_at > sess.exported_at:
                    raise ReviewStudyAnalysisError(
                        "event_after_session_export",
                        f"Bundle event {ev.event_id!r} occurs after bundle exported_at",
                    )
                if ev.recorded_at > now_utc:
                    raise ReviewStudyAnalysisError(
                        "future_review_event",
                        f"Bundle event {ev.event_id!r} lies in the future relative to as_of",
                    )
                if (
                    ev.active_duration_ms is not None
                    and ev.active_duration_ms > _MAX_EVENT_ACTIVE_MS
                ):
                    raise ReviewStudyAnalysisError(
                        "implausible_active_duration",
                        f"Bundle event {ev.event_id!r} active_duration_ms exceeds maximum bound",
                    )
            session_statuses.append("review_bundle")
            session_events.extend(sess.events)

    adj_events: list[ReviewEvent] = list(adjudication_events)
    for apath in adjudication_paths:
        if apath.suffix.lower() == ".jsonl":
            try:
                adj_log = load_review_log_jsonl(
                    apath,
                    expected_artifact_sha256=resolved_pack.pack_content_sha256,
                    expected_state_sha256=resolved_pack.source_state_sha256,
                    validate_evidence=True,
                    evidence_registry=evidence_registry,
                    registry_path=registry_path,
                )
            except ReviewEventError as exc:
                raise ReviewStudyAnalysisError(exc.code, str(exc)) from exc
            adj_events.extend(adj_log.events)
        else:
            loaded_bundle = load_blind_review_session(apath)
            if isinstance(loaded_bundle, BlindReviewSessionExport):
                raise ReviewStudyAnalysisError(
                    "invalid_adjudication_input",
                    "Operator BlindReviewSessionExport cannot supply adjudication events",
                )
            if loaded_bundle.exported_at < resolved_pack.created_at:
                raise ReviewStudyAnalysisError(
                    "bundle_before_pack_creation",
                    "Adjudication bundle exported_at precedes pack created_at",
                )
            if loaded_bundle.exported_at > now_utc:
                raise ReviewStudyAnalysisError(
                    "future_session_export",
                    "Adjudication bundle exported_at lies in the future relative to as_of",
                )
            for ev in loaded_bundle.events:
                if ev.recorded_at > loaded_bundle.exported_at:
                    raise ReviewStudyAnalysisError(
                        "event_after_session_export",
                        f"Adjudication event {ev.event_id!r} occurs after bundle exported_at",
                    )
            adj_events.extend(loaded_bundle.events)

    for ev in adj_events:
        if ev.reviewer_role != "adjudicator" or ev.provenance != "independent_adjudication":
            raise ReviewStudyAnalysisError(
                "invalid_adjudication_authority",
                f"Adjudication event {ev.event_id!r} must have adjudicator role and provenance",
            )
        if ev.recorded_at < resolved_pack.created_at:
            raise ReviewStudyAnalysisError(
                "event_before_pack_creation",
                f"Adjudication event {ev.event_id!r} precedes pack created_at",
            )
        if ev.recorded_at > now_utc:
            raise ReviewStudyAnalysisError(
                "future_review_event",
                f"Adjudication event {ev.event_id!r} lies in the future relative to as_of",
            )
        if ev.active_duration_ms is not None and ev.active_duration_ms > _MAX_EVENT_ACTIVE_MS:
            raise ReviewStudyAnalysisError(
                "implausible_active_duration",
                f"Adjudication event {ev.event_id!r} active_duration_ms exceeds maximum bound",
            )

    all_events = [*session_events, *adj_events]
    for ev in all_events:
        item = pack_by_pair.get(ev.pair_id)
        if item is None:
            raise ReviewStudyAnalysisError(
                "unassigned_pair_event",
                f"Event {ev.event_id!r} references unassigned pair_id {ev.pair_id!r}",
            )
        if (
            ev.left_product_id != item.left.product_id
            or ev.right_product_id != item.right.product_id
        ):
            raise ReviewStudyAnalysisError(
                "pair_product_mismatch",
                f"Event {ev.event_id!r} product IDs disagree with assigned item {item.pair_id}",
            )
        try:
            validate_event_source_codes(ev, item.left.code, item.right.code)
        except ReviewEventError as exc:
            raise ReviewStudyAnalysisError(exc.code, str(exc)) from exc

    operator_events = [ev for ev in session_events if ev.reviewer_role == "operator"]
    adjudicator_events_all = list(adj_events)
    op_event_ids = {ev.event_id for ev in operator_events}
    if any(ev.supersedes_event_id in op_event_ids for ev in adjudicator_events_all):
        raise ReviewStudyAnalysisError(
            "cross_authority_supersede",
            "Adjudicator events cannot supersede local operator events",
        )

    op_log = ReviewLog()
    adj_log = ReviewLog()
    try:
        op_log.import_events(
            operator_events,
            expected_artifact_sha256=resolved_pack.pack_content_sha256,
            expected_state_sha256=resolved_pack.source_state_sha256,
            validate_evidence=True,
            evidence_registry=evidence_registry,
            registry_path=registry_path,
        )
        adj_log.import_events(
            adjudicator_events_all,
            expected_artifact_sha256=resolved_pack.pack_content_sha256,
            expected_state_sha256=resolved_pack.source_state_sha256,
            validate_evidence=True,
            evidence_registry=evidence_registry,
            registry_path=registry_path,
        )
    except ReviewEventError as exc:
        raise ReviewStudyAnalysisError(exc.code, str(exc)) from exc

    # Verify non-decreasing chronology on every correction chain in each authority log.
    for stream_events in (op_log.events, adj_log.events):
        by_id = {ev.event_id: ev for ev in stream_events}
        for ev in stream_events:
            if ev.supersedes_event_id is not None:
                parent = by_id.get(ev.supersedes_event_id)
                if parent is None:
                    raise ReviewStudyAnalysisError(
                        "invalid_correction_chain",
                        f"Event {ev.event_id!r} supersedes unknown parent "
                        f"{ev.supersedes_event_id!r}",
                    )
                if parent.recorded_at > ev.recorded_at:
                    raise ReviewStudyAnalysisError(
                        "invalid_correction_chain",
                        f"Revision {ev.event_id!r} precedes superseded parent {parent.event_id!r}",
                    )

    op_resolved = op_log.resolve_all(
        current_artifact_sha256=resolved_pack.pack_content_sha256,
        current_state_sha256=resolved_pack.source_state_sha256,
    )
    adj_resolved = adj_log.resolve_all(
        current_artifact_sha256=resolved_pack.pack_content_sha256,
        current_state_sha256=resolved_pack.source_state_sha256,
    )

    resolved_by_pair: dict[str, Any] = {}
    pair_durations_ms: dict[str, int | None] = {}
    op_events_by_pair: dict[str, list[ReviewEvent]] = defaultdict(list)
    for ev in op_log.events:
        if ev.review_authority == "local_operator":
            op_events_by_pair[ev.pair_id].append(ev)

    for pair_id in pack_by_pair:
        adj_res = adj_resolved.get(pair_id)
        op_res = op_resolved.get(pair_id)
        if adj_res is not None and adj_res.active_event is not None:
            resolved_by_pair[pair_id] = adj_res
        elif op_res is not None:
            resolved_by_pair[pair_id] = op_res

        op_durs = [
            ev.active_duration_ms
            for ev in op_events_by_pair.get(pair_id, ())
            if ev.active_duration_ms is not None
        ]
        # Sum deduplicated incremental operator work; never substitute adjudicator time.
        pair_durations_ms[pair_id] = sum(op_durs) if op_durs else None

    # Validate fixed-presentation-order rule on initial local operator decisions.
    initial_op_by_pair: dict[str, ReviewEvent] = {}
    for ev in op_log.events:
        if ev.supersedes_event_id is None:
            prior = initial_op_by_pair.get(ev.pair_id)
            if prior is None or ev.recorded_at < prior.recorded_at:
                initial_op_by_pair[ev.pair_id] = ev

    chronological_initial_orders = [
        pack_by_pair[ev.pair_id].presentation_order
        for ev in sorted(
            initial_op_by_pair.values(),
            key=lambda e: (e.recorded_at, pack_by_pair[e.pair_id].presentation_order),
        )
    ]
    expected_prefix = list(range(1, len(chronological_initial_orders) + 1))
    order_deviation_count = sum(
        1
        for observed, expected in zip(
            chronological_initial_orders, expected_prefix, strict=True
        )
        if observed != expected
    )
    first_review_order_follows_protocol = order_deviation_count == 0

    total_events_ingested = len(op_log.events) + len(adj_log.events)
    correction_events = sum(
        1 for ev in op_log.events if ev.supersedes_event_id is not None
    ) + sum(1 for ev in adj_log.events if ev.supersedes_event_id is not None)
    adjudication_events_ingested = sum(
        1 for ev in adj_log.events if ev.review_authority == "independent_adjudication"
    )

    arm_a_mappings = [m for m in map_by_pair.values() if m.arm == "arm_a_rules"]
    arm_b_mappings = [m for m in map_by_pair.values() if m.arm == "arm_b_frozen_model"]
    comp_assignments = {c.component_id: c for c in resolved_manifest.component_assignments}
    assigned_a_comps = sum(
        1 for c in resolved_manifest.component_assignments if c.arm == "arm_a_rules"
    )
    assigned_b_comps = sum(
        1 for c in resolved_manifest.component_assignments if c.arm == "arm_b_frozen_model"
    )

    arm_a_metrics, comps_a = _compute_arm_metrics(
        arm="arm_a_rules",
        budget_per_arm=resolved_pack.budget_per_arm,
        assigned_components_count=assigned_a_comps,
        mappings=arm_a_mappings,
        comp_assignments=comp_assignments,
        op_resolved_by_pair=op_resolved,
        adj_resolved_by_pair=adj_resolved,
        pair_durations_ms=pair_durations_ms,
    )
    arm_b_metrics, comps_b = _compute_arm_metrics(
        arm="arm_b_frozen_model",
        budget_per_arm=resolved_pack.budget_per_arm,
        assigned_components_count=assigned_b_comps,
        mappings=arm_b_mappings,
        comp_assignments=comp_assignments,
        op_resolved_by_pair=op_resolved,
        adj_resolved_by_pair=adj_resolved,
        pair_durations_ms=pair_durations_ms,
    )

    budget = resolved_pack.budget_per_arm
    independent_adjudication_complete = (
        arm_a_metrics.independent_adjudicated_pairs_count == budget
        and arm_b_metrics.independent_adjudicated_pairs_count == budget
    )
    _, _, blocks_valid = _extract_randomization_blocks(comps_a, comps_b)
    truncation_active = resolved_manifest.selection_truncation_active or (
        resolved_manifest.arm_a_eligible_pairs > budget
        or resolved_manifest.arm_b_eligible_pairs > budget
    )

    now_utc = ensure_utc(as_of) if as_of is not None else datetime.now(UTC)
    reasons: list[str] = []
    if resolved_pack.study_mode != "prospective":
        reasons.append("practice_mode_non_inferential")
    elif (
        resolved_pack.cutoff_at is not None
        and resolved_pack.cutoff_at > resolved_pack.created_at
    ):
        reasons.append("cutoff_after_pack_creation")
    if truncation_active:
        reasons.append("ranking_dependent_global_truncation_unidentifiable")
    if not blocks_valid:
        reasons.append("invalid_randomization_block_bindings")
    if not loaded_sessions and not adj_events:
        reasons.append("missing_review_events")
    if any(status != "completed" for status in session_statuses if status != "review_bundle"):
        reasons.append("incomplete_study_session")
    if not first_review_order_follows_protocol:
        reasons.append("protocol_order_deviation")
    if not independent_adjudication_complete:
        reasons.append("incomplete_independent_adjudication")
    if (
        arm_a_metrics.reviewed_pairs_count < budget
        or arm_b_metrics.reviewed_pairs_count < budget
    ):
        reasons.append("incomplete_arm_coverage")
    if arm_a_metrics.reviewed_pairs_count == 0 or arm_b_metrics.reviewed_pairs_count == 0:
        reasons.append("zero_reviewed_pairs")
    if (
        arm_a_metrics.represented_components_count < min_components_per_arm
        or arm_b_metrics.represented_components_count < min_components_per_arm
    ):
        reasons.append("insufficient_components_per_arm")
    if any(res.is_stale for res in resolved_by_pair.values()):
        reasons.append("stale_review_events")

    dedup_reasons = tuple(dict.fromkeys(reasons))
    can_support_inference = len(dedup_reasons) == 0
    estimand_desc = (
        "Complete untruncated component-census equal-budget policy contrast "
        "over pre-registered randomization blocks."
        if not truncation_active
        else "Descriptive selected-pair comparison under global top-K truncation "
        "(counterfactual selection across arms is unobserved; "
        "statistical inference blocked)."
    )

    contrast = _compute_contrast(
        pack=resolved_pack,
        arm_a=arm_a_metrics,
        arm_b=arm_b_metrics,
        comps_a=comps_a,
        comps_b=comps_b,
        can_support_inference=can_support_inference,
        n_permutations=n_permutations,
        n_bootstrap=n_bootstrap,
    )

    analysis = BlindReviewStudyAnalysis(
        study_id=resolved_pack.study_id,
        study_mode=resolved_pack.study_mode,
        analyzed_at=now_utc,
        cohort=resolved_pack.cohort,
        capture_id=resolved_pack.capture_id,
        capture_sha256=resolved_pack.capture_sha256,
        source_state_sha256=resolved_pack.source_state_sha256,
        pack_content_sha256=resolved_pack.pack_content_sha256,
        evaluator_manifest_sha256=resolved_pack.evaluator_manifest_sha256,
        budget_per_arm=budget,
        total_assigned_items=resolved_pack.total_assigned_items,
        session_count=len(loaded_sessions),
        session_statuses=tuple(session_statuses),
        total_events_ingested=total_events_ingested,
        correction_events=correction_events,
        adjudication_events_ingested=adjudication_events_ingested,
        first_review_order_follows_protocol=first_review_order_follows_protocol,
        order_deviation_count=order_deviation_count,
        selection_truncation_active=truncation_active,
        estimand_description=estimand_desc,
        promotion_gate_status="shadow_only",
        independent_adjudication_complete=independent_adjudication_complete,
        can_support_inference=can_support_inference,
        insufficiency_reasons=dedup_reasons,
        arm_a_rules=arm_a_metrics,
        arm_b_frozen_model=arm_b_metrics,
        contrast=contrast,
    )

    if out_path is not None:
        _write_text_atomic(out_path, analysis.model_dump_json(indent=2) + "\n")

    return analysis


__all__ = [
    "ArmContrastMetrics",
    "ArmStudyMetrics",
    "BlindReviewSessionExport",
    "BlindReviewStudyAnalysis",
    "ReviewStudyAnalysisError",
    "analyze_blind_review_study",
    "load_blind_review_session",
]
