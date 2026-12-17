"""Regression tests for private shopper pilot CSV validation and denominator honesty."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from services.automation.shopper_pilot import (
    PILOT_CSV_COLUMNS,
    load_pilot_attempts,
    main,
    run_pilot_summary,
    summarize_pilot_attempts,
    write_pilot_session_sheet,
)


def _write_csv(path: Path, rows: list[dict[str, str]]) -> Path:
    lines = [",".join(PILOT_CSV_COLUMNS)]
    for row in rows:
        lines.append(",".join(row.get(col, "") for col in PILOT_CSV_COLUMNS))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _sample_row(**overrides: str) -> dict[str, str]:
    base = {
        "session_id": "fictional-p01",
        "task_id": "T1",
        "attempt": "1",
        "locale": "vi",
        "viewport": "402x874",
        "source_commit": "81e3df9",
        "completed": "true",
        "answer_correct": "true",
        "help_required": "false",
        "active_seconds": "42.5",
        "coverage_limit_understood": "true",
        "notes": "Private participant note must never leak to summary",
    }
    base.update(overrides)
    return base


def test_empty_csv_reports_no_sessions_and_none_rates(tmp_path: Path) -> None:
    csv_path = _write_csv(tmp_path / "empty.csv", [])
    report = run_pilot_summary(csv_path, output_path=tmp_path / "summary.json")
    assert report["status"] == "no_sessions"
    assert report["total_rows"] == 0
    assert report["distinct_sessions"] == 0
    assert report["first_attempts"]["completion_rate"] is None
    assert report["first_attempts"]["unassisted_correct_rate"] is None
    assert report["first_attempts"]["coverage_understood_rate"] is None
    assert report["first_attempts"]["median_active_seconds"] is None
    assert report["by_task"]["T1"]["first_attempts"]["attempted_rows"] == 0


def test_blank_cells_remain_unmeasured_and_separates_first_retry_and_assisted(
    tmp_path: Path,
) -> None:
    csv_path = _write_csv(
        tmp_path / "pilot.csv",
        [
            _sample_row(
                session_id="fict-01",
                task_id="T1",
                attempt="1",
                completed="true",
                answer_correct="true",
                help_required="false",
                active_seconds="30",
                coverage_limit_understood="true",
            ),
            # Blank answer_correct, coverage_limit_understood, and active_seconds stay None.
            _sample_row(
                session_id="fict-02",
                task_id="T1",
                attempt="1",
                locale="en",
                completed="true",
                answer_correct="",
                help_required="true",
                active_seconds="",
                coverage_limit_understood="",
            ),
            # Assisted completion on T2 attempt 1.
            _sample_row(
                session_id="fict-01",
                task_id="T2",
                attempt="1",
                completed="true",
                answer_correct="true",
                help_required="true",
                active_seconds="80",
                coverage_limit_understood="false",
            ),
            # Retry on T2 attempt 2 is separated from first_attempts.
            _sample_row(
                session_id="fict-01",
                task_id="T2",
                attempt="2",
                completed="true",
                answer_correct="true",
                help_required="false",
                active_seconds="25",
                coverage_limit_understood="true",
            ),
        ],
    )
    rows = load_pilot_attempts(csv_path)
    assert rows[1].answer_correct is None
    assert rows[1].active_seconds is None
    assert rows[1].coverage_limit_understood is None

    report = summarize_pilot_attempts(rows)
    serialized = json.dumps(report)
    assert "Private participant note" not in serialized
    assert "fict-01" not in serialized
    assert "fict-02" not in serialized

    assert report["distinct_sessions"] == 2
    assert report["first_attempt_rows"] == 3
    assert report["retry_rows"] == 1

    first = report["first_attempts"]
    assert first["completed_measured"] == 3
    assert first["completed_true"] == 3
    assert first["completion_rate"] == 1.0
    assert first["unassisted_denominator"] == 2
    assert first["unassisted_correct"] == 1
    assert first["unassisted_correct_rate"] == 0.5
    assert first["assisted_completions"] == 2
    assert first["assisted_correct"] == 1
    assert first["unresolved_or_unmeasured"] == 1
    assert first["coverage_understood_measured"] == 2
    assert first["coverage_understood_true"] == 1
    assert first["coverage_understood_rate"] == 0.5
    assert first["timing_denominator"] == 2
    assert first["median_active_seconds"] == 55.0

    retries = report["retries"]
    assert retries["attempted_rows"] == 1
    assert retries["unassisted_correct"] == 1
    assert retries["timing_denominator"] == 1
    assert retries["median_active_seconds"] == 25.0


@pytest.mark.parametrize(
    "bad_override",
    [
        {"task_id": "T4"},
        {"attempt": "0"},
        {"attempt": "-1"},
        {"attempt": "first"},
        {"locale": "fr"},
        {"source_commit": "not-a-sha"},
        {"completed": "maybe"},
        {"completed": "false", "answer_correct": "true"},
        {"active_seconds": "-5"},
        {"active_seconds": "nan"},
        {"session_id": ""},
    ],
)
def test_invalid_rows_rejected(tmp_path: Path, bad_override: dict[str, str]) -> None:
    csv_path = _write_csv(tmp_path / "bad.csv", [_sample_row(**bad_override)])
    with pytest.raises(ValueError):
        load_pilot_attempts(csv_path)


def test_duplicate_attempt_and_public_output_path_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dup_csv = _write_csv(
        tmp_path / "dup.csv",
        [_sample_row(), _sample_row(notes="duplicate row")],
    )
    with pytest.raises(ValueError, match="Duplicate"):
        load_pilot_attempts(dup_csv)

    good_csv = _write_csv(tmp_path / "good.csv", [_sample_row()])
    forbidden_out = Path("apps/web/public/data/shopper_pilot_summary.json")
    with pytest.raises(ValueError, match="tracked path"):
        run_pilot_summary(good_csv, output_path=forbidden_out)
    assert not forbidden_out.exists()

    out_path = tmp_path / "private_report.json"
    monkeypatch.setattr(
        "sys.argv", ["shopper_pilot", "--csv", str(good_csv), "--output", str(out_path)]
    )
    assert main() == 0
    written = json.loads(out_path.read_text(encoding="utf-8"))
    assert written["status"] == "summarized"
    assert written["total_rows"] == 1


def test_init_pilot_csv_creates_unmeasured_rows_and_refuses_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    template_csv = tmp_path / "session_kit.csv"
    monkeypatch.setattr(
        "sys.argv",
        [
            "shopper_pilot",
            "--init-csv",
            str(template_csv),
            "--sessions",
            "fict-p01,fict-p02",
            "--locale",
            "vi",
            "--viewport",
            "402x874",
            "--source-commit",
            "dc25942",
        ],
    )
    assert main() == 0
    init_out = json.loads(capsys.readouterr().out)
    assert init_out["status"] == "initialized"
    assert init_out["rows"] == 6

    summary = run_pilot_summary(template_csv)
    assert summary["distinct_sessions"] == 2
    assert summary["first_attempt_rows"] == 6
    assert summary["first_attempts"]["completed_measured"] == 0
    assert summary["first_attempts"]["completion_rate"] is None
    assert summary["first_attempts"]["unassisted_correct_rate"] is None

    with pytest.raises(ValueError, match="Refusing to overwrite"):
        write_pilot_session_sheet(template_csv, source_commit="dc25942")
    with pytest.raises(ValueError, match="tracked path"):
        write_pilot_session_sheet(Path("docs/private_pilot.csv"), source_commit="dc25942")


def test_shopper_cli_fixture_init_and_summary(tmp_path: Path, monkeypatch, capsys) -> None:
    import csv
    import sys

    sheet = tmp_path / "fixture-shopper-sessions.csv"
    summary = tmp_path / "fixture-shopper-summary.json"
    monkeypatch.setattr(sys, "argv", [
        "shopper_pilot", "--init-csv", str(sheet), "--sessions", "fixture-01,fixture-02",
        "--locale", "vi", "--viewport", "402x874", "--source-commit", "abcdef0",
    ])
    assert main() == 0
    capsys.readouterr()
    with sheet.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 6
    assert all(row["completed"] == "" for row in rows)
    for row in rows:
        row.update(completed="false", answer_correct="false", help_required="false",
                   notes="Fictional fixture only")
    with sheet.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=PILOT_CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    monkeypatch.setattr(sys, "argv", [
        "shopper_pilot", "--csv", str(sheet), "--output", str(summary),
    ])
    assert main() == 0
    capsys.readouterr()
    report = json.loads(summary.read_text("utf-8"))
    assert report["distinct_sessions"] == 2
    assert report["first_attempt_rows"] == 6
    assert report["first_attempts"]["timing_denominator"] == 0
    assert not report["is_generalizable_rate"]
    assert "fixture-01" not in summary.read_text("utf-8")
