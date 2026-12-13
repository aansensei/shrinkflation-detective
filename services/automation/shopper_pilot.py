"""Validate private formative shopper pilot CSVs and summarize denominators safely."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

PILOT_CSV_COLUMNS: tuple[str, ...] = (
    "session_id",
    "task_id",
    "attempt",
    "locale",
    "viewport",
    "source_commit",
    "completed",
    "answer_correct",
    "help_required",
    "active_seconds",
    "coverage_limit_understood",
    "notes",
)
VALID_TASK_IDS = frozenset({"T1", "T2", "T3"})
VALID_LOCALES = frozenset({"en", "vi"})
_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_TRUE_TOKENS = frozenset({"true", "yes", "1"})
_FALSE_TOKENS = frozenset({"false", "no", "0"})
_FORBIDDEN_OUTPUT_ROOTS = ("apps/web", "services", "docs", ".github")


class PilotAttemptRow(BaseModel):
    """Single validated attempt row from a private shopper pilot CSV."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    session_id: str = Field(min_length=1)
    task_id: Literal["T1", "T2", "T3"]
    attempt: int = Field(ge=1)
    locale: Literal["en", "vi"]
    viewport: str = Field(min_length=1)
    source_commit: str = Field(pattern=r"^[0-9a-fA-F]{7,40}$")
    completed: bool | None = None
    answer_correct: bool | None = None
    help_required: bool | None = None
    active_seconds: float | None = Field(default=None, ge=0.0)
    coverage_limit_understood: bool | None = None


def _parse_optional_bool(raw: str, field_name: str, row_num: int) -> bool | None:
    cleaned = raw.strip().lower()
    if cleaned == "":
        return None
    if cleaned in _TRUE_TOKENS:
        return True
    if cleaned in _FALSE_TOKENS:
        return False
    raise ValueError(f"Invalid boolean for {field_name} at CSV row {row_num}: {raw!r}")


def _parse_optional_seconds(raw: str, row_num: int) -> float | None:
    cleaned = raw.strip()
    if cleaned == "":
        return None
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid active_seconds at CSV row {row_num}: {raw!r}") from exc
    if not math.isfinite(value) or value < 0.0:
        raise ValueError(f"active_seconds must be finite and non-negative at row {row_num}")
    return value


def _parse_positive_attempt(raw: str, row_num: int) -> int:
    cleaned = raw.strip()
    if not cleaned or not cleaned.isdigit():
        raise ValueError(f"attempt must be a positive integer at CSV row {row_num}: {raw!r}")
    attempt = int(cleaned)
    if attempt < 1:
        raise ValueError(f"attempt must be >= 1 at CSV row {row_num}")
    return attempt


def load_pilot_attempts(csv_path: Path) -> list[PilotAttemptRow]:
    """Read and validate private pilot attempts while preserving blanks as unmeasured."""
    if not csv_path.is_file():
        raise FileNotFoundError(f"Pilot CSV not found: {csv_path}")
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or tuple(reader.fieldnames) != PILOT_CSV_COLUMNS:
            raise ValueError("Pilot CSV header does not match SHOPPER_PILOT.md columns")
        raw_rows = list(reader)

    if any(None in row or any(val is None for val in row.values()) for row in raw_rows):
        raise ValueError("Malformed shopper pilot CSV row width")

    parsed: list[PilotAttemptRow] = []
    seen_keys: set[tuple[str, str, int]] = set()
    for idx, row in enumerate(raw_rows, start=2):
        session_id = row["session_id"].strip()
        if not session_id:
            raise ValueError(f"Blank session_id at CSV row {idx}")
        task_id = row["task_id"].strip()
        if task_id not in VALID_TASK_IDS:
            raise ValueError(f"Invalid task_id at CSV row {idx}: {task_id!r}")
        attempt = _parse_positive_attempt(row["attempt"], idx)
        dedup_key = (session_id, task_id, attempt)
        if dedup_key in seen_keys:
            raise ValueError(f"Duplicate shopper pilot row for {dedup_key}")
        seen_keys.add(dedup_key)

        locale = row["locale"].strip().lower()
        if locale not in VALID_LOCALES:
            raise ValueError(f"Invalid locale at CSV row {idx}: {row['locale']!r}")
        viewport = row["viewport"].strip()
        if not viewport:
            raise ValueError(f"Blank viewport at CSV row {idx}")
        commit = row["source_commit"].strip()
        if _COMMIT_RE.fullmatch(commit) is None:
            raise ValueError(f"Invalid source_commit at CSV row {idx}: {commit!r}")

        completed = _parse_optional_bool(row["completed"], "completed", idx)
        answer_correct = _parse_optional_bool(row["answer_correct"], "answer_correct", idx)
        help_required = _parse_optional_bool(row["help_required"], "help_required", idx)
        coverage_understood = _parse_optional_bool(
            row["coverage_limit_understood"], "coverage_limit_understood", idx
        )
        active_seconds = _parse_optional_seconds(row["active_seconds"], idx)
        if completed is False and answer_correct is True:
            raise ValueError(f"Uncompleted attempt cannot be answer_correct=True at row {idx}")

        parsed.append(
            PilotAttemptRow(
                session_id=session_id,
                task_id=task_id,  # type: ignore[arg-type]
                attempt=attempt,
                locale=locale,  # type: ignore[arg-type]
                viewport=viewport,
                source_commit=commit.lower(),
                completed=completed,
                answer_correct=answer_correct,
                help_required=help_required,
                active_seconds=active_seconds,
                coverage_limit_understood=coverage_understood,
            )
        )
    return parsed


