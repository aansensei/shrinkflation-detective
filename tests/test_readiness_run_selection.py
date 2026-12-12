"""Automatic readiness pins its trigger while manual audits retain explicit selection."""

from __future__ import annotations

import pytest

from services.ingestion.workflow_gates import main, resolve_readiness_run_id


@pytest.mark.parametrize(
    "event,trigger,requested,expected",
    [
        ("workflow_run", "100", "200", "100"),
        ("workflow_run", "100", "", "100"),
        ("workflow_dispatch", "100", "200", "200"),
        ("workflow_dispatch", "100", "", None),
        ("workflow_dispatch", "", None, None),
    ],
)
def test_readiness_selection_keeps_the_requested_temporal_scope(
    event, trigger, requested, expected
):
    assert (
        resolve_readiness_run_id(event, trigger_run_id=trigger, requested_run_id=requested)
        == expected
    )


@pytest.mark.parametrize("bad", ["", "0", "-1", "100; echo unsafe", "100\n", " 100", "abc"])
def test_automatic_run_cannot_fall_back_to_newest_when_trigger_is_missing_or_invalid(bad):
    with pytest.raises(ValueError, match="trigger|positive"):
        resolve_readiness_run_id("workflow_run", trigger_run_id=bad, requested_run_id="200")


@pytest.mark.parametrize("bad", ["0", "-1", "abc", "100\n", " 100", "100; echo unsafe"])
def test_manual_run_rejects_invalid_explicit_ids(bad):
    with pytest.raises(ValueError, match="positive"):
        resolve_readiness_run_id("workflow_dispatch", requested_run_id=bad)


def test_other_workflow_events_are_rejected():
    with pytest.raises(ValueError, match="event"):
        resolve_readiness_run_id("pull_request", trigger_run_id="100")


@pytest.mark.parametrize(
    "event,trigger,requested,expected",
    [
        ("workflow_run", "100", "200", "100\n"),
        ("workflow_dispatch", "", "", "\n"),
        ("workflow_dispatch", "", "200", "200\n"),
    ],
)
def test_workflow_cli_outputs_only_the_validated_selection(
    monkeypatch, capsys, event, trigger, requested, expected
):
    monkeypatch.setattr(
        "sys.argv",
        [
            "workflow_gates",
            "--purpose",
            "readiness-source",
            "--event-name",
            event,
            "--trigger-run-id",
            trigger,
            "--requested-run-id",
            requested,
        ],
    )
    assert main() == 0
    assert capsys.readouterr().out == expected
