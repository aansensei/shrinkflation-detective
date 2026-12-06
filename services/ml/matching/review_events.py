"""Append-only review-event contract, validation, staleness checks, and JSON/JSONL I/O."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from services.ingestion.quantity_evidence import (
    DEFAULT_REGISTRY_PATH,
    QuantityEvidenceError,
    load_and_validate_registry,
)

ReviewDecision = Literal[
    "comparable_variant",
    "coexisting_package_size",
    "different_variant",
    "confirmed_successor",
    "unknown",
    "skip",
    "disagreement",
]

ReviewerRole = Literal["operator", "adjudicator", "agent_suggestion"]

ReviewProvenance = Literal[
    "local_operator_review",
    "independent_adjudication",
    "source_metadata_suggestion",
]

ReviewAuthority = Literal[
    "local_operator",
    "independent_adjudication",
    "agent_suggestion",
]

UNRESOLVED_DECISIONS: frozenset[str] = frozenset({"unknown", "skip", "disagreement"})
BINARY_TRUE_DECISIONS: frozenset[str] = frozenset(
    {"comparable_variant", "coexisting_package_size", "confirmed_successor"}
)
BINARY_FALSE_DECISIONS: frozenset[str] = frozenset({"different_variant"})

_ROLE_TO_PROVENANCE: dict[ReviewerRole, ReviewProvenance] = {
    "operator": "local_operator_review",
    "adjudicator": "independent_adjudication",
    "agent_suggestion": "source_metadata_suggestion",
}

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_EVENT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{1,119}$")
_EVIDENCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,79}$")
_OFF_URL_RE = re.compile(r"^https://world\.openfoodfacts\.org/product/([0-9]+)$")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


class ReviewEventError(ValueError):
    """Raised when a review event or log operation violates the contract."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _clean_safe_text(value: str, *, field_name: str, min_len: int, max_len: int) -> str:
    if _CONTROL_RE.search(value):
        raise ValueError(f"{field_name} contains forbidden control characters")
    cleaned = value.strip()
    if len(cleaned) < min_len:
        raise ValueError(f"{field_name} must be at least {min_len} characters")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_name} exceeds {max_len} characters")
    return cleaned


def decision_to_comparable(decision: ReviewDecision) -> bool | None:
    """Map a review decision to tri-state comparability; unresolved outcomes remain None."""
    if decision in UNRESOLVED_DECISIONS:
        return None
    return decision not in BINARY_FALSE_DECISIONS


def derive_review_authority(role: ReviewerRole, provenance: ReviewProvenance) -> ReviewAuthority:
    """Return the effective review authority for a validated role and provenance pair."""
    if role == "adjudicator" and provenance == "independent_adjudication":
        return "independent_adjudication"
    if role == "agent_suggestion" and provenance == "source_metadata_suggestion":
        return "agent_suggestion"
    if role == "operator" and provenance == "local_operator_review":
        return "local_operator"
    raise ValueError(f"Incompatible reviewer_role={role!r} and provenance={provenance!r}")