def _summarize_bucket(rows: list[PilotAttemptRow]) -> dict[str, Any]:
    attempted = len(rows)
    completed_measured = sum(1 for r in rows if r.completed is not None)
    completed_true = sum(1 for r in rows if r.completed is True)
    answer_measured = sum(1 for r in rows if r.answer_correct is not None)
    answer_true = sum(1 for r in rows if r.answer_correct is True)
    help_measured = sum(1 for r in rows if r.help_required is not None)
    help_true = sum(1 for r in rows if r.help_required is True)

    unassisted_denom = sum(
        1
        for r in rows
        if r.completed is not None and r.answer_correct is not None and r.help_required is not None
    )
    unassisted_correct = sum(
        1
        for r in rows
        if r.completed is True and r.answer_correct is True and r.help_required is False
    )
    assisted_denom = sum(
        1 for r in rows if r.completed is not None and r.help_required is not None
    )
    assisted_completions = sum(
        1 for r in rows if r.completed is True and r.help_required is True
    )
    assisted_correct = sum(
        1
        for r in rows
        if r.completed is True and r.answer_correct is True and r.help_required is True
    )
    unresolved = sum(
        1
        for r in rows
        if r.completed is False or r.completed is None or r.answer_correct is None
    )
    cov_denom = sum(1 for r in rows if r.coverage_limit_understood is not None)
    cov_true = sum(1 for r in rows if r.coverage_limit_understood is True)

    timings = [r.active_seconds for r in rows if r.active_seconds is not None]
    timing_denom = len(timings)

    return {
        "attempted_rows": attempted,
        "completed_measured": completed_measured,
        "completed_true": completed_true,
        "completion_rate": (
            round(completed_true / completed_measured, 4) if completed_measured > 0 else None
        ),
        "answer_correct_measured": answer_measured,
        "answer_correct_true": answer_true,
        "help_measured": help_measured,
        "help_required_true": help_true,
        "unassisted_denominator": unassisted_denom,
        "unassisted_correct": unassisted_correct,
        "unassisted_correct_rate": (
            round(unassisted_correct / unassisted_denom, 4) if unassisted_denom > 0 else None
        ),
        "assisted_denominator": assisted_denom,
        "assisted_completions": assisted_completions,
        "assisted_correct": assisted_correct,
        "unresolved_or_unmeasured": unresolved,
        "coverage_understood_measured": cov_denom,
        "coverage_understood_true": cov_true,
        "coverage_understood_rate": (
            round(cov_true / cov_denom, 4) if cov_denom > 0 else None
        ),
        "timing_denominator": timing_denom,
        "median_active_seconds": round(statistics.median(timings), 3) if timing_denom > 0 else None,
        "mean_active_seconds": round(statistics.mean(timings), 3) if timing_denom > 0 else None,
    }


def summarize_pilot_attempts(rows: list[PilotAttemptRow]) -> dict[str, Any]:
    """Summarize validated pilot attempts without emitting private notes or session IDs."""
    first_attempts = [r for r in rows if r.attempt == 1]
    retries = [r for r in rows if r.attempt >= 2]
    return {
        "schema_version": 1,
        "status": "summarized" if rows else "no_sessions",
        "is_formative_pilot": True,
        "is_generalizable_rate": False,
        "distinct_sessions": len({r.session_id for r in rows}),
        "total_rows": len(rows),
        "first_attempt_rows": len(first_attempts),
        "retry_rows": len(retries),
        "first_attempts": _summarize_bucket(first_attempts),
        "retries": _summarize_bucket(retries),
        "by_task": {
            task_id: {
                "first_attempts": _summarize_bucket(
                    [r for r in first_attempts if r.task_id == task_id]
                ),
                "retries": _summarize_bucket([r for r in retries if r.task_id == task_id]),
            }
            for task_id in ("T1", "T2", "T3")
        },
        "by_locale": {
            loc: {
                "first_attempts": _summarize_bucket([r for r in first_attempts if r.locale == loc]),
                "retries": _summarize_bucket([r for r in retries if r.locale == loc]),
            }
            for loc in ("en", "vi")
        },
    }


def _assert_private_output_path(path: Path) -> None:
    resolved = path.resolve()
    repo_root = Path(__file__).resolve().parents[2]
    for rel in _FORBIDDEN_OUTPUT_ROOTS:
        forbidden = (repo_root / rel).resolve()
        if resolved.is_relative_to(forbidden):
            raise ValueError(
                f"Private shopper pilot reports cannot be written inside tracked path: {rel}"
            )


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


def run_pilot_summary(csv_path: Path, *, output_path: Path | None = None) -> dict[str, Any]:
    """Validate private pilot CSV and optionally write an isolated private JSON report."""
    if output_path is not None:
        _assert_private_output_path(output_path)
    rows = load_pilot_attempts(csv_path)
    report = summarize_pilot_attempts(rows)
    if output_path is not None:
        _write_text_atomic(output_path, json.dumps(report, indent=2) + "\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    report = run_pilot_summary(args.csv, output_path=args.output)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
