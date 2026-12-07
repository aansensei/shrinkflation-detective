"""Typed contracts for real product-matching cohort extraction, labeling, and evaluation."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

RelationLabel = Literal[
    "comparable_variant",
    "coexisting_package_size",
    "different_variant",
    "confirmed_successor",
    "unknown",
]

DiscoverySource = Literal[
    "brand_block",
    "outside_block_upc_prefix",
    "outside_block_title_shingle",
    "manual_probe",
]

DecisionState = Literal[
    "priority_review",
    "review_needed",
    "abstain_unresolved",
    "low_priority",
]

PilotPairStatus = Literal["inspected_pilot", "unreviewed_candidate"]

ScoreKind = Literal["uncalibrated_logistic_score"]


class CohortProduct(BaseModel):
    """Single licensed product record extracted read-only for an explicit cohort."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    product_id: int = Field(ge=1)
    code: str = Field(min_length=1)
    product_name: str = Field(min_length=1)
    brands: str = Field(min_length=1)
    normalized_brand: str
    family_id: str
    categories_tags: tuple[str, ...] = ()
    labels_tags: tuple[str, ...] = ()
    quantity_raw: str | None = None
    product_quantity: float | None = None
    product_quantity_unit: str | None = None
    parsed_amount: float | None = None
    parsed_unit: str | None = None
    normalized_quantity: float | None = None
    base_unit: Literal["g", "ml", "ct"] | None = None
    us_price_count: int = Field(ge=1)
    first_observed_date: str | None = None
    last_observed_date: str | None = None
    source: str | None = None
    source_last_synced: str | None = None
    snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    available_at: datetime | None = None


class CohortCoverage(BaseModel):
    """Measured coverage summary for the bounded cohort extraction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    cohort: str
    country: str
    category_tag: str
    state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    extracted_at: datetime
    total_active_products: int = Field(ge=0)
    country_priced_products: int = Field(ge=0)
    cohort_products_all: int = Field(ge=0)
    cohort_products_named_branded: int = Field(ge=0)
    distinct_normalized_brands: int = Field(ge=0)
    distinct_families: int = Field(ge=0)
    products_with_quantity_raw: int = Field(ge=0)
    products_with_parsed_quantity: int = Field(ge=0)
    source_snapshot_sha256: str
    available_at: datetime | None = None


class CandidatePair(BaseModel):
    """Deterministic candidate pair emitted by blocking and token similarity."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pair_id: str
    cohort: str
    left_product_id: int = Field(ge=1)
    right_product_id: int = Field(ge=1)
    left_code: str
    right_code: str
    left_name: str
    right_name: str
    left_brand: str
    right_brand: str
    left_quantity: str | None = None
    right_quantity: str | None = None
    family_id: str
    discovery_source: DiscoverySource
    baseline_score: float = Field(ge=0.0, le=1.0)
    shared_shingles: tuple[str, ...] = ()

    @model_validator(mode="after")
    def check_canonical_order(self) -> CandidatePair:
        if self.left_product_id >= self.right_product_id:
            raise ValueError("Candidate pairs must enforce left_product_id < right_product_id")
        return self


