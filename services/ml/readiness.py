"""Bounded, read-only ML training readiness assessment over local Open Prices state."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import sys
from collections.abc import Sequence
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from services.ingestion.open_prices_silver import iter_silver_observations
from services.ml.forecast_feasibility import SERIES_FIELDS, audit_observations, render_report
from services.ml.macro_bridge.interface import ensure_utc

DEFAULT_STATE_PATH = Path("data/open_prices/state.sqlite3")
DEFAULT_OUTPUT_PATH = Path("data/open_prices/silver/readiness.json")
DEFAULT_REPORT_PATH = Path("data/open_prices/silver/readiness.md")
REQUIRED_STATE_TABLES = frozenset({"current_records", "source_snapshots"})


class ReadinessOperationalError(RuntimeError):
    """Raised when the state archive is missing, unreadable, or structurally corrupt."""


class NumericSummary(BaseModel):
    """Summary statistics computed from observed counts without synthetic imputation."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    min: int | float | None
    median: int | float | None
    p90: int | float | None
    max: int | float | None


class EligibilityCounts(BaseModel):
    """Observed eligibility and temporal window counts from the read-only archive."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    input_rows: int = Field(ge=0)
    eligible_barcode_rows: int = Field(ge=0)
    series: int = Field(ge=0)
    observed_series_dates: int = Field(ge=0)
    conflicting_series_dates: int = Field(ge=0)
    unambiguous_series_dates: int = Field(ge=0)
    first_price_date: str | None
    last_price_date: str | None
    snapshot_availability_days: int = Field(ge=0)
    series_with_14_day_span: int = Field(ge=0)
    exact_14_day_pairs: int = Field(ge=0)
    series_with_exact_14_day_pair: int = Field(ge=0)
    complete_45_day_windows: int = Field(ge=0)
    complete_normalized_45_day_windows: int = Field(ge=0)
    series_with_complete_45_day_window: int = Field(ge=0)
    series_with_130_day_run: int = Field(ge=0)
    series_at_least_dates: dict[str, int]


class FeasibilitySummary(BaseModel):
    """Distribution summaries paired with the readiness gate decision."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    date_counts: NumericSummary
    gaps_days: NumericSummary
    longest_daily_run: NumericSummary


class CollectionCoverage(BaseModel):
    """Retained price-snapshot clocks do not reconstruct record-level revision availability."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    retained_price_snapshots: int = Field(ge=0)
    retained_snapshot_days: int = Field(ge=0)
    active_price_snapshots: int = Field(ge=0)
    invalid_snapshot_metadata: int = Field(ge=0)
    future_price_snapshots: int = Field(ge=0)
    first_retained_download_at: datetime | None
    last_retained_download_at: datetime | None


class ReadinessReport(BaseModel):
    """Structured readiness contract for CI gating without fake model metrics."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    as_of: datetime
    source_state_path: str
    state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    is_synthetic: Literal[False] = False
    status: Literal["ready", "not_ready"]
    decision: Literal["GO", "NO GO"]
    training_allowed: bool
    reasons: tuple[str, ...]
    eligibility: EligibilityCounts
    summary: FeasibilitySummary
    collection: CollectionCoverage | None = None

    @model_validator(mode="after")
    def validate_gate_consistency(self) -> ReadinessReport:
        if self.decision == "GO" and not self.reasons:
            if self.status != "ready" or not self.training_allowed:
                raise ValueError("GO decision with no block reasons must mark status ready")
        elif self.status != "not_ready" or self.training_allowed:
            raise ValueError(
                "Blocked or NO GO gate must mark status not_ready and disallow training"
            )
        return self


def _write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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


