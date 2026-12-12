"""Prospective evaluation manifest, leakage guards, blocking audit, and runner."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from services.ingestion.quantity_evidence import DEFAULT_REGISTRY_PATH
from services.ml.macro_bridge.interface import ensure_utc
from services.ml.matching.cohort import COHORT_ID
from services.ml.matching.experiment import (
    FEATURE_NAMES,
    cluster_bootstrap_precision_lcb,
    compute_average_precision,
    compute_precision_at_k,
)
from services.ml.matching.labeling import load_labeled_pairs
from services.ml.matching.review_events import (
    ReviewEvent,
    ReviewEventError,
    ReviewLog,
)
from services.ml.matching.schema import CohortProduct

if TYPE_CHECKING:
    from services.ml.matching.frozen_scoring import VerifiedFrozenBundle

FEATURE_VERSION = "matching-features-v1"
DEFAULT_PILOT_LABELS_PATH = Path("services/ml/matching/pilot_labels.v1.jsonl")
DEFAULT_PROSPECTIVE_BUNDLE_PATH = Path("services/ml/matching/pilot_logreg_bundle.v1.json")


class ProspectiveEvaluationError(ValueError):
    """Raised when a prospective manifest or evaluation violates immutability or exclusion rules."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def compute_feature_schema_sha256(feature_names: tuple[str, ...] = FEATURE_NAMES) -> str:
    """Return a deterministic SHA-256 digest of the frozen ordered feature schema."""
    payload = json.dumps(list(feature_names), separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


class EvaluationPolicy(BaseModel):
    """Frozen prospective evaluation policy gates."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    require_independent_adjudication: bool = True
    require_post_cutoff_capture: bool = True
    exclude_inspected_pilot_products: Literal[True] = True
    exclude_inspected_pilot_families: Literal[True] = True
    allow_pilot_reshuffle: Literal[False] = False
    blocking_predicate: Literal["brand_block"] = "brand_block"
    min_prospective_pairs: int = Field(default=60, ge=1)
    min_prospective_families: int = Field(default=20, ge=1)
    comparable_review_budget_pairs: int | None = Field(default=None, ge=1)


class ProspectiveManifest(BaseModel):
    """Immutable pre-registered manifest freezing pilot exclusions and model/bundle bindings."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1, 2] = 2
    manifest_id: str = Field(min_length=2, max_length=120)
    cohort: str = Field(min_length=1, max_length=120)
    created_at: datetime
    cutoff_at: datetime
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    pilot_labels_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    inspected_product_ids: tuple[int, ...]
    inspected_family_ids: tuple[str, ...]
    model_version: str = Field(min_length=1, max_length=120)
    feature_version: str = Field(min_length=1, max_length=120)
    feature_schema_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    frozen_threshold: float = Field(ge=0.0, le=1.0)
    label_version: str = Field(min_length=1, max_length=120)
    bundle_id: str | None = Field(default=None, min_length=3, max_length=160)
    model_bundle_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    model_parameters_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    feature_implementation_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    score_kind: Literal["uncalibrated_logistic_score"] | None = None
    threshold_scale: Literal["uncalibrated_logistic_score"] | None = None
    capture_id: str | None = Field(default=None, min_length=4, max_length=120)
    capture_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    evaluation_policy: EvaluationPolicy = Field(default_factory=EvaluationPolicy)

    @field_validator("created_at", "cutoff_at")
    @classmethod
    def _require_tz(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Manifest timestamps must be timezone-aware")
        return value

    @model_validator(mode="after")
    def _validate_manifest(self) -> ProspectiveManifest:
        if self.cutoff_at < self.created_at:
            raise ValueError("cutoff_at cannot precede created_at")
        if not self.inspected_product_ids:
            raise ValueError("inspected_product_ids cannot be empty")
        if not self.inspected_family_ids:
            raise ValueError("inspected_family_ids cannot be empty")
        if any(pid < 1 for pid in self.inspected_product_ids):
            raise ValueError("inspected_product_ids must contain positive integers")
        if len(set(self.inspected_product_ids)) != len(self.inspected_product_ids):
            raise ValueError("inspected_product_ids must be unique")
        if len(set(self.inspected_family_ids)) != len(self.inspected_family_ids):
            raise ValueError("inspected_family_ids must be unique")
        if self.schema_version == 2:
            required_v2 = (
                self.bundle_id,
                self.model_bundle_sha256,
                self.model_parameters_sha256,
                self.feature_implementation_sha256,
                self.score_kind,
                self.threshold_scale,
            )
            if any(item is None for item in required_v2):
                raise ValueError(
                    "ProspectiveManifest v2 requires bundle_id, model_bundle_sha256, "
                    "model_parameters_sha256, feature_implementation_sha256, score_kind, "
                    "and threshold_scale"
                )
        return self

    def manifest_sha256(self) -> str:
        """Compute a canonical SHA-256 digest over the entire frozen manifest."""
        payload = self.model_dump(mode="json")
        payload["created_at"] = self.created_at.astimezone(UTC).isoformat()
        payload["cutoff_at"] = self.cutoff_at.astimezone(UTC).isoformat()
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _resolve_verified_bundle(
    *,
    bundle_path: Path | None,
    verified_bundle: VerifiedFrozenBundle | None,
    cohort: str,
    verify_code_digests: bool,
    repo_root: Path | None = None,
) -> VerifiedFrozenBundle | None:
    if verified_bundle is None and bundle_path is None:
        return None
    from services.ml.matching.frozen_scoring import (
        FrozenScoringError,
        load_and_verify_frozen_bundle,
        verify_frozen_bundle,
    )

    try:
        if verified_bundle is not None:
            verify_frozen_bundle(
                verified_bundle.bundle,
                expected_cohort=cohort,
                verify_code_digests=verify_code_digests,
                repo_root=repo_root,
            )
            return verified_bundle
        assert bundle_path is not None
        return load_and_verify_frozen_bundle(
            bundle_path,
            expected_cohort=cohort,
            verify_code_digests=verify_code_digests,
            repo_root=repo_root,
        )
    except FrozenScoringError as exc:
        raise ProspectiveEvaluationError(exc.code, str(exc)) from exc


def build_prospective_manifest(
    *,
    manifest_id: str,
    source_state_sha256: str,
    model_version: str | None = None,
    frozen_threshold: float | None = None,
    label_version: str | None = None,
    pilot_labels_path: Path = DEFAULT_PILOT_LABELS_PATH,
    cohort: str = COHORT_ID,
    feature_version: str = FEATURE_VERSION,
    created_at: datetime | None = None,
    cutoff_at: datetime | None = None,
    extra_inspected_product_ids: Sequence[int] = (),
    extra_inspected_family_ids: Sequence[str] = (),
    evaluation_policy: EvaluationPolicy | None = None,
    bundle_path: Path | None = None,
    verified_bundle: VerifiedFrozenBundle | None = None,
    capture_id: str | None = None,
    capture_sha256: str | None = None,
    verify_code_digests: bool = False,
    repo_root: Path | None = None,
    schema_version: Literal[1, 2] | None = None,
) -> ProspectiveManifest:
    """Create a frozen prospective evaluation manifest bound to a verified model bundle."""
    if not pilot_labels_path.is_file():
        raise ProspectiveEvaluationError(
            "missing_pilot_labels", f"Pilot labels file not found: {pilot_labels_path}"
        )

    resolved_bundle = _resolve_verified_bundle(
        bundle_path=bundle_path,
        verified_bundle=verified_bundle,
        cohort=cohort,
        verify_code_digests=verify_code_digests,
        repo_root=repo_root,
    )

    target_schema: Literal[1, 2]
    if resolved_bundle is not None:
        if schema_version == 1:
            raise ProspectiveEvaluationError(
                "incompatible_manifest_schema",
                "Cannot combine a verified frozen bundle with legacy schema_version=1",
            )
        target_schema = 2
    elif schema_version == 1:
        target_schema = 1
    else:
        raise ProspectiveEvaluationError(
            "missing_frozen_bundle_provenance",
            "Building a v2 prospective manifest requires a verified frozen model bundle.",
        )

    pilot_sha = _sha256_file(pilot_labels_path)
    pilot_pairs = load_labeled_pairs(pilot_labels_path)
    prod_ids = {
        pid
        for pair in pilot_pairs
        for pid in (pair.left_product_id, pair.right_product_id)
    } | set(extra_inspected_product_ids)
    fam_ids = {pair.family_id for pair in pilot_pairs} | set(extra_inspected_family_ids)

    now_utc = created_at.astimezone(UTC) if created_at is not None else datetime.now(UTC)
    cutoff_utc = cutoff_at.astimezone(UTC) if cutoff_at is not None else now_utc

    if target_schema == 1:
        if model_version is None or frozen_threshold is None or label_version is None:
            raise ProspectiveEvaluationError(
                "missing_manifest_parameters",
                "Legacy v1 manifest requires model_version, frozen_threshold, and label_version",
            )
        return ProspectiveManifest(
            schema_version=1,
            manifest_id=manifest_id,
            cohort=cohort,
            created_at=now_utc,
            cutoff_at=cutoff_utc,
            source_state_sha256=source_state_sha256,
            pilot_labels_sha256=pilot_sha,
            inspected_product_ids=tuple(sorted(prod_ids)),
            inspected_family_ids=tuple(sorted(fam_ids)),
            model_version=model_version,
            feature_version=feature_version,
            feature_schema_sha256=compute_feature_schema_sha256(),
            frozen_threshold=frozen_threshold,
            label_version=label_version,
            evaluation_policy=evaluation_policy or EvaluationPolicy(),
        )

    assert resolved_bundle is not None
    b = resolved_bundle.bundle
    if model_version is not None and model_version != b.model_version:
        raise ProspectiveEvaluationError(
            "model_version_mismatch",
            f"Requested model_version {model_version!r} differs from bundle {b.model_version!r}",
        )
    if frozen_threshold is not None and frozen_threshold != b.frozen_threshold:
        raise ProspectiveEvaluationError(
            "threshold_mismatch",
            f"Requested threshold {frozen_threshold} differs from bundle {b.frozen_threshold}",
        )
    if feature_version != b.feature_version:
        raise ProspectiveEvaluationError(
            "feature_version_mismatch",
            f"Requested feature_version {feature_version!r} differs from bundle "
            f"{b.feature_version!r}",
        )
    resolved_label_version = label_version or b.provenance.label_version

    return ProspectiveManifest(
        schema_version=2,
        manifest_id=manifest_id,
        cohort=cohort,
        created_at=now_utc,
        cutoff_at=cutoff_utc,
        source_state_sha256=source_state_sha256,
        pilot_labels_sha256=pilot_sha,
        inspected_product_ids=tuple(sorted(prod_ids)),
        inspected_family_ids=tuple(sorted(fam_ids)),
        model_version=b.model_version,
        feature_version=b.feature_version,
        feature_schema_sha256=b.feature_schema_sha256,
        frozen_threshold=b.frozen_threshold,
        label_version=resolved_label_version,
        bundle_id=b.bundle_id,
        model_bundle_sha256=resolved_bundle.bundle_file_sha256,
        model_parameters_sha256=b.model_parameters_sha256,
        feature_implementation_sha256=b.provenance.feature_implementation_sha256,
        score_kind=b.score_kind,
        threshold_scale=b.threshold_scale,
        capture_id=capture_id,
        capture_sha256=capture_sha256,
        evaluation_policy=evaluation_policy or EvaluationPolicy(),
    )


def verify_prospective_manifest(
    manifest: ProspectiveManifest,
    *,
    pilot_labels_path: Path | None = None,
    expected_manifest_sha256: str | None = None,
    expected_source_state_sha256: str | None = None,
    expected_model_version: str | None = None,
    expected_feature_version: str | None = None,
    expected_frozen_threshold: float | None = None,
    expected_label_version: str | None = None,
    bundle_path: Path | None = None,
    verified_bundle: VerifiedFrozenBundle | None = None,
    verify_code_digests: bool = False,
    repo_root: Path | None = None,
) -> str:
    """Verify immutable hashes and frozen parameter/bundle bindings on a prospective manifest."""
    actual_digest = manifest.manifest_sha256()
    if expected_manifest_sha256 is not None and actual_digest != expected_manifest_sha256:
        raise ProspectiveEvaluationError(
            "manifest_hash_mismatch",
            f"Manifest SHA-256 mismatch: expected {expected_manifest_sha256}, got {actual_digest}",
        )
    expected_feat_sha = compute_feature_schema_sha256()
    if manifest.feature_schema_sha256 != expected_feat_sha:
        raise ProspectiveEvaluationError(
            "feature_schema_mismatch",
            "Manifest feature_schema_sha256 does not match frozen FEATURE_NAMES",
        )
    if (
        expected_source_state_sha256 is not None
        and manifest.source_state_sha256 != expected_source_state_sha256
    ):
        raise ProspectiveEvaluationError(
            "source_state_hash_mismatch",
            "Manifest source_state_sha256 does not match expected frozen state hash",
        )
    if expected_model_version is not None and manifest.model_version != expected_model_version:
        raise ProspectiveEvaluationError("model_version_mismatch", "Model version drifted")
    if (
        expected_feature_version is not None
        and manifest.feature_version != expected_feature_version
    ):
        raise ProspectiveEvaluationError("feature_version_mismatch", "Feature version drifted")
    if (
        expected_frozen_threshold is not None
        and manifest.frozen_threshold != expected_frozen_threshold
    ):
        raise ProspectiveEvaluationError("threshold_mismatch", "Frozen threshold drifted")
    if expected_label_version is not None and manifest.label_version != expected_label_version:
        raise ProspectiveEvaluationError("label_version_mismatch", "Label version drifted")

    resolved_bundle = _resolve_verified_bundle(
        bundle_path=bundle_path,
        verified_bundle=verified_bundle,
        cohort=manifest.cohort,
        verify_code_digests=verify_code_digests,
        repo_root=repo_root,
    )
    if resolved_bundle is not None:
        if manifest.schema_version != 2:
            raise ProspectiveEvaluationError(
                "legacy_manifest_missing_frozen_bundle_provenance",
                "Legacy v1 manifest lacks frozen bundle byte hashes and cannot be auto-migrated",
            )
        b = resolved_bundle.bundle
        if resolved_bundle.bundle_file_sha256 != manifest.model_bundle_sha256:
            raise ProspectiveEvaluationError(
                "bundle_hash_mismatch",
                "Frozen bundle file SHA-256 does not match manifest model_bundle_sha256",
            )
        if b.model_parameters_sha256 != manifest.model_parameters_sha256:
            raise ProspectiveEvaluationError(
                "model_parameters_hash_mismatch",
                "Frozen bundle parameters SHA-256 does not match manifest model_parameters_sha256",
            )
        if b.provenance.feature_implementation_sha256 != manifest.feature_implementation_sha256:
            raise ProspectiveEvaluationError(
                "feature_implementation_hash_mismatch",
                "Frozen bundle feature_implementation_sha256 does not match manifest",
            )
        if b.bundle_id != manifest.bundle_id:
            raise ProspectiveEvaluationError("bundle_id_mismatch", "Bundle ID drifted")
        if b.model_version != manifest.model_version:
            raise ProspectiveEvaluationError(
                "model_version_mismatch", "Bundle model_version drifted"
            )
        if b.feature_version != manifest.feature_version:
            raise ProspectiveEvaluationError(
                "feature_version_mismatch", "Bundle feature_version drifted"
            )
        if b.feature_schema_sha256 != manifest.feature_schema_sha256:
            raise ProspectiveEvaluationError(
                "feature_schema_mismatch", "Bundle feature_schema_sha256 drifted"
            )
        if b.frozen_threshold != manifest.frozen_threshold:
            raise ProspectiveEvaluationError(
                "threshold_mismatch", "Bundle frozen_threshold drifted"
            )
        if b.score_kind != manifest.score_kind or b.threshold_scale != manifest.threshold_scale:
            raise ProspectiveEvaluationError(
                "score_scale_mismatch", "Bundle score_kind or threshold_scale drifted"
            )

    if pilot_labels_path is not None:
        if not pilot_labels_path.is_file():
            raise ProspectiveEvaluationError(
                "missing_pilot_labels", f"Pilot labels file not found: {pilot_labels_path}"
            )
        actual_pilot_sha = _sha256_file(pilot_labels_path)
        if actual_pilot_sha != manifest.pilot_labels_sha256:
            raise ProspectiveEvaluationError(
                "pilot_labels_hash_mismatch",
                "Pilot labels file hash does not match frozen manifest pilot_labels_sha256",
            )
        pilot_pairs = load_labeled_pairs(pilot_labels_path)
        pilot_prods = {
            pid
            for pair in pilot_pairs
            for pid in (pair.left_product_id, pair.right_product_id)
        }
        pilot_fams = {pair.family_id for pair in pilot_pairs}
        missing_prods = pilot_prods - set(manifest.inspected_product_ids)
        missing_fams = pilot_fams - set(manifest.inspected_family_ids)
        if missing_prods or missing_fams:
            raise ProspectiveEvaluationError(
                "incomplete_pilot_exclusions",
                f"Manifest omits inspected pilot products ({len(missing_prods)}) "
                f"or families ({len(missing_fams)})",
            )

    return actual_digest


def evaluate_brand_block_predicate(
    left_normalized_brand: str, right_normalized_brand: str
) -> bool:
    """Evaluate the actual brand_block predicate independently of discovery_source provenance."""
    return bool(left_normalized_brand and left_normalized_brand == right_normalized_brand)


class BlockingRecallAudit(BaseModel):
    """Blocking recall summary separating predicate pass rate from discovery provenance."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    blocking_predicate: Literal["brand_block"] = "brand_block"
    denominator_kind: Literal["selected_probe_positives", "blind_independent_sample"]
    positives_total: int = Field(ge=0)
    positives_passing_predicate: int = Field(ge=0)
    conditional_recall: float | None = Field(default=None, ge=0.0, le=1.0)
    by_discovery_source: dict[str, dict[str, int]]
    blind_general_recall_measurable: bool
    denominator_limitation_note: str


def compute_blocking_recall_audit(
    records: Sequence[tuple[CohortProduct, CohortProduct, str, bool | None]],
    *,
    denominator_kind: Literal[
        "selected_probe_positives", "blind_independent_sample"
    ] = "selected_probe_positives",
) -> BlockingRecallAudit:
    """Measure brand_block predicate recall separately from discovery_source provenance."""
    positives = [
        (left, right, source)
        for left, right, source, is_comp in records
        if is_comp is True
    ]
    by_source: dict[str, dict[str, int]] = defaultdict(
        lambda: {"positives_total": 0, "passes_brand_block_predicate": 0}
    )
    passing_total = 0
    for left, right, source in positives:
        passes = evaluate_brand_block_predicate(left.normalized_brand, right.normalized_brand)
        by_source[source]["positives_total"] += 1
        if passes:
            by_source[source]["passes_brand_block_predicate"] += 1
            passing_total += 1

    recall = round(passing_total / len(positives), 4) if positives else None
    is_blind = denominator_kind == "blind_independent_sample"
    note = (
        "Measured on an independent blind sample; unprobed pairs are represented in the "
        "denominator."
        if is_blind
        else "Conditional recall only over positives surfaced by candidate probes "
        "(brand_block, outside_block_upc_prefix, outside_block_title_shingle, manual_probe). "
        "Pairs missed by all probes are absent from the denominator, so this figure does not "
        "measure blind general blocking recall."
    )
    return BlockingRecallAudit(
        denominator_kind=denominator_kind,
        positives_total=len(positives),
        positives_passing_predicate=passing_total,
        conditional_recall=recall,
        by_discovery_source=dict(sorted(by_source.items())),
        blind_general_recall_measurable=is_blind,
        denominator_limitation_note=note,
    )


def validate_prospective_exclusions(
    manifest: ProspectiveManifest,
    *,
    products: Sequence[CohortProduct],
    events: Sequence[ReviewEvent],
    prospective_state_sha256: str,
    as_of: datetime | None = None,
) -> None:
    """Reject any reuse of inspected pilot products, families, or pre-cutoff snapshots."""
    now_utc = ensure_utc(as_of) if as_of is not None else datetime.now(UTC)
    if (
        manifest.evaluation_policy.require_post_cutoff_capture
        and prospective_state_sha256 == manifest.source_state_sha256
    ):
        raise ProspectiveEvaluationError(
            "pilot_state_reuse",
            "Prospective source_state_sha256 matches the inspected pilot state; "
            "reshuffling the pilot snapshot is forbidden",
        )

    excluded_products = set(manifest.inspected_product_ids)
    excluded_families = set(manifest.inspected_family_ids)

    prod_by_id: dict[int, CohortProduct] = {}
    for prod in products:
        if prod.product_id in excluded_products:
            raise ProspectiveEvaluationError(
                "inspected_pilot_product_reuse",
                f"Inspected pilot product_id {prod.product_id} appeared in prospective cohort",
            )
        if prod.family_id in excluded_families:
            raise ProspectiveEvaluationError(
                "inspected_pilot_family_reuse",
                f"Inspected pilot family_id {prod.family_id!r} appeared in prospective cohort",
            )
        if manifest.evaluation_policy.require_post_cutoff_capture:
            if prod.available_at is None or prod.available_at.utcoffset() is None:
                raise ProspectiveEvaluationError(
                    "unknown_product_availability",
                    f"Product {prod.product_id} needs timezone-aware availability",
                )
            if prod.available_at <= manifest.cutoff_at:
                raise ProspectiveEvaluationError(
                    "pre_cutoff_product_capture",
                    f"Product {prod.product_id} has available_at <= manifest cutoff_at",
                )
            if prod.available_at > now_utc:
                raise ProspectiveEvaluationError(
                    "future_product_availability",
                    f"Product {prod.product_id} is unavailable at the assessment time",
                )
        prod_by_id[prod.product_id] = prod

    for ev in events:
        if ev.recorded_at > now_utc:
            raise ProspectiveEvaluationError(
                "future_review_event", f"Event {ev.event_id!r} follows the assessment time"
            )
        if ev.left_product_id in excluded_products or ev.right_product_id in excluded_products:
            raise ProspectiveEvaluationError(
                "inspected_pilot_product_reuse",
                f"Event {ev.event_id!r} references an inspected pilot product_id",
            )
        for pid in (ev.left_product_id, ev.right_product_id):
            prod_entry = prod_by_id.get(pid)
            if prod_entry is not None and prod_entry.family_id in excluded_families:
                raise ProspectiveEvaluationError(
                    "inspected_pilot_family_reuse",
                    f"Event {ev.event_id!r} references inspected pilot family "
                    f"{prod_entry.family_id!r}",
                )
        if (
            manifest.evaluation_policy.require_post_cutoff_capture
            and ev.recorded_at <= manifest.cutoff_at
        ):
            raise ProspectiveEvaluationError(
                "pre_cutoff_review_event",
                f"Event {ev.event_id!r} was recorded at or before manifest cutoff_at",
            )


class ProspectiveEvaluationResult(BaseModel):
    """Result of prospective evaluation or explicit blocked status."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    manifest_schema_version: Literal[1, 2] = 2
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    cohort: str
    evaluated_at: datetime
    status: Literal["blocked", "evaluated"]
    certified_evaluation: bool = False
    block_reasons: tuple[str, ...]
    bundle_id: str | None = None
    model_bundle_sha256: str | None = None
    model_parameters_sha256: str | None = None
    score_kind: str | None = None
    prospective_state_sha256: str | None = None
    prospective_products_count: int = Field(ge=0)
    prospective_families_count: int = Field(ge=0)
    adjudicated_pairs_total: int = Field(ge=0)
    resolved_binary_pairs: int = Field(ge=0)
    unknown_pairs: int = Field(ge=0)
    skip_pairs: int = Field(ge=0)
    disagreement_pairs: int = Field(ge=0)
    local_operator_only_pairs: int = Field(ge=0)
    agent_suggestion_events: int = Field(ge=0)
    average_precision: float | None = Field(default=None, ge=0.0, le=1.0)
    precision_at_10: float | None = Field(default=None, ge=0.0, le=1.0)
    precision_at_20: float | None = Field(default=None, ge=0.0, le=1.0)
    high_priority_yield: int = Field(default=0, ge=0)
    high_priority_precision: float | None = Field(default=None, ge=0.0, le=1.0)
    high_priority_lcb_95: float | None = Field(default=None, ge=0.0, le=1.0)
    brier_score: float | None = Field(default=None, ge=0.0, le=1.0)
    log_loss: float | None = Field(default=None, ge=0.0)
    blocking_recall_audit: BlockingRecallAudit | None = None


def run_prospective_evaluation(
    manifest: ProspectiveManifest,
    *,
    post_cutoff_products: Sequence[CohortProduct] = (),
    post_cutoff_events: Sequence[ReviewEvent] = (),
    prospective_state_sha256: str | None = None,
    prospective_artifact_sha256: str | None = None,
    bundle_path: Path | None = None,
    verified_bundle: VerifiedFrozenBundle | None = None,
    verify_code_digests: bool = False,
    repo_root: Path | None = None,
    pair_scores: dict[str, float] | None = None,
    pair_calibrated_probs: dict[str, float] | None = None,
    pair_discovery_sources: dict[str, str] | None = None,
    score_pair_fn: Callable[[CohortProduct, CohortProduct], float] | None = None,
    denominator_kind: Literal[
        "selected_probe_positives", "blind_independent_sample"
    ] = "selected_probe_positives",
    pilot_labels_path: Path | None = None,
    expected_manifest_sha256: str | None = None,
    evidence_registry: dict[str, Any] | None = None,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    as_of: datetime | None = None,
) -> ProspectiveEvaluationResult:
    """Run prospective evaluation with a verified frozen bundle or return blocked status."""
    if pair_scores is not None or pair_calibrated_probs is not None or score_pair_fn is not None:
        raise ProspectiveEvaluationError(
            "unbound_caller_scores_forbidden",
            "Caller-supplied unbound pair_scores, probabilities, or ad-hoc scorers are forbidden; "
            "prospective evaluation must score pairs via a verified frozen bundle.",
        )

    manifest_digest = verify_prospective_manifest(
        manifest,
        pilot_labels_path=pilot_labels_path,
        expected_manifest_sha256=expected_manifest_sha256,
        bundle_path=bundle_path if manifest.schema_version == 2 else None,
        verified_bundle=verified_bundle if manifest.schema_version == 2 else None,
        verify_code_digests=verify_code_digests,
        repo_root=repo_root,
    )
    now_utc = as_of.astimezone(UTC) if as_of is not None else datetime.now(UTC)

    resolved_bundle: VerifiedFrozenBundle | None = None
    if manifest.schema_version == 2:
        resolved_bundle = _resolve_verified_bundle(
            bundle_path=bundle_path,
            verified_bundle=verified_bundle,
            cohort=manifest.cohort,
            verify_code_digests=verify_code_digests,
            repo_root=repo_root,
        )

    missing_reasons: list[str] = []
    if manifest.schema_version == 1:
        missing_reasons.append("legacy_manifest_missing_frozen_bundle_provenance")
    elif resolved_bundle is None:
        missing_reasons.append("missing_frozen_bundle")
    if prospective_state_sha256 is None:
        missing_reasons.append("missing_prospective_state_sha256")
    if not post_cutoff_products:
        missing_reasons.append("missing_post_cutoff_products")
    if not post_cutoff_events:
        missing_reasons.append("missing_post_cutoff_review_events")

    if missing_reasons:
        return ProspectiveEvaluationResult(
            manifest_schema_version=manifest.schema_version,
            manifest_sha256=manifest_digest,
            cohort=manifest.cohort,
            evaluated_at=now_utc,
            status="blocked",
            certified_evaluation=False,
            block_reasons=tuple(missing_reasons),
            bundle_id=manifest.bundle_id,
            model_bundle_sha256=manifest.model_bundle_sha256,
            model_parameters_sha256=manifest.model_parameters_sha256,
            score_kind=manifest.score_kind,
            prospective_state_sha256=prospective_state_sha256,
            prospective_products_count=len(post_cutoff_products),
            prospective_families_count=len({p.family_id for p in post_cutoff_products}),
            adjudicated_pairs_total=0,
            resolved_binary_pairs=0,
            unknown_pairs=0,
            skip_pairs=0,
            disagreement_pairs=0,
            local_operator_only_pairs=0,
            agent_suggestion_events=0,
        )

    assert prospective_state_sha256 is not None
    assert resolved_bundle is not None
    validate_prospective_exclusions(
        manifest,
        products=post_cutoff_products,
        events=post_cutoff_events,
        prospective_state_sha256=prospective_state_sha256,
        as_of=now_utc,
    )

    prod_by_id = {p.product_id: p for p in post_cutoff_products}
    log = ReviewLog()
    try:
        log.import_events(
            post_cutoff_events,
            expected_artifact_sha256=prospective_artifact_sha256,
            expected_state_sha256=prospective_state_sha256,
            validate_evidence=True,
            evidence_registry=evidence_registry,
            registry_path=registry_path,
        )
    except ReviewEventError as exc:
        raise ProspectiveEvaluationError(exc.code, str(exc)) from exc

    resolved_map = log.resolve_all(
        current_artifact_sha256=prospective_artifact_sha256,
        current_state_sha256=prospective_state_sha256,
    )
    agent_events = sum(1 for ev in log.events if ev.reviewer_role == "agent_suggestion")

    adjudicated_resolved = [
        res
        for res in resolved_map.values()
        if res.active_event is not None
        and res.review_authority == "independent_adjudication"
        and not res.is_stale
    ]
    local_only_count = sum(
        1
        for res in resolved_map.values()
        if res.active_event is not None and res.review_authority == "local_operator"
    )

    active_scope = (
        adjudicated_resolved
        if manifest.evaluation_policy.require_independent_adjudication
        else [
            res
            for res in resolved_map.values()
            if res.active_event is not None and not res.is_stale
        ]
    )

    unknown_count = sum(1 for r in active_scope if r.decision == "unknown")
    skip_count = sum(1 for r in active_scope if r.decision == "skip")
    disagreement_count = sum(1 for r in active_scope if r.decision == "disagreement")
    binary_items = [r for r in active_scope if r.is_comparable is not None]

    # Verify all binary items have corresponding products in the prospective cohort.
    missing_prod_refs = [
        r.pair_id
        for r in binary_items
        if r.active_event is None
        or r.active_event.left_product_id not in prod_by_id
        or r.active_event.right_product_id not in prod_by_id
    ]
    if missing_prod_refs:
        raise ProspectiveEvaluationError(
            "missing_prospective_product_metadata",
            f"Prospective products missing for pairs: {missing_prod_refs[:5]}",
        )

    binary_families = {
        prod_by_id[r.active_event.left_product_id].family_id
        for r in binary_items
        if r.active_event is not None
    }

    block_reasons: list[str] = []
    if (
        manifest.evaluation_policy.require_independent_adjudication
        and not adjudicated_resolved
    ):
        block_reasons.append("missing_independent_adjudication")
    if len(binary_items) < manifest.evaluation_policy.min_prospective_pairs:
        block_reasons.append(
            f"insufficient_prospective_binary_pairs "
            f"({len(binary_items)} < {manifest.evaluation_policy.min_prospective_pairs})"
        )
    if len(binary_families) < manifest.evaluation_policy.min_prospective_families:
        block_reasons.append(
            f"insufficient_prospective_families "
            f"({len(binary_families)} < {manifest.evaluation_policy.min_prospective_families})"
        )

    scores: list[float] = []
    y_true: list[int] = []
    families: list[str] = []
    audit_records: list[tuple[CohortProduct, CohortProduct, str, bool | None]] = []

    if not block_reasons:
        from services.ml.matching.frozen_scoring import score_cohort_pair

        for res in binary_items:
            assert res.active_event is not None
            left = prod_by_id[res.active_event.left_product_id]
            right = prod_by_id[res.active_event.right_product_id]
            score = score_cohort_pair(resolved_bundle.bundle, left, right)
            scores.append(score)
            y_true.append(1 if res.is_comparable else 0)
            families.append(left.family_id)
            disc_source = (
                pair_discovery_sources.get(res.pair_id, "unknown_source")
                if pair_discovery_sources is not None
                else (
                    "brand_block"
                    if evaluate_brand_block_predicate(
                        left.normalized_brand, right.normalized_brand
                    )
                    else "outside_block"
                )
            )
            audit_records.append((left, right, disc_source, res.is_comparable))

    if block_reasons:
        return ProspectiveEvaluationResult(
            manifest_schema_version=manifest.schema_version,
            manifest_sha256=manifest_digest,
            cohort=manifest.cohort,
            evaluated_at=now_utc,
            status="blocked",
            certified_evaluation=False,
            block_reasons=tuple(block_reasons),
            bundle_id=resolved_bundle.bundle.bundle_id,
            model_bundle_sha256=resolved_bundle.bundle_file_sha256,
            model_parameters_sha256=resolved_bundle.bundle.model_parameters_sha256,
            score_kind=resolved_bundle.bundle.score_kind,
            prospective_state_sha256=prospective_state_sha256,
            prospective_products_count=len(post_cutoff_products),
            prospective_families_count=len({p.family_id for p in post_cutoff_products}),
            adjudicated_pairs_total=len(adjudicated_resolved),
            resolved_binary_pairs=len(binary_items),
            unknown_pairs=unknown_count,
            skip_pairs=skip_count,
            disagreement_pairs=disagreement_count,
            local_operator_only_pairs=local_only_count,
            agent_suggestion_events=agent_events,
        )

    flagged = [s >= manifest.frozen_threshold for s in scores]
    hp_prec, hp_lcb = cluster_bootstrap_precision_lcb(y_true, flagged, families)

    audit = compute_blocking_recall_audit(audit_records, denominator_kind=denominator_kind)
    return ProspectiveEvaluationResult(
        manifest_schema_version=manifest.schema_version,
        manifest_sha256=manifest_digest,
        cohort=manifest.cohort,
        evaluated_at=now_utc,
        status="evaluated",
        certified_evaluation=True,
        block_reasons=(),
        bundle_id=resolved_bundle.bundle.bundle_id,
        model_bundle_sha256=resolved_bundle.bundle_file_sha256,
        model_parameters_sha256=resolved_bundle.bundle.model_parameters_sha256,
        score_kind=resolved_bundle.bundle.score_kind,
        prospective_state_sha256=prospective_state_sha256,
        prospective_products_count=len(post_cutoff_products),
        prospective_families_count=len({p.family_id for p in post_cutoff_products}),
        adjudicated_pairs_total=len(adjudicated_resolved),
        resolved_binary_pairs=len(binary_items),
        unknown_pairs=unknown_count,
        skip_pairs=skip_count,
        disagreement_pairs=disagreement_count,
        local_operator_only_pairs=local_only_count,
        agent_suggestion_events=agent_events,
        average_precision=round(compute_average_precision(y_true, scores), 4),
        precision_at_10=round(compute_precision_at_k(y_true, scores, 10), 4),
        precision_at_20=round(compute_precision_at_k(y_true, scores, 20), 4),
        high_priority_yield=sum(flagged),
        high_priority_precision=hp_prec,
        high_priority_lcb_95=hp_lcb,
        brier_score=None,
        log_loss=None,
        blocking_recall_audit=audit,
    )


def save_prospective_manifest(path: Path, manifest: ProspectiveManifest) -> None:
    """Atomically persist a frozen prospective manifest JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = manifest.model_dump_json(indent=2) + "\n"
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w", dir=path.parent, delete=False, encoding="utf-8", newline="\n"
        ) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def load_prospective_manifest(path: Path) -> ProspectiveManifest:
    """Load and validate a frozen prospective manifest JSON file."""
    try:
        return ProspectiveManifest.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ProspectiveEvaluationError(
            "invalid_manifest", f"Failed to load prospective manifest {path}: {exc}"
        ) from exc
