"""Read-only ML readiness assessment rejects corrupt inputs and blocks training on NO GO."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

import services.ml.train as train_module
from services.ml.readiness import (
    ReadinessOperationalError,
    ReadinessReport,
    assess_readiness,
    compare_readiness_reports,
    main,
)

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
SNAPSHOT_SHA = "a" * 64


@pytest.mark.parametrize("field", ["output_path", "report_path", "series_output_path"])
def test_report_cannot_overwrite_source_state(tmp_path, field):
    state = tmp_path / "state.sqlite3"
    state.write_bytes(b"preserve the original database")
    before = state.read_bytes()
    with pytest.raises(ReadinessOperationalError, match="must differ"):
        assess_readiness(state, **{field: state})
    assert state.read_bytes() == before


def test_report_outputs_cannot_overwrite_each_other(tmp_path):
    target = tmp_path / "report.json"
    with pytest.raises(ReadinessOperationalError, match="must differ"):
        assess_readiness(tmp_path / "state.sqlite3", output_path=target, report_path=target)
    assert not target.exists()


def _create_state_db(
    path: Path,
    records: list[dict[str, object]],
    *,
    corrupt_payload: str | None = None,
) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(
            """
            CREATE TABLE current_records (
                kind TEXT NOT NULL,
                record_key TEXT NOT NULL,
                fact_hash TEXT NOT NULL,
                payload TEXT NOT NULL,
                snapshot TEXT NOT NULL,
                active INTEGER NOT NULL,
                PRIMARY KEY (kind, record_key)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE source_snapshots (
                kind TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                metadata TEXT NOT NULL,
                PRIMARY KEY (kind, sha256)
            )
            """
        )
        conn.execute(
            "INSERT INTO source_snapshots (kind, sha256, metadata) VALUES (?, ?, ?)",
            ("prices", SNAPSHOT_SHA, json.dumps({"downloaded_at": NOW.isoformat()})),
        )
        insert_sql = (
            "INSERT INTO current_records "
            "(kind, record_key, fact_hash, payload, snapshot, active) "
            "VALUES (?, ?, ?, ?, ?, 1)"
        )
        for index, record in enumerate(records, start=1):
            conn.execute(
                insert_sql,
                ("prices", str(index), f"hash-{index}", json.dumps(record), SNAPSHOT_SHA),
            )
        if corrupt_payload is not None:
            conn.execute(
                insert_sql,
                ("prices", "999", "hash-999", corrupt_payload, SNAPSHOT_SHA),
            )
        conn.commit()
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _sample_records() -> list[dict[str, object]]:
    start = date(2026, 11, 1)
    return [
        {
            "id": 1,
            "type": "PRODUCT",
            "product_code": "0123456789012",
            "location_id": 10,
            "price": "3.25",
            "price_per": "KILOGRAM",
            "currency": "USD",
            "date": start.isoformat(),
        },
        {
            "id": 2,
            "type": "PRODUCT",
            "product_code": "0123456789012",
            "location_id": 10,
            "price": "3.45",
            "price_per": "KILOGRAM",
            "currency": "USD",
            "date": (start + timedelta(days=14)).isoformat(),
        },
    ]


def test_insufficient_real_data_returns_zero_exit_not_ready_without_training(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    state_path = tmp_path / "state.sqlite3"
    digest = _create_state_db(state_path, _sample_records())
    output_path = tmp_path / "silver" / "readiness.json"
    report_path = tmp_path / "silver" / "readiness.md"
    series_path = tmp_path / "silver" / "readiness-series.csv"

    def fail_if_called(*args: object, **kwargs: object) -> object:
        raise AssertionError("train_quantile_lightgbm must not be called when gates fail")

    monkeypatch.setattr(train_module, "train_quantile_lightgbm", fail_if_called)

    exit_code = main(
        [
            "--state",
            str(state_path),
            "--output",
            str(output_path),
            "--report",
            str(report_path),
            "--series-output",
            str(series_path),
            "--as-of",
            NOW.isoformat(),
        ]
    )
    assert exit_code == 0

    stdout_payload = json.loads(capsys.readouterr().out)
    file_payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert stdout_payload == file_payload

    parsed = ReadinessReport.model_validate(file_payload)
    assert parsed.status == "not_ready"
    assert parsed.decision == "NO GO"
    assert parsed.training_allowed is False
    assert parsed.is_synthetic is False
    assert parsed.state_sha256 == digest
    assert parsed.as_of == NOW
    assert parsed.eligibility.input_rows == 2
    assert parsed.eligibility.eligible_barcode_rows == 2
    assert parsed.eligibility.series == 1
    assert parsed.eligibility.exact_14_day_pairs == 1
    assert parsed.eligibility.complete_normalized_45_day_windows == 0
    assert parsed.reasons == (
        "no_complete_normalized_45_day_window",
        "no_130_day_screening_streak",
        "historical_revision_availability_unverified",
    )
    assert not any(key in file_payload for key in ("loss", "pinball", "coverage"))
    assert "NO GO" in report_path.read_text(encoding="utf-8")
    assert "0123456789012" in series_path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "setup_mode",
    [
        "missing",
        "directory",
        "empty_file",
        "corrupt_bytes",
        "missing_tables",
        "bad_json",
        "non_obj_json",
    ],
)
def test_missing_or_corrupt_state_is_operational_failure_and_writes_no_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], setup_mode: str
) -> None:
    state_path = tmp_path / "state.sqlite3"
    output_path = tmp_path / "silver" / "readiness.json"
    report_path = tmp_path / "silver" / "readiness.md"
    series_path = tmp_path / "silver" / "readiness-series.csv"

    if setup_mode == "missing":
        pass
    elif setup_mode == "directory":
        state_path.mkdir()
    elif setup_mode == "empty_file":
        state_path.write_bytes(b"")
    elif setup_mode == "corrupt_bytes":
        state_path.write_bytes(b"not a sqlite database at all")
    elif setup_mode == "missing_tables":
        with closing(sqlite3.connect(state_path)) as conn:
            conn.execute("CREATE TABLE unrelated (id INTEGER PRIMARY KEY)")
            conn.commit()
    elif setup_mode == "bad_json":
        _create_state_db(state_path, _sample_records(), corrupt_payload="{bad json")
    elif setup_mode == "non_obj_json":
        _create_state_db(state_path, _sample_records(), corrupt_payload="[1, 2, 3]")

    exit_code = main(
        [
            "--state",
            str(state_path),
            "--output",
            str(output_path),
            "--report",
            str(report_path),
            "--series-output",
            str(series_path),
            "--as-of",
            NOW.isoformat(),
        ]
    )
    assert exit_code == 1
    assert "Operational readiness failure" in capsys.readouterr().err
    assert not output_path.exists()
    assert not report_path.exists()
    assert not series_path.exists()


def test_repeat_runs_are_read_only_repeatable_and_overwrite_stale_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    state_path = tmp_path / "state.sqlite3"
    digest = _create_state_db(state_path, _sample_records())
    os.chmod(state_path, 0o444)
    output_path = tmp_path / "silver" / "readiness.json"
    report_path = tmp_path / "silver" / "readiness.md"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text('{"status": "ready", "decision": "GO"}\n', encoding="utf-8")

    try:
        first = assess_readiness(
            state_path,
            as_of=NOW,
            output_path=output_path,
            report_path=report_path,
        )
        second = assess_readiness(
            state_path,
            as_of=NOW + timedelta(hours=1),
            output_path=output_path,
            report_path=report_path,
        )
    finally:
        os.chmod(state_path, 0o666)

    assert first.state_sha256 == second.state_sha256 == digest
    assert first.eligibility == second.eligibility
    assert second.status == "not_ready" and second.decision == "NO GO"
    assert datetime.fromisoformat(
        json.loads(output_path.read_text(encoding="utf-8"))["as_of"]
    ) == NOW + timedelta(hours=1)
    assert not (tmp_path / "state.sqlite3-wal").exists()
    assert not (tmp_path / "state.sqlite3-shm").exists()
    assert not (tmp_path / "mlruns").exists()
    assert not (tmp_path / "data" / "synthetic" / "model-preview").exists()


def test_readiness_report_contract_rejects_inconsistent_go_or_not_ready_states() -> None:
    base = {
        "as_of": NOW,
        "source_state_path": "state.sqlite3",
        "state_sha256": "b" * 64,
        "status": "not_ready",
        "decision": "NO GO",
        "training_allowed": False,
        "reasons": ("no_complete_normalized_45_day_window",),
        "eligibility": {
            "input_rows": 0,
            "eligible_barcode_rows": 0,
            "series": 0,
            "observed_series_dates": 0,
            "conflicting_series_dates": 0,
            "unambiguous_series_dates": 0,
            "first_price_date": None,
            "last_price_date": None,
            "snapshot_availability_days": 0,
            "series_with_14_day_span": 0,
            "exact_14_day_pairs": 0,
            "series_with_exact_14_day_pair": 0,
            "complete_45_day_windows": 0,
            "complete_normalized_45_day_windows": 0,
            "series_with_complete_45_day_window": 0,
            "series_with_130_day_run": 0,
            "series_at_least_dates": {"2": 0, "14": 0, "30": 0, "60": 0, "90": 0},
        },
        "summary": {
            "date_counts": {"min": None, "median": None, "p90": None, "max": None},
            "gaps_days": {"min": None, "median": None, "p90": None, "max": None},
            "longest_daily_run": {"min": None, "median": None, "p90": None, "max": None},
        },
    }
    assert ReadinessReport.model_validate(base).training_allowed is False
    with pytest.raises(ValueError, match="not_ready"):
        ReadinessReport.model_validate({**base, "status": "ready"})
    with pytest.raises(ValueError, match="not_ready"):
        ReadinessReport.model_validate({**base, "training_allowed": True})
    with pytest.raises(ValueError, match="not_ready"):
        ReadinessReport.model_validate(
            {**base, "decision": "GO", "status": "ready", "training_allowed": True}
        )
    with pytest.raises(ReadinessOperationalError, match="timezone-aware"):
        assess_readiness(Path("missing.sqlite3"), as_of=datetime(2026, 12, 5))


def test_cli_script_runs_without_heavy_ml_imports(tmp_path: Path) -> None:
    state_path = tmp_path / "state.sqlite3"
    _create_state_db(state_path, _sample_records())
    output_path = tmp_path / "readiness.json"
    report_path = tmp_path / "readiness.md"
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "assess_readiness.py"

    probe = (
        "import runpy, sys; "
        f"sys.argv = [{str(script_path)!r}, '--state', {str(state_path)!r}, "
        f"'--output', {str(output_path)!r}, '--report', {str(report_path)!r}, "
        f"'--as-of', {NOW.isoformat()!r}]; "
        "code = 0\n"
        "try:\n"
        "    runpy.run_path(sys.argv[0], run_name='__main__')\n"
        "except SystemExit as exc:\n"
        "    code = int(exc.code or 0)\n"
        "heavy = sorted(m for m in ('lightgbm', 'optuna', 'mlflow', 'evidently', "
        "'pyarrow', 'services.ml.train') if m in sys.modules)\n"
        "assert code == 0 and not heavy, (code, heavy)\n"
    )
    completed = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(output_path.read_text(encoding="utf-8"))["decision"] == "NO GO"


def test_readiness_comparison_tracks_deltas_and_remaining_gates(tmp_path: Path) -> None:
    prev_state = tmp_path / "prev_state.sqlite3"
    curr_state = tmp_path / "curr_state.sqlite3"
    base_records = _sample_records()
    _create_state_db(prev_state, base_records[:1])
    _create_state_db(curr_state, base_records)

    prev_json = tmp_path / "prev.json"
    prev_report = assess_readiness(prev_state, as_of=NOW - timedelta(days=1), output_path=prev_json)

    curr_json = tmp_path / "curr.json"
    curr_md = tmp_path / "curr.md"
    comp_json = tmp_path / "comparison.json"
    curr_report = assess_readiness(
        curr_state,
        as_of=NOW,
        output_path=curr_json,
        report_path=curr_md,
        previous_report_path=prev_json,
        comparison_output_path=comp_json,
    )

    comparison = compare_readiness_reports(curr_report, prev_report)
    assert comparison["state_changed"] is True
    assert comparison["metric_deltas"]["input_rows"]["delta"] == len(base_records) - 1
    assert comparison["remaining_gates"]["complete_normalized_45_day_windows_needed"] == 1
    assert comparison["remaining_gates"]["series_with_130_day_run_needed"] == 1
    written_comp = json.loads(comp_json.read_text(encoding="utf-8"))
    assert written_comp["metric_deltas"]["input_rows"]["current"] == len(base_records)
    assert "## Comparison with previous readiness report" in curr_md.read_text(encoding="utf-8")

    with pytest.raises(ReadinessOperationalError, match="requires previous_report_path"):
        assess_readiness(curr_state, comparison_output_path=tmp_path / "bad_comp.json")