class LabeledPair(BaseModel):
    """Reviewed product pair adhering to the M1 labeling contract."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pair_id: str
    cohort: str
    left_product_id: int = Field(ge=1)
    right_product_id: int = Field(ge=1)
    left_code: str
    right_code: str
    left_name: str
    right_name: str
    left_brand: str
    right_brand: str
    left_quantity: str | None = None
    right_quantity: str | None = None
    family_id: str
    discovery_source: DiscoverySource
    label: RelationLabel
    is_comparable: bool | None
    is_confirmed_successor: bool = False
    hard_negative_type: str | None = None
    label_source: Literal["source_metadata_review"] = "source_metadata_review"
    reviewer: str = Field(min_length=1)
    reviewed_at: str = Field(min_length=1)
    rationale: str = Field(min_length=5)
    uncertain: bool = False
    disagreement_note: str | None = None
    source_snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_label_consistency(self) -> LabeledPair:
        if self.left_product_id >= self.right_product_id:
            raise ValueError("LabeledPair must enforce left_product_id < right_product_id")
        expected_id = f"{self.left_product_id}::{self.right_product_id}"
        if self.pair_id != expected_id:
            raise ValueError(f"pair_id must equal {expected_id}")
        if self.label == "unknown":
            if self.is_comparable is not None:
                raise ValueError("unknown label must set is_comparable=None")
            if self.is_confirmed_successor:
                raise ValueError("unknown label cannot be a confirmed successor")
        elif self.label == "different_variant":
            if self.is_comparable is not False:
                raise ValueError("different_variant must set is_comparable=False")
            if self.is_confirmed_successor:
                raise ValueError("different_variant cannot be a confirmed successor")
        elif self.label == "confirmed_successor":
            if self.is_comparable is not True or not self.is_confirmed_successor:
                raise ValueError(
                    "confirmed_successor requires is_comparable=True "
                    "and is_confirmed_successor=True"
                )
        else:
            # Comparable and coexisting variants do not imply a confirmed successor.
            if self.is_comparable is not True:
                raise ValueError(f"{self.label} must set is_comparable=True")
            if self.is_confirmed_successor:
                raise ValueError(f"{self.label} cannot set is_confirmed_successor=True")
        return self


class MatchingQueueProduct(BaseModel):
    """Sanitized product reference in the experimental review queue."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    product_id: int = Field(ge=1)
    code: str = Field(pattern=r"^[0-9]+$")
    name: str = Field(min_length=1)
    brand: str | None
    quantity: str | None
    source_url: str

    @model_validator(mode="after")
    def validate_source(self) -> MatchingQueueProduct:
        if self.source_url != f"https://world.openfoodfacts.org/product/{self.code}":
            raise ValueError("Product source must identify its Open Food Facts code")
        return self


class QueueCohortCoverage(BaseModel):
    """Coverage counts connecting the source capture to the bounded review queue."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_active_products: int = Field(ge=0)
    cohort_products_named_branded: int = Field(ge=0)
    distinct_families: int = Field(ge=0)
    eligible_candidates_total: int = Field(ge=0)
    unreviewed_candidates_in_queue: int = Field(ge=0)
    inspected_pilot_in_queue: int = Field(ge=0)


class QueueUnavailablePayload(BaseModel):
    """Explicit unavailability payload emitted instead of synthetic or rule fallbacks."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    availability: Literal["unavailable"] = "unavailable"
    reason: str = Field(min_length=1)
    details: str | None = None
    cohort: str | None = None
    generated_at: datetime | None = None