def _validate_and_digest_state(state_path: Path) -> str:
    if not state_path.exists() or not state_path.is_file():
        raise ReadinessOperationalError(f"State database not found: {state_path}")
    try:
        with state_path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        with closing(
            sqlite3.connect(state_path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as connection:
            tables = {
                row[0]
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
    except (OSError, sqlite3.DatabaseError) as exc:
        raise ReadinessOperationalError(f"State database is unreadable or corrupt: {exc}") from exc
    missing = sorted(REQUIRED_STATE_TABLES - tables)
    if missing:
        raise ReadinessOperationalError(
            "State database missing required tables: " + ", ".join(missing)
        )
    return digest


def _run_audit(
    state_path: Path, cutoff: datetime, series_output_path: Path | None
) -> dict[str, Any]:
    if series_output_path is None:
        return audit_observations(iter_silver_observations(state_path, cutoff))
    series_output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w", dir=series_output_path.parent, delete=False, encoding="utf-8", newline=""
        ) as handle:
            temporary = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=SERIES_FIELDS)
            writer.writeheader()
            result = audit_observations(
                iter_silver_observations(state_path, cutoff), write_series=writer.writerow
            )
        temporary.replace(series_output_path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return result


def _collection_snapshot_coverage(state_path: Path, cutoff: datetime) -> CollectionCoverage:
    """Count valid retained price metadata separately from the latest projection pointers."""
    clocks: list[datetime] = []
    snapshots: set[str] = set()
    invalid = future = 0
    with closing(
        sqlite3.connect(state_path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as connection:
        connection.execute("BEGIN")
        for snapshot, raw in connection.execute(
            "SELECT sha256,metadata FROM source_snapshots WHERE kind='prices'"
        ):
            try:
                clock = ensure_utc(datetime.fromisoformat(json.loads(raw)["downloaded_at"]))
            except (KeyError, TypeError, ValueError):
                invalid += 1
                continue
            if clock > cutoff:
                future += 1
                continue
            snapshots.add(snapshot)
            clocks.append(clock)
        active = {
            row[0]
            for row in connection.execute(
                "SELECT DISTINCT snapshot FROM current_records WHERE kind='prices' AND active=1"
            )
        }
    return CollectionCoverage(
        retained_price_snapshots=len(snapshots),
        retained_snapshot_days=len({clock.date() for clock in clocks}),
        active_price_snapshots=len(active & snapshots),
        invalid_snapshot_metadata=invalid,
        future_price_snapshots=future,
        first_retained_download_at=min(clocks) if clocks else None,
        last_retained_download_at=max(clocks) if clocks else None,
    )


def assess_readiness(
    state_path: Path = DEFAULT_STATE_PATH,
    *,
    as_of: datetime | None = None,
    output_path: Path | None = None,
    report_path: Path | None = None,
    series_output_path: Path | None = None,
    expected_state_sha256: str | None = None,
) -> ReadinessReport:
    """Assess real-data training feasibility in read-only mode without invoking training."""
    outputs = [
        path.resolve()
        for path in (output_path, report_path, series_output_path)
        if path is not None
    ]
    if state_path.resolve() in outputs or len(set(outputs)) != len(outputs):
        raise ReadinessOperationalError(
            "Report outputs must differ from source state and each other"
        )
    if expected_state_sha256 is not None and not re.fullmatch(
        r"[0-9a-f]{64}", expected_state_sha256
    ):
        raise ReadinessOperationalError("Expected state digest must be a lowercase SHA-256")
    try:
        cutoff = ensure_utc(as_of if as_of is not None else datetime.now(UTC))
    except ValueError as exc:
        raise ReadinessOperationalError(f"Invalid audit clock: {exc}") from exc

    digest = _validate_and_digest_state(state_path)
    if expected_state_sha256 is not None and digest != expected_state_sha256:
        raise ReadinessOperationalError("State digest differs from the restored collection state")
    try:
        result = _run_audit(state_path, cutoff, series_output_path)
        collection = _collection_snapshot_coverage(state_path, cutoff)
    except (
        sqlite3.DatabaseError,
        OSError,
        json.JSONDecodeError,
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
        ValidationError,
    ) as exc:
        raise ReadinessOperationalError(
            f"Failed to read state observations cleanly: {exc}"
        ) from exc

    gate = result["real_training_gate"]
    decision: Literal["GO", "NO GO"] = "GO" if gate["decision"] == "GO" else "NO GO"
    reasons = tuple(str(reason) for reason in gate["reasons"])
    training_allowed = decision == "GO" and not reasons
    status: Literal["ready", "not_ready"] = "ready" if training_allowed else "not_ready"

    report = ReadinessReport(
        as_of=cutoff,
        source_state_path=state_path.as_posix(),
        state_sha256=digest,
        status=status,
        decision=decision,
        training_allowed=training_allowed,
        reasons=reasons,
        eligibility=EligibilityCounts(
            input_rows=result["input_rows"],
            eligible_barcode_rows=result["eligible_barcode_rows"],
            series=result["series"],
            observed_series_dates=result["observed_series_dates"],
            conflicting_series_dates=result["conflicting_series_dates"],
            unambiguous_series_dates=result["unambiguous_series_dates"],
            first_price_date=result["first_price_date"],
            last_price_date=result["last_price_date"],
            snapshot_availability_days=result["snapshot_availability_days"],
            series_with_14_day_span=result["series_with_14_day_span"],
            exact_14_day_pairs=result["exact_14_day_pairs"],
            series_with_exact_14_day_pair=result["series_with_exact_14_day_pair"],
            complete_45_day_windows=result["complete_45_day_windows"],
            complete_normalized_45_day_windows=gate["complete_normalized_windows"],
            series_with_complete_45_day_window=result["series_with_complete_45_day_window"],
            series_with_130_day_run=result["series_with_130_day_run"],
            series_at_least_dates=result["series_at_least_dates"],
        ),
        summary=FeasibilitySummary(
            date_counts=NumericSummary(**result["date_counts"]),
            gaps_days=NumericSummary(**result["gaps_days"]),
            longest_daily_run=NumericSummary(**result["longest_daily_run"]),
        ),
        collection=collection,
    )

    if report_path is not None:
        collection_lines = [
            "",
            "## Retained collection snapshots",
            "",
            "| Metric | Computed value |",
            "| --- | --- |",
            f"| Retained price snapshots by cutoff | {collection.retained_price_snapshots} |",
            f"| Retained price snapshot dates | {collection.retained_snapshot_days} |",
            f"| Active price snapshot pointers by cutoff | {collection.active_price_snapshots} |",
            f"| Invalid retained metadata | {collection.invalid_snapshot_metadata} |",
            f"| Future price snapshots excluded | {collection.future_price_snapshots} |",
        ]
        for label, clock in (
            ("First retained download", collection.first_retained_download_at),
            ("Last retained download", collection.last_retained_download_at),
        ):
            collection_lines.append(
                f"| {label} | {clock.isoformat() if clock else 'unavailable'} |"
            )
        collection_lines.extend(
            [
                "",
                "These are retained snapshot metadata, not a record-level revision history.",
                "The latest import updates current projection pointers even for unchanged facts.",
                "Identical-digest re-downloads do not create another retained timestamp.",
                "These counts do not verify historical availability or unlock model training.",
                "",
            ]
        )
        _write_text_atomic(
            report_path, render_report(result, cutoff, digest) + "\n".join(collection_lines)
        )
    if output_path is not None:
        payload = json.dumps(report.model_dump(mode="json"), allow_nan=False, indent=2) + "\n"
        _write_text_atomic(output_path, payload)
    return report


def _parse_as_of(raw: str) -> datetime:
    try:
        return ensure_utc(datetime.fromisoformat(raw))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Expected timezone-aware ISO-8601 timestamp: {exc}"
        ) from exc


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point returning 0 on completed audit and 1 on operational failure."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--series-output", type=Path, default=None)
    parser.add_argument("--as-of", type=_parse_as_of, default=None)
    parser.add_argument("--expected-state-sha256", default=None)
    args = parser.parse_args(argv)

    try:
        report = assess_readiness(
            args.state,
            as_of=args.as_of,
            output_path=args.output,
            report_path=args.report,
            series_output_path=args.series_output,
            expected_state_sha256=args.expected_state_sha256,
        )
    except ReadinessOperationalError as exc:
        print(f"Operational readiness failure: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(report.model_dump(mode="json"), allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
