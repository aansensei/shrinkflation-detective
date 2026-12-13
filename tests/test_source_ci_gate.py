"""Source deployment requires a trusted successful CI attempt for the exact commit."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from services.ingestion.workflow_gates import (
    TRUSTED_PUBLICATION_WORKFLOW,
    WorkflowRunCandidate,
    evaluate_ci_recovery_publish,
    evaluate_source_ci,
    main,
)

REPO = "example/project"
SHA = "a" * 40


def run(**overrides) -> WorkflowRunCandidate:
    candidate = WorkflowRunCandidate(
        run_id="100",
        workflow_name="CI",
        head_branch="main",
        head_repository=REPO,
        status="completed",
        conclusion="success",
        event="push",
        head_sha=SHA,
        workflow_path=".github/workflows/ci.yml",
        run_attempt=1,
    )
    return replace(candidate, **overrides)


def test_ci_gate_accepts_the_exact_source_and_selects_latest_attempt():
    assert evaluate_source_ci([run()], repository=REPO, source_sha=SHA).status == "passed"
    for status, conclusion in (("in_progress", None), ("completed", "failure")):
        result = evaluate_source_ci(
            [
                run(),
                run(run_id="200", status=status, conclusion=conclusion),
            ],
            repository=REPO,
            source_sha=SHA,
        )
        assert result.run_id == "200"
        assert result.status == ("pending" if status != "completed" else "failed")
    result = evaluate_source_ci(
        [
            run(),
            run(run_attempt=2, status="queued", conclusion=None),
        ],
        repository=REPO,
        source_sha=SHA,
    )
    assert result.status == "pending"


@pytest.mark.parametrize(
    "overrides",
    [
        {"head_repository": "fork/project"},
        {"head_branch": "feature"},
        {"head_sha": "b" * 40},
        {"workflow_name": "Other"},
        {"workflow_path": ".github/workflows/fake.yml"},
        {"event": "pull_request"},
        {"event": "workflow_dispatch"},
        {"run_id": "bad"},
        {"run_id": "0"},
        {"run_attempt": 0},
    ],
)
def test_ci_gate_rejects_untrusted_or_mismatched_runs(overrides):
    decision = evaluate_source_ci([run(**overrides)], repository=REPO, source_sha=SHA)
    assert decision.status == "missing"
    assert decision.run_id is None


@pytest.mark.parametrize("conclusion", ["failure", "cancelled", "timed_out", "skipped", None])
def test_ci_gate_rejects_every_completed_non_success(conclusion):
    assert (
        evaluate_source_ci(
            [
                run(conclusion=conclusion),
            ],
            repository=REPO,
            source_sha=SHA,
        ).status
        == "failed"
    )


def test_ci_gate_requires_a_full_source_sha():
    with pytest.raises(ValueError, match="40-character"):
        evaluate_source_ci([run()], repository=REPO, source_sha="short")


@pytest.mark.parametrize(
    "status,conclusion,expected",
    [
        ("completed", "success", 0),
        ("completed", "failure", 1),
        ("in_progress", None, 3),
        ("missing", None, 3),
    ],
)
def test_ci_cli_uses_real_api_fields_and_machine_readable_exit_codes(
    tmp_path,
    monkeypatch,
    capsys,
    status,
    conclusion,
    expected,
):
    import sys

    payload = {
        "id": 100,
        "name": "CI",
        "head_branch": "main",
        "head_repository": {"full_name": REPO},
        "status": status,
        "conclusion": conclusion,
        "event": "push",
        "head_sha": SHA,
        "path": ".github/workflows/ci.yml",
        "run_attempt": 1,
    }
    source = tmp_path / "runs.json"
    source.write_text(json.dumps({"workflow_runs": [] if status == "missing" else [payload]}))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "workflow_gates",
            "--purpose",
            "source-ci",
            "--repository",
            REPO,
            "--source-sha",
            SHA,
            "--runs-file",
            str(source),
        ],
    )
    assert main() == expected
    output = capsys.readouterr().out
    assert "ci_status=" in output
    assert ("ci_run_id=100" in output) == (status != "missing")


def test_publication_checks_ci_before_rechecking_main_and_deploying():
    workflow = (
        Path(__file__).resolve().parents[1] / ".github/workflows/publish_web.yml"
    ).read_text()
    deploy = workflow.split("\n  deploy:\n", 1)[1]
    assert deploy.index("--purpose source-ci") < deploy.index("--purpose deploy")
    assert deploy.index("--purpose deploy") < deploy.index("uses: actions/deploy-pages@v4")
    assert '--source-sha "$EXPECTED_SHA"' in deploy
    assert "steps.source_ci.outputs.ci_status == 'passed'" in deploy
    assert "actions: read" in deploy
    assert 'if [ "$result" != 3 ]' in deploy
    assert "e2e/**" in workflow
    assert "Daily Open Data Collection, CI" in workflow
    assert "workflow_run.name" in workflow


def _pub_run(
    run_id: str,
    *,
    head_sha: str,
    status: str = "completed",
    conclusion: str | None = "success",
    event: str = "push",
) -> WorkflowRunCandidate:
    return WorkflowRunCandidate(
        run_id=run_id,
        workflow_name=TRUSTED_PUBLICATION_WORKFLOW,
        head_branch="main",
        head_repository=REPO,
        status=status,
        conclusion=conclusion,
        event=event,
        head_sha=head_sha,
    )


def test_ci_recovery_gate_recovers_unpublished_changes_without_duplicating_active_runs():
    deployed_sha = "1" * 40
    broken_fe_sha = "2" * 40
    fix_sha = "3" * 40
    docs_only_sha = "4" * 40

    # Recover after a failed publication run on main even when fix_sha touches non-web files.
    should_pub, reason, last_ok = evaluate_ci_recovery_publish(
        [
            _pub_run("100", head_sha=deployed_sha, conclusion="success"),
            _pub_run("101", head_sha=broken_fe_sha, conclusion="failure"),
        ],
        repository=REPO,
        source_sha=fix_sha,
        changed_files=["tests/test_browser_acceptance.py"],
    )
    assert should_pub is True
    assert last_ok == deployed_sha
    assert "101" in reason

    # Direct push already active/completed for target SHA must not trigger duplicate work.
    for active_state in (
        _pub_run("102", head_sha=fix_sha, status="in_progress", conclusion=None),
        _pub_run("103", head_sha=fix_sha, status="completed", conclusion="success"),
    ):
        dup, _, _ = evaluate_ci_recovery_publish(
            [active_state],
            repository=REPO,
            source_sha=fix_sha,
            changed_files=["e2e/test_browser_acceptance.py"],
        )
        assert dup is False

    # Pure docs commit after a clean deployment must skip rebuild.
    skip_docs, _, _ = evaluate_ci_recovery_publish(
        [_pub_run("100", head_sha=deployed_sha, conclusion="success")],
        repository=REPO,
        source_sha=docs_only_sha,
        changed_files=["docs/NEXT_STEPS.md"],
    )
    assert skip_docs is False

    # Unpublished frontend/test change since last successful deploy triggers recovery publish.
    recover_fe, _, _ = evaluate_ci_recovery_publish(
        [_pub_run("100", head_sha=deployed_sha, conclusion="success")],
        repository=REPO,
        source_sha=fix_sha,
        changed_files=["docs/NEXT_STEPS.md", "e2e/test_browser_acceptance.py"],
    )
    assert recover_fe is True