class MatchingQueueItem(BaseModel):
    """Single ranked candidate pair in the investigator review queue."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pair_id: str
    rank: int = Field(ge=1)
    decision_state: DecisionState
    model_score: float = Field(ge=0.0, le=1.0)
    calibrated_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    baseline_score: float = Field(ge=0.0, le=1.0)
    family_id: str
    discovery_source: str
    pilot_pair_status: PilotPairStatus | None = None
    reasons: tuple[str, ...]
    unresolved_reason: str | None = None
    reviewed_label: str | None = None
    left: MatchingQueueProduct
    right: MatchingQueueProduct

    @model_validator(mode="after")
    def validate_pair(self) -> MatchingQueueItem:
        if self.left.product_id >= self.right.product_id:
            raise ValueError("Queue pair must be canonical")
        if self.pair_id != f"{self.left.product_id}::{self.right.product_id}":
            raise ValueError("Queue pair identity must match product references")
        if self.decision_state == "abstain_unresolved" and not self.unresolved_reason:
            raise ValueError("Abstention requires a reason")
        return self


class MatchingEvaluationSummary(BaseModel):
    """Metrics summary exposed with the matching queue artifact."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    labeled_pairs_total: int = Field(ge=0)
    resolved_binary_pairs: int = Field(ge=0)
    unknown_pairs: int = Field(ge=0)
    test_pairs: int = Field(ge=0)
    test_families: int = Field(ge=0)
    baseline_average_precision: float | None = Field(default=None, ge=0, le=1)
    model_average_precision: float | None = Field(default=None, ge=0, le=1)
    baseline_precision_at_k: float | None = Field(default=None, ge=0, le=1)
    model_precision_at_k: float | None = Field(default=None, ge=0, le=1)
    high_priority_precision: float | None = Field(default=None, ge=0, le=1)
    high_priority_lcb_95: float | None = Field(default=None, ge=0, le=1)
    high_priority_yield: int = Field(ge=0)
    brier_score: float | None = Field(default=None, ge=0, le=1)
    log_loss: float | None = Field(default=None, ge=0)
    blocking_recall: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def validate_support(self) -> MatchingEvaluationSummary:
        if self.resolved_binary_pairs + self.unknown_pairs != self.labeled_pairs_total:
            raise ValueError("Label counts must reconcile")
        if not self.test_families <= self.test_pairs <= self.resolved_binary_pairs:
            raise ValueError("Test support must fit resolved labels")
        if self.high_priority_yield > self.test_pairs:
            raise ValueError("High-priority yield exceeds test support")
        if self.high_priority_lcb_95 is not None and (
            self.high_priority_precision is None
            or self.high_priority_lcb_95 > self.high_priority_precision
        ):
            raise ValueError("Precision bound must not exceed observed precision")
        if self.high_priority_yield == 0 and (
            self.high_priority_precision is not None or self.high_priority_lcb_95 is not None
        ):
            raise ValueError("Zero yield has unavailable precision")
        return self


class MatchingQueueArtifact(BaseModel):
    """Versioned experimental investigator queue artifact."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    is_experimental: Literal[True] = True
    is_synthetic: Literal[False] = False
    generated_at: datetime
    expires_at: datetime
    cohort: str
    source: str = "Open Prices / Open Food Facts"
    license: Literal["ODbL-1.0"] = "ODbL-1.0"
    capture_id: str | None = Field(default=None, min_length=4, max_length=120)
    capture_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_fetched_at: datetime | None = None
    data_version: str
    label_version: str
    model_version: str
    bundle_id: str | None = Field(default=None, min_length=3, max_length=160)
    bundle_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    model_parameters_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    feature_version: str | None = None
    feature_schema_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    feature_implementation_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    score_kind: ScoreKind | None = None
    threshold_scale: ScoreKind | None = None
    baseline_name: str
    frozen_threshold: float = Field(ge=0.0, le=1.0)
    gate_status: Literal["shadow_only", "blocked", "ready_for_review"]
    gate_reasons: tuple[str, ...]
    probability_calibrated: bool
    calibration_note: str
    cohort_coverage: QueueCohortCoverage | None = None
    evaluation_summary: MatchingEvaluationSummary
    items: tuple[MatchingQueueItem, ...]

    @model_validator(mode="after")
    def validate_artifact(self) -> MatchingQueueArtifact:
        if self.generated_at.utcoffset() is None or self.expires_at.utcoffset() is None:
            raise ValueError("Artifact timestamps require timezones")
        if self.source_fetched_at is not None and self.source_fetched_at.utcoffset() is None:
            raise ValueError("source_fetched_at requires timezone")
        if self.expires_at <= self.generated_at:
            raise ValueError("Artifact expiry must follow generation")
        if len(self.items) > 48 or len({i.pair_id for i in self.items}) != len(self.items):
            raise ValueError("Queue must be bounded and pair identities unique")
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
                self.gate_reasons or not self.probability_calibrated
                or not s.high_priority_yield or s.high_priority_precision is None
                or s.high_priority_precision < 0.95 or s.high_priority_lcb_95 is None
                or s.high_priority_lcb_95 < 0.90
            ):
                raise ValueError("Review promotion lacks required evidence")
        elif not self.gate_reasons:
            raise ValueError("Non-promoted queue requires gate reasons")
        return self