class ReviewEvent(BaseModel):
    """Versioned immutable review event bound to an artifact and source state hash."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    event_id: str = Field(min_length=2, max_length=120)
    pair_id: str = Field(min_length=3, max_length=64)
    left_product_id: int = Field(ge=1)
    right_product_id: int = Field(ge=1)
    source_artifact_id: str = Field(min_length=1, max_length=160)
    source_artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_links: tuple[str, str]
    decision: ReviewDecision
    reviewer_id: str = Field(min_length=1, max_length=120)
    reviewer_role: ReviewerRole
    rationale: str = Field(min_length=5, max_length=1000)
    recorded_at: datetime
    supersedes_event_id: str | None = None
    provenance: ReviewProvenance
    active_duration_ms: int | None = Field(default=None, ge=0, le=86_400_000)
    evidence_case_id: str | None = None
    evidence_confirmed: bool | None = None

    @field_validator("event_id")
    @classmethod
    def _validate_event_id(cls, value: str) -> str:
        if not _EVENT_ID_RE.fullmatch(value):
            raise ValueError("event_id must be 2 to 120 safe identifier characters")
        return value

    @field_validator("source_artifact_id")
    @classmethod
    def _validate_artifact_id(cls, value: str) -> str:
        return _clean_safe_text(value, field_name="source_artifact_id", min_len=1, max_len=160)

    @field_validator("reviewer_id")
    @classmethod
    def _validate_reviewer_id(cls, value: str) -> str:
        return _clean_safe_text(value, field_name="reviewer_id", min_len=1, max_len=120)

    @field_validator("rationale")
    @classmethod
    def _validate_rationale(cls, value: str) -> str:
        return _clean_safe_text(value, field_name="rationale", min_len=5, max_len=1000)

    @field_validator("source_links")
    @classmethod
    def _validate_source_links(cls, value: tuple[str, str]) -> tuple[str, str]:
        if len(value) != 2:
            raise ValueError("source_links must contain left and right Open Food Facts URLs")
        for url in value:
            if not _OFF_URL_RE.fullmatch(url):
                raise ValueError(
                    "Each source_link must match https://world.openfoodfacts.org/product/<code>"
                )
        return value

    @field_validator("recorded_at")
    @classmethod
    def _validate_recorded_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recorded_at must be timezone-aware ISO-8601")
        return value

    @model_validator(mode="after")
    def _validate_invariants(self) -> ReviewEvent:
        if self.left_product_id >= self.right_product_id:
            raise ValueError("ReviewEvent must enforce left_product_id < right_product_id")
        expected_pair_id = f"{self.left_product_id}::{self.right_product_id}"
        if self.pair_id != expected_pair_id:
            raise ValueError(f"pair_id must equal {expected_pair_id}")
        if self.supersedes_event_id is not None:
            if not _EVENT_ID_RE.fullmatch(self.supersedes_event_id):
                raise ValueError("supersedes_event_id must be a valid event_id")
            if self.supersedes_event_id == self.event_id:
                raise ValueError("Event cannot supersede itself")
        expected_prov = _ROLE_TO_PROVENANCE[self.reviewer_role]
        if self.provenance != expected_prov:
            raise ValueError(
                f"reviewer_role {self.reviewer_role!r} requires provenance {expected_prov!r}"
            )
        if self.decision == "confirmed_successor":
            if (
                not self.evidence_case_id
                or not _EVIDENCE_ID_RE.fullmatch(self.evidence_case_id)
                or self.evidence_confirmed is not True
            ):
                raise ValueError(
                    "confirmed_successor requires a valid evidence_case_id and "
                    "evidence_confirmed=True"
                )
        elif self.evidence_confirmed is True:
            raise ValueError("evidence_confirmed=True is valid only for confirmed_successor")
        return self

    @property
    def review_authority(self) -> ReviewAuthority:
        return derive_review_authority(self.reviewer_role, self.provenance)

    @property
    def is_comparable(self) -> bool | None:
        return decision_to_comparable(self.decision)

    @property
    def is_confirmed_successor(self) -> bool:
        return (
            self.decision == "confirmed_successor"
            and self.evidence_confirmed is True
            and self.evidence_case_id is not None
        )

    @property
    def source_codes(self) -> tuple[str, str]:
        left_match = _OFF_URL_RE.fullmatch(self.source_links[0])
        right_match = _OFF_URL_RE.fullmatch(self.source_links[1])
        assert left_match is not None and right_match is not None
        return (left_match.group(1), right_match.group(1))

    def canonical_payload(self) -> dict[str, Any]:
        """Return normalized JSON-compatible payload for idempotency comparison."""
        dumped = self.model_dump(mode="json")
        dumped["recorded_at"] = self.recorded_at.astimezone(UTC).isoformat()
        return dumped


def validate_event_source_codes(event: ReviewEvent, left_code: str, right_code: str) -> None:
    """Ensure event source_links match the left and right Open Food Facts product codes."""
    expected = (
        f"https://world.openfoodfacts.org/product/{left_code}",
        f"https://world.openfoodfacts.org/product/{right_code}",
    )
    if event.source_links != expected:
        raise ReviewEventError(
            "source_link_code_mismatch",
            f"Event source_links {event.source_links} do not match product codes {expected}",
        )


def validate_confirmed_successor_evidence(
    event: ReviewEvent,
    *,
    registry: dict[str, Any] | None = None,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> dict[str, Any] | None:
    """Validate a confirmed_successor decision against services.ingestion.quantity_evidence."""
    if event.decision != "confirmed_successor":
        return None
    if registry is None:
        try:
            loaded = load_and_validate_registry(registry_path)
        except QuantityEvidenceError as exc:
            raise ReviewEventError("evidence_registry_error", str(exc)) from exc
    else:
        loaded = registry

    if loaded.get("is_synthetic") is not False:
        raise ReviewEventError(
            "synthetic_evidence_rejected",
            "Synthetic quantity-evidence registries cannot confirm a successor",
        )

    cases = loaded.get("cases", [])
    matched = next((c for c in cases if c.get("id") == event.evidence_case_id), None)
    if matched is None:
        raise ReviewEventError(
            "missing_evidence_case",
            f"Unknown quantity-evidence case_id: {event.evidence_case_id!r}",
        )

    review_status = matched.get("review", {}).get("status")
    if review_status not in {"fresh_source_checked", "prior_manual_review"}:
        raise ReviewEventError(
            "unreviewed_evidence_case",
            f"Quantity-evidence case {event.evidence_case_id!r} has status {review_status!r}",
        )

    published_prec = matched.get("source", {}).get("published", {}).get("precision", "unknown")
    before_prec = matched.get("before", {}).get("observed_period", {}).get("precision", "unknown")
    after_prec = matched.get("after", {}).get("observed_period", {}).get("precision", "unknown")
    has_dated_period = before_prec != "unknown" and after_prec != "unknown"
    if published_prec == "unknown" and not has_dated_period:
        raise ReviewEventError(
            "undated_evidence_case",
            f"Quantity-evidence case {event.evidence_case_id!r} lacks dated transition evidence",
        )
    product = matched.get("product", {})
    barcode = product.get("barcode")
    expected_link = f"https://world.openfoodfacts.org/product/{barcode}"
    if (
        product.get("barcode_confirmed") is not True
        or not isinstance(barcode, str)
        or event.source_links != (expected_link, expected_link)
    ):
        raise ReviewEventError(
            "evidence_product_mismatch",
            "Dated case must verify the exact product code for both references; "
            "distinct-code successor mappings are not supported by this registry",
        )
    return matched


def check_event_staleness(
    event: ReviewEvent,
    *,
    current_artifact_sha256: str | None = None,
    current_state_sha256: str | None = None,
) -> tuple[bool, tuple[str, ...]]:
    """Compare an event's bound hashes against current artifact and source state hashes."""
    reasons: list[str] = []
    if current_artifact_sha256 is not None:
        if not _HEX64_RE.fullmatch(current_artifact_sha256):
            raise ReviewEventError("invalid_hash", "current_artifact_sha256 must be 64 hex chars")
        if event.source_artifact_sha256 != current_artifact_sha256:
            reasons.append("artifact_sha256_mismatch")
    if current_state_sha256 is not None:
        if not _HEX64_RE.fullmatch(current_state_sha256):
            raise ReviewEventError("invalid_hash", "current_state_sha256 must be 64 hex chars")
        if event.source_state_sha256 != current_state_sha256:
            reasons.append("state_sha256_mismatch")
    return (bool(reasons), tuple(reasons))


