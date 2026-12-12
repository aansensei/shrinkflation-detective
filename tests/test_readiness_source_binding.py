"""Readiness reports must refer to the exact restored collection state."""

from __future__ import annotations

import json

import pytest

import services.ml.readiness as readiness
from services.ingestion.workflow_gates import main as workflow_gate_main
from tests.test_readiness import NOW, _create_state_db, _sample_records


def test_expected_digest_accepts_exact_state_and_keeps_no_go_as_a_completed_audit(tmp_path):
    state = tmp_path / "state.sqlite3"
    digest = _create_state_db(state, _sample_records())
    output = tmp_path / "readiness.json"
    result = readiness.assess_readiness(
        state, as_of=NOW, expected_state_sha256=digest, output_path=output
    )
    assert result.state_sha256 == digest
    assert result.decision == "NO GO"
    assert not result.training_allowed
    assert json.loads(output.read_text())["state_sha256"] == digest
    assert readiness._validate_and_digest_state(state) == digest


@pytest.mark.parametrize("expected", ["b" * 64, "short", "A" * 64, "g" * 64, ""])
def test_bad_state_binding_fails_before_audit_or_output(tmp_path, monkeypatch, expected):
    state = tmp_path / "state.sqlite3"
    _create_state_db(state, _sample_records())
    output = tmp_path / "readiness.json"
    report = tmp_path / "readiness.md"
    series = tmp_path / "series.csv"

    def reject_audit(*args):
        pytest.fail("A mismatched or invalid digest must fail before reading observations")

    monkeypatch.setattr(readiness, "_run_audit", reject_audit)
    with pytest.raises(readiness.ReadinessOperationalError, match="[Ss]tate.*[Dd]igest"):
        readiness.assess_readiness(
            state,
            expected_state_sha256=expected,
            output_path=output,
            report_path=report,
            series_output_path=series,
        )
    assert not output.exists() and not report.exists() and not series.exists()


def test_cli_checks_restored_state_digest_and_preserves_existing_report(tmp_path, capsys):
    state = tmp_path / "state.sqlite3"
    digest = _create_state_db(state, _sample_records())
    output = tmp_path / "readiness.json"
    report = tmp_path / "readiness.md"
    args = [
        "--state",
        str(state),
        "--output",
        str(output),
        "--report",
        str(report),
        "--as-of",
        NOW.isoformat(),
        "--expected-state-sha256",
        digest,
    ]
    assert readiness.main(args) == 0
    assert json.loads(capsys.readouterr().out)["state_sha256"] == digest
    original = output.read_bytes(), report.read_bytes()
    args[-1] = "f" * 64
    assert readiness.main(args) == 1
    assert "digest" in capsys.readouterr().err
    assert (output.read_bytes(), report.read_bytes()) == original


def test_collection_cli_rejects_successful_but_wrong_trigger_run(tmp_path, monkeypatch, capsys):
    run = tmp_path / "run.json"
    artifacts = tmp_path / "artifacts.json"
    run.write_text(
        json.dumps(
            {
                "id": 100,
                "name": "Daily Open Data Collection",
                "head_branch": "main",
                "head_repository": {"full_name": "example/project"},
                "status": "completed",
                "conclusion": "success",
                "event": "schedule",
                "head_sha": "a" * 40,
            }
        )
    )
    artifacts.write_text(
        json.dumps(
            {
                "artifacts": [
                    {
                        "id": 200,
                        "name": "open-prices-state",
                        "expired": False,
                        "digest": "sha256:" + "b" * 64,
                    }
                ]
            }
        )
    )
    args = [
        "workflow_gates",
        "--purpose",
        "publication",
        "--repository",
        "example/project",
        "--run-file",
        str(run),
        "--artifacts-file",
        str(artifacts),
        "--requested-run-id",
        "101",
    ]
    monkeypatch.setattr("sys.argv", args)
    with pytest.raises(ValueError, match="101.*not found"):
        workflow_gate_main()
    assert not capsys.readouterr().out
    args[-1] = "100"
    monkeypatch.setattr("sys.argv", args)
    assert workflow_gate_main() == 0
    selected = json.loads(capsys.readouterr().out)
    assert selected["run_id"] == "100" and selected["artifact_id"] == "200"
