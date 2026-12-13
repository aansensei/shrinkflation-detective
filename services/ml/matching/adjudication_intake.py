"""Blinded independent-adjudication sheet export and validated bundle intake."""

from __future__ import annotations

import csv
import hashlib
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import get_args

from services.ingestion.quantity_evidence import DEFAULT_REGISTRY_PATH
from services.ml.macro_bridge.interface import ensure_utc
from services.ml.matching.cohort import _write_text_atomic
from services.ml.matching.review_events import (
    ReviewDecision,
    ReviewEvent,
    ReviewEventBundle,
    ReviewEventError,
    ReviewLog,
    validate_event_source_codes,
)
from services.ml.matching.review_study import (
    FORBIDDEN_PACK_KEYS,
    BlindReviewItem,
    BlindReviewPack,
    ReviewStudyError,
    load_blind_review_pack,
)

ADJUDICATION_SHEET_COLUMNS: tuple[str, ...] = (
    "assignment_item_id",
    "presentation_order",
    "pair_id",
    "left_product_id",
    "left_code",
    "left_name",
    "left_brand",
    "left_quantity",
    "left_source_url",
    "right_product_id",
    "right_code",
    "right_name",
    "right_brand",
    "right_quantity",
    "right_source_url",
    "decision",
    "rationale",
    "adjudicator_id",
    "evidence_case_id",
    "evidence_confirmed",
    "recorded_at",
    "active_duration_ms",
)

_VALID_DECISIONS = frozenset(get_args(ReviewDecision))
_TRUE_TOKENS = frozenset({"true", "yes", "1"})
_FALSE_TOKENS = frozenset({"false", "no", "0"})
_FORBIDDEN_OUTPUT_ROOTS = ("apps/web", "services", "docs", ".github", "scripts", "tests", "e2e")
_MAX_EVENT_ACTIVE_MS = 1_800_000


def _assert_private_path(path: Path) -> None:
    resolved = path.resolve()
    repo_root = Path(__file__).resolve().parents[3]
    for rel in _FORBIDDEN_OUTPUT_ROOTS:
        forbidden = (repo_root / rel).resolve()
        if resolved.is_relative_to(forbidden):
            raise ReviewStudyError(
                "forbidden_tracked_output_path",
                f"Adjudication sheets and bundles cannot be written under tracked path: {rel}",
            )


def _item_immutable_fields(item: BlindReviewItem) -> dict[str, str]:
    return {
        "assignment_item_id": item.assignment_item_id,
        "presentation_order": str(item.presentation_order),
        "pair_id": item.pair_id,
        "left_product_id": str(item.left.product_id),
        "left_code": item.left.code,
        "left_name": item.left.name,
        "left_brand": item.left.brand or "",
        "left_quantity": item.left.quantity or "",
        "left_source_url": item.left.source_url,
        "right_product_id": str(item.right.product_id),
        "right_code": item.right.code,
        "right_name": item.right.name,
        "right_brand": item.right.brand or "",
        "right_quantity": item.right.quantity or "",
        "right_source_url": item.right.source_url,
    }