class ResolvedPairDecision(BaseModel):
    """Non-mutating view of the active decision and lineage for a single product pair."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pair_id: str
    active_event: ReviewEvent | None
    latest_agent_suggestion: ReviewEvent | None
    decision: ReviewDecision | None
    is_comparable: bool | None
    is_confirmed_successor: bool
    review_authority: ReviewAuthority | None
    has_independent_adjudication: bool
    distinct_local_reviewer_ids: tuple[str, ...]
    is_stale: bool
    stale_reasons: tuple[str, ...]
    correction_count: int = Field(ge=0)
    history_event_ids: tuple[str, ...]


class ReviewEventBundle(BaseModel):
    """Versioned JSON export and import wrapper for append-only review events."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    kind: Literal["matching_review_log"] = "matching_review_log"
    exported_at: datetime
    events: tuple[ReviewEvent, ...]

    @field_validator("exported_at")
    @classmethod
    def _validate_exported_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("exported_at must be timezone-aware ISO-8601")
        return value


class ReviewLog:
    """Append-only review-event log preserving immutable history and lineage."""

    def __init__(self) -> None:
        self._events: list[ReviewEvent] = []
        self._by_id: dict[str, ReviewEvent] = {}
        self._superseded_by: dict[str, str] = {}

    @property
    def events(self) -> tuple[ReviewEvent, ...]:
        return tuple(self._events)

    def _active_human_heads_for_pair(self, pair_id: str) -> list[ReviewEvent]:
        return [
            ev
            for ev in self._events
            if ev.pair_id == pair_id
            and ev.reviewer_role != "agent_suggestion"
            and ev.event_id not in self._superseded_by
        ]

    def _active_events_for_pair_role(self, pair_id: str, role: ReviewerRole) -> list[ReviewEvent]:
        return [
            ev
            for ev in self._events
            if ev.pair_id == pair_id
            and ev.reviewer_role == role
            and ev.event_id not in self._superseded_by
        ]

    def _validate_append_against_state(
        self,
        event: ReviewEvent,
        *,
        expected_artifact_sha256: str | None = None,
        expected_state_sha256: str | None = None,
        expected_codes: tuple[str, str] | None = None,
        validate_evidence: bool = True,
        evidence_registry: dict[str, Any] | None = None,
        registry_path: Path = DEFAULT_REGISTRY_PATH,
    ) -> Literal["appended", "idempotent_replay"]:
        existing = self._by_id.get(event.event_id)
        if existing is not None:
            if existing.canonical_payload() == event.canonical_payload():
                return "idempotent_replay"
            raise ReviewEventError(
                "duplicate_event_conflict",
                f"Conflicting payload for existing event_id {event.event_id!r}",
            )

        if expected_codes is not None:
            validate_event_source_codes(event, expected_codes[0], expected_codes[1])

        stale, stale_reasons = check_event_staleness(
            event,
            current_artifact_sha256=expected_artifact_sha256,
            current_state_sha256=expected_state_sha256,
        )
        if stale:
            raise ReviewEventError(
                "stale_source_hash",
                f"Event {event.event_id!r} rejected due to hash mismatch: {stale_reasons}",
            )

        if validate_evidence and event.decision == "confirmed_successor":
            validate_confirmed_successor_evidence(
                event,
                registry=evidence_registry,
                registry_path=registry_path,
            )

        if event.supersedes_event_id is not None:
            target = self._by_id.get(event.supersedes_event_id)
            if target is None:
                raise ReviewEventError(
                    "missing_supersedes_reference",
                    f"supersedes_event_id {event.supersedes_event_id!r} does not exist",
                )
            if target.pair_id != event.pair_id:
                raise ReviewEventError(
                    "supersedes_pair_mismatch",
                    f"supersedes_event_id {event.supersedes_event_id!r} belongs to "
                    f"{target.pair_id}, not {event.pair_id}",
                )
            if event.supersedes_event_id in self._superseded_by:
                raise ReviewEventError(
                    "forked_supersedes_conflict",
                    f"Event {event.supersedes_event_id!r} is already superseded by "
                    f"{self._superseded_by[event.supersedes_event_id]!r}",
                )
            if (
                event.reviewer_role == "agent_suggestion"
                and target.reviewer_role != "agent_suggestion"
            ):
                raise ReviewEventError(
                    "agent_cannot_supersede_human",
                    "An agent_suggestion event cannot supersede a human review event",
                )
        else:
            same_role_active = self._active_events_for_pair_role(
                event.pair_id, event.reviewer_role
            )
            if same_role_active:
                raise ReviewEventError(
                    "conflicting_correction_without_supersedes",
                    f"Active {event.reviewer_role} event {same_role_active[-1].event_id!r} "
                    f"exists for {event.pair_id}; corrections must set supersedes_event_id",
                )
            if event.reviewer_role != "agent_suggestion":
                other_human_active = self._active_human_heads_for_pair(event.pair_id)
                if any(other.decision != event.decision for other in other_human_active):
                    raise ReviewEventError(
                        "conflicting_correction_without_supersedes",
                        f"Active human event {other_human_active[-1].event_id!r} has a "
                        f"different decision for {event.pair_id}; set supersedes_event_id",
                    )

        return "appended"

    def append(
        self,
        event: ReviewEvent,
        *,
        expected_artifact_sha256: str | None = None,
        expected_state_sha256: str | None = None,
        expected_codes: tuple[str, str] | None = None,
        validate_evidence: bool = True,
        evidence_registry: dict[str, Any] | None = None,
        registry_path: Path = DEFAULT_REGISTRY_PATH,
    ) -> Literal["appended", "idempotent_replay"]:
        """Validate and append one immutable event, or return idempotent_replay if identical."""
        outcome = self._validate_append_against_state(
            event,
            expected_artifact_sha256=expected_artifact_sha256,
            expected_state_sha256=expected_state_sha256,
            expected_codes=expected_codes,
            validate_evidence=validate_evidence,
            evidence_registry=evidence_registry,
            registry_path=registry_path,
        )
        if outcome == "idempotent_replay":
            return outcome
        self._events.append(event)
        self._by_id[event.event_id] = event
        if event.supersedes_event_id is not None:
            self._superseded_by[event.supersedes_event_id] = event.event_id
        return "appended"

    def import_events(
        self,
        events: Iterable[ReviewEvent],
        *,
        expected_artifact_sha256: str | None = None,
        expected_state_sha256: str | None = None,
        validate_evidence: bool = True,
        evidence_registry: dict[str, Any] | None = None,
        registry_path: Path = DEFAULT_REGISTRY_PATH,
    ) -> tuple[int, int]:
        """Atomically validate and import a sequence of events (appended_count, replayed_count)."""
        staged = ReviewLog()
        for existing in self._events:
            staged.append(existing, validate_evidence=False)

        appended = 0
        replayed = 0
        for ev in events:
            outcome = staged.append(
                ev,
                expected_artifact_sha256=expected_artifact_sha256,
                expected_state_sha256=expected_state_sha256,
                validate_evidence=validate_evidence,
                evidence_registry=evidence_registry,
                registry_path=registry_path,
            )
            if outcome == "appended":
                appended += 1
            else:
                replayed += 1

        self._events = staged._events
        self._by_id = staged._by_id
        self._superseded_by = staged._superseded_by
        return appended, replayed

    def resolve_pair(
        self,
        pair_id: str,
        *,
        current_artifact_sha256: str | None = None,
        current_state_sha256: str | None = None,
    ) -> ResolvedPairDecision:
        """Resolve current decision state for one pair without mutating past events."""
        pair_events = [ev for ev in self._events if ev.pair_id == pair_id]
        human_active = self._active_human_heads_for_pair(pair_id)
        # Prefer independent adjudication over local operator when both exist cleanly.
        adjudicators = [
            ev for ev in human_active if ev.review_authority == "independent_adjudication"
        ]
        active_event = (
            adjudicators[-1]
            if adjudicators
            else (human_active[-1] if human_active else None)
        )

        agent_active = self._active_events_for_pair_role(pair_id, "agent_suggestion")
        latest_agent = agent_active[-1] if agent_active else None

        local_reviewers = tuple(
            sorted(
                {
                    ev.reviewer_id
                    for ev in pair_events
                    if ev.review_authority == "local_operator"
                }
            )
        )
        correction_count = sum(1 for ev in pair_events if ev.supersedes_event_id is not None)

        if active_event is None:
            return ResolvedPairDecision(
                pair_id=pair_id,
                active_event=None,
                latest_agent_suggestion=latest_agent,
                decision=None,
                is_comparable=None,
                is_confirmed_successor=False,
                review_authority=None,
                has_independent_adjudication=False,
                distinct_local_reviewer_ids=local_reviewers,
                is_stale=False,
                stale_reasons=(),
                correction_count=correction_count,
                history_event_ids=tuple(ev.event_id for ev in pair_events),
            )

        stale, stale_reasons = check_event_staleness(
            active_event,
            current_artifact_sha256=current_artifact_sha256,
            current_state_sha256=current_state_sha256,
        )
        return ResolvedPairDecision(
            pair_id=pair_id,
            active_event=active_event,
            latest_agent_suggestion=latest_agent,
            decision=active_event.decision,
            is_comparable=active_event.is_comparable,
            is_confirmed_successor=active_event.is_confirmed_successor,
            review_authority=active_event.review_authority,
            has_independent_adjudication=(
                active_event.review_authority == "independent_adjudication"
            ),
            distinct_local_reviewer_ids=local_reviewers,
            is_stale=stale,
            stale_reasons=stale_reasons,
            correction_count=correction_count,
            history_event_ids=tuple(ev.event_id for ev in pair_events),
        )

    def resolve_all(
        self,
        *,
        current_artifact_sha256: str | None = None,
        current_state_sha256: str | None = None,
    ) -> dict[str, ResolvedPairDecision]:
        """Resolve current decision state for every pair present in the log."""
        pair_ids = sorted({ev.pair_id for ev in self._events})
        return {
            pid: self.resolve_pair(
                pid,
                current_artifact_sha256=current_artifact_sha256,
                current_state_sha256=current_state_sha256,
            )
            for pid in pair_ids
        }

    def summarize(
        self,
        *,
        current_artifact_sha256: str | None = None,
        current_state_sha256: str | None = None,
    ) -> dict[str, object]:
        """Summarize counts while preserving unknown, skip, disagreement, and authority limits."""
        resolved = self.resolve_all(
            current_artifact_sha256=current_artifact_sha256,
            current_state_sha256=current_state_sha256,
        )
        active_human = [r for r in resolved.values() if r.active_event is not None]
        timed = [ev.active_duration_ms for ev in self._events if ev.active_duration_ms is not None]
        return {
            "total_events": len(self._events),
            "unique_pairs": len(resolved),
            "human_reviewed_pairs": len(active_human),
            "stale_pairs": sum(1 for r in active_human if r.is_stale),
            "comparable_true_pairs": sum(
                1 for r in active_human if not r.is_stale and r.is_comparable is True
            ),
            "comparable_false_pairs": sum(
                1 for r in active_human if not r.is_stale and r.is_comparable is False
            ),
            "unknown_pairs": sum(1 for r in active_human if r.decision == "unknown"),
            "skip_pairs": sum(1 for r in active_human if r.decision == "skip"),
            "disagreement_pairs": sum(1 for r in active_human if r.decision == "disagreement"),
            "confirmed_successor_pairs": sum(
                1 for r in active_human if not r.is_stale and r.is_confirmed_successor
            ),
            "local_operator_pairs": sum(
                1 for r in active_human if r.review_authority == "local_operator"
            ),
            "independent_adjudicated_pairs": sum(
                1 for r in active_human if r.review_authority == "independent_adjudication"
            ),
            "agent_suggestion_events": sum(
                1 for ev in self._events if ev.reviewer_role == "agent_suggestion"
            ),
            "correction_events": sum(
                1 for ev in self._events if ev.supersedes_event_id is not None
            ),
            "timed_events": len(timed),
            "total_active_duration_ms": sum(timed),
        }


