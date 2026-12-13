"""Deterministic integration tests for streaming stack validation and live fail-closed gates."""

from __future__ import annotations

import json

import pytest

from services.streaming.validate_stack import (
    StreamingValidationError,
    main,
    validate_live_stack,
    validate_offline_contracts,
)


def test_offline_contract_validator_verifies_replay_repair_backlog_and_conflicts(
    capsys: pytest.CaptureFixture[str],
) -> None:
    report = validate_offline_contracts()
    assert report["mode"] == "offline_contracts"
    assert report["live_services_verified"] is False
    assert report["batch_equivalence_verified"] is True
    assert report["sink_repair_verified"] is True
    assert report["late_event_preserved_scd2"] is True
    assert report["identity_conflict_dlq_verified"] is True
    assert report["valid_fixture_writes"] > 0
    assert "invalid_contract" in report["dlq_reasons_observed"]
    assert "unparseable_size" in report["dlq_reasons_observed"]
    assert "synthetic_disabled" in report["dlq_reasons_observed"]

    assert main(["--mode", "contracts"]) == 0
    cli_report = json.loads(capsys.readouterr().out)
    assert cli_report["batch_equivalence_verified"] is True


def test_live_stack_validator_fails_closed_when_env_or_services_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("KAFKA_BOOTSTRAP_SERVERS", raising=False)

    with pytest.raises(StreamingValidationError, match="DATABASE_URL"):
        validate_live_stack()

    assert main(["--mode", "live"]) == 1
    assert "Streaming validation error" in capsys.readouterr().err