def export_adjudication_sheet(
    *,
    pack_path: Path,
    out_path: Path,
) -> int:
    """Export a blinded CSV worksheet purely from BlindReviewPack without evaluator keys."""
    _assert_private_path(out_path)
    if out_path.exists():
        raise ReviewStudyError(
            "existing_adjudication_sheet",
            f"Refusing to overwrite existing adjudication sheet {out_path}",
        )
    pack: BlindReviewPack = load_blind_review_pack(pack_path)
    items = sorted(pack.items, key=lambda it: it.presentation_order)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w", dir=out_path.parent, delete=False, encoding="utf-8", newline=""
        ) as handle:
            temporary = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=ADJUDICATION_SHEET_COLUMNS)
            writer.writeheader()
            for item in items:
                row = _item_immutable_fields(item)
                row.update(
                    {
                        "decision": "",
                        "rationale": "",
                        "adjudicator_id": "",
                        "evidence_case_id": "",
                        "evidence_confirmed": "",
                        "recorded_at": "",
                        "active_duration_ms": "",
                    }
                )
                writer.writerow(row)
        temporary.replace(out_path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return len(items)


def _parse_optional_bool(raw: str, *, field_name: str, row_num: int) -> bool | None:
    cleaned = raw.strip().lower()
    if cleaned == "":
        return None
    if cleaned in _TRUE_TOKENS:
        return True
    if cleaned in _FALSE_TOKENS:
        return False
    raise ReviewStudyError(
        "invalid_adjudication_sheet_value",
        f"Invalid boolean for {field_name} at CSV row {row_num}: {raw!r}",
    )


def _parse_optional_int(raw: str, *, field_name: str, row_num: int) -> int | None:
    cleaned = raw.strip()
    if cleaned == "":
        return None
    if not re.fullmatch(r"[0-9]+", cleaned):
        raise ReviewStudyError(
            "invalid_adjudication_sheet_value",
            f"{field_name} must be a non-negative integer at CSV row {row_num}: {raw!r}",
        )
    value = int(cleaned)
    if value > _MAX_EVENT_ACTIVE_MS:
        raise ReviewStudyError(
            "implausible_active_duration",
            f"{field_name} exceeds {_MAX_EVENT_ACTIVE_MS} ms at CSV row {row_num}",
        )
    return value


def _build_event_id(study_id: str, item: BlindReviewItem, adjudicator_id: str, row_sha: str) -> str:
    raw_base = f"adj-{study_id}-{item.assignment_item_id}-{adjudicator_id}"
    base = re.sub(r"[^A-Za-z0-9_.:-]+", "-", raw_base)
    digest = hashlib.sha256(row_sha.encode("utf-8")).hexdigest()[:8]
    return f"{base[:95]}-{digest}"


def import_adjudication_sheet(
    *,
    pack_path: Path,
    sheet_path: Path,
    out_path: Path | None = None,
    allow_partial: bool = False,
    as_of: datetime | None = None,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
) -> ReviewEventBundle:
    """Validate an independent adjudicator CSV against BlindReviewPack into a ReviewEventBundle."""
    if not sheet_path.is_file():
        raise ReviewStudyError(
            "missing_adjudication_sheet", f"Adjudication sheet not found: {sheet_path}"
        )
    if out_path is not None:
        _assert_private_path(out_path)

    pack = load_blind_review_pack(pack_path)
    with sheet_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames
        if fieldnames is None:
            raise ReviewStudyError(
                "invalid_adjudication_sheet_schema", "Adjudication CSV is missing header row"
            )
        leaked = [col for col in fieldnames if col.strip().casefold() in FORBIDDEN_PACK_KEYS]
        if leaked:
            raise ReviewStudyError(
                "blind_leakage_detected",
                f"Adjudication sheet contains forbidden unblinded columns: {leaked}",
            )
        if tuple(fieldnames) != ADJUDICATION_SHEET_COLUMNS:
            raise ReviewStudyError(
                "invalid_adjudication_sheet_schema",
                "Adjudication sheet columns do not match expected schema",
            )
        raw_rows = list(reader)

    if any(None in row or any(val is None for val in row.values()) for row in raw_rows):
        raise ReviewStudyError(
            "invalid_adjudication_sheet_schema", "Malformed CSV row width in adjudication sheet"
        )

    pack_by_pair = {item.pair_id: item for item in pack.items}
    seen_pairs: set[str] = set()
    now_utc = ensure_utc(as_of) if as_of is not None else datetime.now(UTC)

    events: list[ReviewEvent] = []
    for row_num, row in enumerate(raw_rows, start=2):
        pair_id = row["pair_id"].strip()
        if pair_id not in pack_by_pair:
            raise ReviewStudyError(
                "unknown_adjudication_pair",
                f"CSV row {row_num} pair_id {pair_id!r} does not belong to pack",
            )
        if pair_id in seen_pairs:
            raise ReviewStudyError(
                "duplicate_adjudication_pair",
                f"Duplicate pair_id {pair_id!r} at CSV row {row_num}",
            )
        seen_pairs.add(pair_id)

        item = pack_by_pair[pair_id]
        expected_fields = _item_immutable_fields(item)
        for col, expected_val in expected_fields.items():
            if row[col] != expected_val:
                raise ReviewStudyError(
                    "tampered_adjudication_metadata",
                    f"Immutable column {col!r} disagrees with pack for {pair_id} at row {row_num}",
                )

        decision_raw = row["decision"].strip()
        if decision_raw == "":
            if not allow_partial:
                raise ReviewStudyError(
                    "incomplete_adjudication_sheet",
                    f"Missing decision for {pair_id} at CSV row {row_num}",
                )
            continue
        if decision_raw not in _VALID_DECISIONS:
            raise ReviewStudyError(
                "invalid_adjudication_decision",
                f"Unsupported decision {decision_raw!r} at CSV row {row_num}",
            )

        rationale = row["rationale"].strip()
        adjudicator_id = row["adjudicator_id"].strip()
        if not adjudicator_id:
            raise ReviewStudyError(
                "missing_adjudicator_id", f"adjudicator_id is required at CSV row {row_num}"
            )
        recorded_raw = row["recorded_at"].strip()
        if not recorded_raw:
            raise ReviewStudyError(
                "missing_recorded_at", f"recorded_at UTC timestamp is required at CSV row {row_num}"
            )
        try:
            recorded_at = ensure_utc(datetime.fromisoformat(recorded_raw))
        except ValueError as exc:
            raise ReviewStudyError(
                "invalid_recorded_at",
                f"Invalid recorded_at {recorded_raw!r} at CSV row {row_num}: {exc}",
            ) from exc
        if recorded_at < pack.created_at:
            raise ReviewStudyError(
                "chronology_violation",
                f"Adjudication timestamp at row {row_num} precedes pack creation",
            )
        if recorded_at > now_utc:
            raise ReviewStudyError(
                "future_timestamp",
                f"Adjudication timestamp at row {row_num} lies in the future",
            )

        evidence_case_id = row["evidence_case_id"].strip() or None
        evidence_confirmed = _parse_optional_bool(
            row["evidence_confirmed"], field_name="evidence_confirmed", row_num=row_num
        )
        active_duration_ms = _parse_optional_int(
            row["active_duration_ms"], field_name="active_duration_ms", row_num=row_num
        )

        event_seed = f"{pair_id}|{decision_raw}|{adjudicator_id}|{recorded_at.isoformat()}"
        event_id = _build_event_id(pack.study_id, item, adjudicator_id, event_seed)

        try:
            event = ReviewEvent(
                event_id=event_id,
                pair_id=item.pair_id,
                left_product_id=item.left.product_id,
                right_product_id=item.right.product_id,
                source_artifact_id=pack.study_id,
                source_artifact_sha256=pack.pack_content_sha256,
                source_state_sha256=pack.source_state_sha256,
                source_links=(item.left.source_url, item.right.source_url),
                decision=decision_raw,  # type: ignore[arg-type]
                reviewer_id=adjudicator_id,
                reviewer_role="adjudicator",
                rationale=rationale,
                recorded_at=recorded_at,
                provenance="independent_adjudication",
                active_duration_ms=active_duration_ms,
                evidence_case_id=evidence_case_id,
                evidence_confirmed=evidence_confirmed,
            )
            validate_event_source_codes(event, item.left.code, item.right.code)
        except ReviewEventError as exc:
            raise ReviewStudyError(exc.code, str(exc)) from exc
        except Exception as exc:
            raise ReviewStudyError(
                "invalid_adjudication_event",
                f"Invalid adjudication row {row_num} ({pair_id}): {exc}",
            ) from exc
        events.append(event)

    if not allow_partial and seen_pairs != set(pack_by_pair):
        raise ReviewStudyError(
            "incomplete_adjudication_sheet",
            "Adjudication sheet does not cover every pair in the blind review pack",
        )
    if not events:
        raise ReviewStudyError(
            "empty_adjudication_sheet", "Adjudication sheet contains zero completed decisions"
        )

    log = ReviewLog()
    try:
        log.import_events(
            events,
            expected_artifact_sha256=pack.pack_content_sha256,
            expected_state_sha256=pack.source_state_sha256,
            validate_evidence=True,
            registry_path=registry_path,
        )
    except ReviewEventError as exc:
        raise ReviewStudyError(exc.code, str(exc)) from exc

    max_recorded = max(ev.recorded_at for ev in log.events)
    exported_at = max(now_utc, max_recorded)
    if exported_at > now_utc:
        raise ReviewStudyError("future_timestamp", "exported_at cannot exceed as_of")

    bundle = ReviewEventBundle(exported_at=exported_at, events=tuple(log.events))
    if out_path is not None:
        _write_text_atomic(out_path, bundle.model_dump_json(indent=2) + "\n")
    return bundle


__all__: Sequence[str] = (
    "ADJUDICATION_SHEET_COLUMNS",
    "export_adjudication_sheet",
    "import_adjudication_sheet",
)