def load_review_log_jsonl(
    path: Path,
    *,
    expected_artifact_sha256: str | None = None,
    expected_state_sha256: str | None = None,
    validate_evidence: bool = True,
    evidence_registry: dict[str, Any] | None = None,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> ReviewLog:
    """Load and validate an append-only review-event JSONL file."""
    log = ReviewLog()
    events: list[ReviewEvent] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            try:
                events.append(ReviewEvent.model_validate_json(stripped))
            except Exception as exc:
                raise ReviewEventError(
                    "malformed_import",
                    f"Malformed review event at line {line_no}: {exc}",
                ) from exc
    log.import_events(
        events,
        expected_artifact_sha256=expected_artifact_sha256,
        expected_state_sha256=expected_state_sha256,
        validate_evidence=validate_evidence,
        evidence_registry=evidence_registry,
        registry_path=registry_path,
    )
    return log


def save_review_log_jsonl(path: Path, log: ReviewLog) -> None:
    """Atomically write append-only review events in recorded order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "".join(ev.model_dump_json() + "\n" for ev in log.events)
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


def export_review_bundle_json(log: ReviewLog, *, exported_at: datetime | None = None) -> str:
    """Serialize a versioned JSON review-event bundle."""
    ts = exported_at.astimezone(UTC) if exported_at is not None else datetime.now(UTC)
    bundle = ReviewEventBundle(exported_at=ts, events=log.events)
    return bundle.model_dump_json(indent=2) + "\n"


def import_review_bundle_json(
    raw_json: str,
    *,
    target_log: ReviewLog | None = None,
    expected_artifact_sha256: str | None = None,
    expected_state_sha256: str | None = None,
    validate_evidence: bool = True,
    evidence_registry: dict[str, Any] | None = None,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> tuple[ReviewLog, int, int]:
    """Validate and merge a versioned JSON review-event bundle into target_log."""
    try:
        parsed = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise ReviewEventError("malformed_import", f"Invalid JSON bundle: {exc}") from exc
    try:
        bundle = ReviewEventBundle.model_validate(parsed)
    except Exception as exc:
        raise ReviewEventError("malformed_import", f"Invalid review bundle schema: {exc}") from exc

    log = target_log if target_log is not None else ReviewLog()
    appended, replayed = log.import_events(
        bundle.events,
        expected_artifact_sha256=expected_artifact_sha256,
        expected_state_sha256=expected_state_sha256,
        validate_evidence=validate_evidence,
        evidence_registry=evidence_registry,
        registry_path=registry_path,
    )
    return log, appended, replayed


def is_sequence_all_human_adjudicated(events: Sequence[ReviewEvent]) -> bool:
    """Return True only when every active human event carries independent adjudication."""
    human = [ev for ev in events if ev.reviewer_role != "agent_suggestion"]
    return bool(human) and all(
        ev.review_authority == "independent_adjudication" for ev in human
    )
