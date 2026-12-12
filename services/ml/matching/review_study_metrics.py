"""Blinded two-arm matching study session validation, estimands, and cluster inference."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
import statistics
from collections import defaultdict
from collections.abc import Sequence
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
_MAX_EXACT_COMPONENTS = 16
_MAX_EXACT_COMBINATIONS = 12870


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
    unknown_pairs: int = Field(ge=0)
    skip_pairs: int = Field(ge=0)
    disagreement_pairs: int = Field(ge=0)
    unreviewed_pairs: int = Field(ge=0)
    usable_comparable_yield: float = Field(ge=0.0, le=1.0)
    adjudicated_precision_among_reviewed: float | None = Field(default=None, ge=0.0, le=1.0)
    unresolved_or_skip_rate: float = Field(ge=0.0, le=1.0)
    timed_pairs_count: int = Field(ge=0)
    timed_coverage_rate: float = Field(ge=0.0, le=1.0)
    median_active_duration_ms: float | None = Field(default=None, ge=0.0)
    mean_active_duration_ms: float | None = Field(default=None, ge=0.0)


class ArmContrastMetrics(BaseModel):
    """Arm B minus Arm A differences with connected-component permutation and bootstrap CIs."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    delta_usable_comparable_yield: float | None = None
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
    """Honest two-arm study report enforcing mode, adjudication, and cluster-support gates."""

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
) -> tuple[dict[str, ItemAssignmentMapping], dict[str, Any]]:
    assert_pack_is_blinded(pack.model_dump(mode="json"))
    if pack.compute_content_sha256() != pack.pack_content_sha256:
        raise ReviewStudyAnalysisError(
            "pack_hash_mismatch", "BlindReviewPack pack_content_sha256 failed verification"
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
    resolved_by_pair: dict[str, Any],
    pair_durations_ms: dict[str, int | None],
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
            res = resolved_by_pair.get(mapping.pair_id)
            if res is None or res.active_event is None or res.is_stale:
                unreviewed += 1
            else:
                reviewed += 1
                if res.has_independent_adjudication:
                    adjudicated += 1
                elif res.review_authority == "local_operator":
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

        comp_stats.append(
            _ComponentStats(
                component_id=comp_id,
                selected_n=len(comp_items),
                usable_pos_n=c_pos,
                comp_false_n=c_false,
                durations_ms=tuple(c_durs),
            )
        )

    binary_denom = usable_pos + comp_false
    precision = round(usable_pos / binary_denom, 6) if binary_denom > 0 else None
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
        unknown_pairs=unknown,
        skip_pairs=skip,
        disagreement_pairs=disagreement,
        unreviewed_pairs=unreviewed,
        usable_comparable_yield=round(usable_pos / budget_per_arm, 6),
        adjudicated_precision_among_reviewed=precision,
        unresolved_or_skip_rate=round(
            (unknown + skip + disagreement + unreviewed) / budget_per_arm, 6
        ),
        timed_pairs_count=len(durations_all),
        timed_coverage_rate=round(len(durations_all) / budget_per_arm, 6),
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
    delta_yield = round(arm_b.usable_comparable_yield - arm_a.usable_comparable_yield, 6)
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

    if not can_support_inference:
        return ArmContrastMetrics(
            delta_usable_comparable_yield=delta_yield,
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

    all_comps = list(comps_a) + list(comps_b)
    n_a = len(comps_a)
    n_b = len(comps_b)
    n_total = len(all_comps)
    total_comb = math.comb(n_total, n_a)
    use_exact = n_total <= _MAX_EXACT_COMPONENTS and total_comb <= _MAX_EXACT_COMBINATIONS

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
        if abs(y_diff) >= abs(delta_yield) - 1e-12:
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

    if use_exact:
        perm_method: Literal["exact", "monte_carlo"] = "exact"
        perm_count = total_comb
        for a_indices in itertools.combinations(range(n_total), n_a):
            a_set = set(a_indices)
            part_a = [all_comps[i] for i in range(n_total) if i in a_set]
            part_b = [all_comps[i] for i in range(n_total) if i not in a_set]
            _eval_partition(part_a, part_b)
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
        indices = list(range(n_total))
        for _ in range(n_permutations):
            perm_rng.shuffle(indices)
            part_a = [all_comps[i] for i in indices[:n_a]]
            part_b = [all_comps[i] for i in indices[n_a:]]
            _eval_partition(part_a, part_b)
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
        sample_a = [comps_a[boot_rng.randrange(n_a)] for _ in range(n_a)]
        sample_b = [comps_b[boot_rng.randrange(n_b)] for _ in range(n_b)]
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

    yield_ci = (
        (round(_quantile(boot_yields, 0.025), 6), round(_quantile(boot_yields, 0.975), 6))
        if len(boot_yields) >= 20
        else None
    )
    prec_ci = (
        (round(_quantile(boot_precs, 0.025), 6), round(_quantile(boot_precs, 0.975), 6))
        if delta_prec is not None and len(boot_precs) >= 20
        else None
    )
    dur_ci = (
        (round(_quantile(boot_durs, 0.025), 2), round(_quantile(boot_durs, 0.975), 2))
        if can_infer_duration and len(boot_durs) >= 20
        else None
    )

    return ArmContrastMetrics(
        delta_usable_comparable_yield=delta_yield,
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

    map_by_pair, pack_by_pair = _validate_pack_and_manifest_binding(
        resolved_pack, resolved_manifest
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
            session_statuses.append(sess.session_status)
            session_events.extend(sess.events)
        else:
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
            adj_events.extend(loaded_bundle.events)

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

    operator_events = [ev for ev in all_events if ev.reviewer_role != "adjudicator"]
    adjudicator_events_all = [ev for ev in all_events if ev.reviewer_role == "adjudicator"]
    op_event_ids = {ev.event_id for ev in operator_events}
    cross_role_supersede = any(
        ev.supersedes_event_id in op_event_ids for ev in adjudicator_events_all
    )

    resolved_by_pair: dict[str, Any] = {}
    pair_durations_ms: dict[str, int | None] = {}
    total_events_ingested = 0
    correction_events = 0
    adjudication_events_ingested = 0

    if cross_role_supersede or not adjudicator_events_all:
        log = ReviewLog()
        try:
            log.import_events(
                all_events,
                expected_artifact_sha256=resolved_pack.pack_content_sha256,
                expected_state_sha256=resolved_pack.source_state_sha256,
                validate_evidence=True,
                evidence_registry=evidence_registry,
                registry_path=registry_path,
            )
        except ReviewEventError as exc:
            raise ReviewStudyAnalysisError(exc.code, str(exc)) from exc

        resolved_by_pair = log.resolve_all(
            current_artifact_sha256=resolved_pack.pack_content_sha256,
            current_state_sha256=resolved_pack.source_state_sha256,
        )
        superseded_ids = {
            ev.supersedes_event_id for ev in log.events if ev.supersedes_event_id is not None
        }
        for pair_id in pack_by_pair:
            op_heads = [
                ev
                for ev in log.events
                if ev.pair_id == pair_id
                and ev.review_authority == "local_operator"
                and ev.event_id not in superseded_ids
            ]
            if op_heads and op_heads[-1].active_duration_ms is not None:
                pair_durations_ms[pair_id] = op_heads[-1].active_duration_ms
            else:
                res = resolved_by_pair.get(pair_id)
                pair_durations_ms[pair_id] = (
                    res.active_event.active_duration_ms
                    if res is not None and res.active_event is not None
                    else None
                )
        total_events_ingested = len(log.events)
        correction_events = sum(1 for ev in log.events if ev.supersedes_event_id is not None)
        adjudication_events_ingested = sum(
            1 for ev in log.events if ev.review_authority == "independent_adjudication"
        )
    else:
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

        op_resolved = op_log.resolve_all(
            current_artifact_sha256=resolved_pack.pack_content_sha256,
            current_state_sha256=resolved_pack.source_state_sha256,
        )
        adj_resolved = adj_log.resolve_all(
            current_artifact_sha256=resolved_pack.pack_content_sha256,
            current_state_sha256=resolved_pack.source_state_sha256,
        )
        for pair_id in pack_by_pair:
            adj_res = adj_resolved.get(pair_id)
            op_res = op_resolved.get(pair_id)
            if adj_res is not None and adj_res.active_event is not None:
                resolved_by_pair[pair_id] = adj_res
            elif op_res is not None:
                resolved_by_pair[pair_id] = op_res

            op_dur = (
                op_res.active_event.active_duration_ms
                if op_res is not None
                and op_res.active_event is not None
                and op_res.active_event.active_duration_ms is not None
                else None
            )
            adj_dur = (
                adj_res.active_event.active_duration_ms
                if adj_res is not None
                and adj_res.active_event is not None
                and adj_res.active_event.active_duration_ms is not None
                else None
            )
            pair_durations_ms[pair_id] = op_dur if op_dur is not None else adj_dur

        total_events_ingested = len(op_log.events) + len(adj_log.events)
        correction_events = sum(
            1 for ev in op_log.events if ev.supersedes_event_id is not None
        ) + sum(1 for ev in adj_log.events if ev.supersedes_event_id is not None)
        adjudication_events_ingested = sum(
            1 for ev in adj_log.events if ev.review_authority == "independent_adjudication"
        )

    arm_a_mappings = [m for m in map_by_pair.values() if m.arm == "arm_a_rules"]
    arm_b_mappings = [m for m in map_by_pair.values() if m.arm == "arm_b_frozen_model"]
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
        resolved_by_pair=resolved_by_pair,
        pair_durations_ms=pair_durations_ms,
    )
    arm_b_metrics, comps_b = _compute_arm_metrics(
        arm="arm_b_frozen_model",
        budget_per_arm=resolved_pack.budget_per_arm,
        assigned_components_count=assigned_b_comps,
        mappings=arm_b_mappings,
        resolved_by_pair=resolved_by_pair,
        pair_durations_ms=pair_durations_ms,
    )

    budget = resolved_pack.budget_per_arm
    independent_adjudication_complete = (
        arm_a_metrics.independent_adjudicated_pairs_count == budget
        and arm_b_metrics.independent_adjudicated_pairs_count == budget
    )

    now_utc = ensure_utc(as_of) if as_of is not None else datetime.now(UTC)
    reasons: list[str] = []
    if resolved_pack.study_mode != "prospective":
        reasons.append("practice_mode_non_inferential")
    elif resolved_pack.cutoff_at is None:
        reasons.append("missing_prospective_cutoff")
    elif resolved_pack.cutoff_at > resolved_pack.created_at:
        reasons.append("cutoff_after_pack_creation")
    if resolved_pack.created_at > now_utc:
        reasons.append("future_study_pack")
    if any(ev.recorded_at > now_utc for ev in all_events):
        reasons.append("future_review_events")
    if any(ev.recorded_at < resolved_pack.created_at for ev in all_events):
        reasons.append("review_event_before_pack")
    if not loaded_sessions and not adj_events:
        reasons.append("missing_review_events")
    if any(status != "completed" for status in session_statuses if status != "review_bundle"):
        reasons.append("incomplete_study_session")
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
