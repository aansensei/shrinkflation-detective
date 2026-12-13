"""Narrow executable gate helpers for collection state restore and Pages publication.

These pure helpers separate two distinct artifact selection policies:
1. Retryable collection state selection (daily_crawl.yml): may restore from a
   non-cancelled failed main run so pending outbox batches are preserved and retried.
2. Publication input selection (publish_web.yml / ml_readiness.yml): requires a
   completed successful main run from the trusted repository with a non-expired
   open-prices-state artifact.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

TRUSTED_COLLECTION_WORKFLOW = "Daily Open Data Collection"
TRUSTED_PUBLICATION_WORKFLOW = "Publish Real Price Website"
TRUSTED_CI_WORKFLOW = "CI"
TRUSTED_CI_WORKFLOW_PATH = ".github/workflows/ci.yml"
TRUSTED_BROWSER_ACCEPTANCE_WORKFLOW = "Browser Acceptance"
TRUSTED_BROWSER_ACCEPTANCE_WORKFLOW_PATH = ".github/workflows/browser_acceptance.yml"
TRUSTED_COLLECTION_EVENTS = frozenset({"schedule", "workflow_dispatch"})
STATE_ARTIFACT_NAME = "open-prices-state"
_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
WEB_RELEASE_PATH_PREFIXES = (
    "apps/web/",
    "e2e/",
    "services/ingestion/web_catalog.py",
    "services/ingestion/open_prices.py",
    "services/ingestion/web_history.py",
    "services/ingestion/open_prices_silver.py",
    "services/ingestion/web_publication.py",
    "services/ingestion/quantity_evidence.py",
    "services/ingestion/workflow_gates.py",
    "services/ml/forecast_feasibility.py",
    "services/ml/macro_bridge/",
    "services/ml/matching/",
    "scripts/check_web_snapshot.mjs",
    "scripts/check_no_emoji.mjs",
    "tests/web_",
    ".github/workflows/publish_web.yml",
    ".github/workflows/ci.yml",
    ".github/workflows/browser_acceptance.yml",
    "pyproject.toml",
)


@dataclass(frozen=True)
class ArtifactCandidate:
    artifact_id: str
    name: str
    expired: bool = False
    digest: str | None = None


@dataclass(frozen=True)
class WorkflowRunCandidate:
    run_id: str
    workflow_name: str
    head_branch: str
    head_repository: str
    status: str
    conclusion: str | None
    event: str
    head_sha: str = ""
    artifacts: tuple[ArtifactCandidate, ...] = ()
    workflow_path: str = ""
    run_attempt: int = 1


@dataclass(frozen=True)
class SourceCiDecision:
    status: Literal["passed", "pending", "failed", "missing"]
    run_id: str | None
    reason: str


@dataclass(frozen=True)
class SourceReleaseGatesDecision:
    status: Literal["passed", "pending", "failed", "missing"]
    ci: SourceCiDecision
    browser_acceptance: SourceCiDecision
    reason: str


def _evaluate_source_workflow(
    runs: Sequence[WorkflowRunCandidate],
    *,
    repository: str,
    source_sha: str,
    workflow_name: str,
    workflow_path: str,
    allowed_events: frozenset[str],
    label: str,
) -> SourceCiDecision:
    """Require the latest trusted workflow attempt for the exact source selected for deployment."""
    source_sha = source_sha.strip().lower()
    if not _SHA_RE.fullmatch(source_sha):
        raise ValueError("source_sha must be a 40-character hex SHA.")
    trusted = [
        run
        for run in runs
        if (
            run.workflow_name == workflow_name
            and run.workflow_path == workflow_path
            and run.head_repository == repository
            and run.head_branch == "main"
            and run.event in allowed_events
            and run.head_sha.lower() == source_sha
            and run.run_id.isdigit()
            and int(run.run_id) > 0
            and run.run_attempt > 0
        )
    ]
    if not trusted:
        return SourceCiDecision(
            "missing", None, f"No trusted {label} run for the selected main source."
        )
    latest = max(trusted, key=lambda run: (int(run.run_id), run.run_attempt))
    if latest.status != "completed":
        return SourceCiDecision(
            "pending", latest.run_id, f"Source {label} is still running or waiting."
        )
    if latest.conclusion != "success":
        return SourceCiDecision(
            "failed", latest.run_id, f"Source {label} did not complete successfully."
        )
    return SourceCiDecision(
        "passed", latest.run_id, f"Source {label} passed for the exact selected source."
    )


def evaluate_source_ci(
    runs: Sequence[WorkflowRunCandidate],
    *,
    repository: str,
    source_sha: str,
) -> SourceCiDecision:
    """Require the latest trusted CI push attempt for the exact source selected for deployment."""
    return _evaluate_source_workflow(
        runs,
        repository=repository,
        source_sha=source_sha,
        workflow_name=TRUSTED_CI_WORKFLOW,
        workflow_path=TRUSTED_CI_WORKFLOW_PATH,
        allowed_events=frozenset({"push"}),
        label="CI",
    )


def evaluate_source_browser_acceptance(
    runs: Sequence[WorkflowRunCandidate],
    *,
    repository: str,
    source_sha: str,
) -> SourceCiDecision:
    """Require the latest trusted main Browser Acceptance attempt for the exact source SHA."""
    return _evaluate_source_workflow(
        runs,
        repository=repository,
        source_sha=source_sha,
        workflow_name=TRUSTED_BROWSER_ACCEPTANCE_WORKFLOW,
        workflow_path=TRUSTED_BROWSER_ACCEPTANCE_WORKFLOW_PATH,
        allowed_events=frozenset({"push", "workflow_dispatch"}),
        label="Browser Acceptance",
    )


def evaluate_source_release_gates(
    ci_runs: Sequence[WorkflowRunCandidate],
    browser_runs: Sequence[WorkflowRunCandidate],
    *,
    repository: str,
    source_sha: str,
) -> SourceReleaseGatesDecision:
    """Require both CI and Browser Acceptance to pass for the exact main source SHA."""
    ci = evaluate_source_ci(ci_runs, repository=repository, source_sha=source_sha)
    browser = evaluate_source_browser_acceptance(
        browser_runs, repository=repository, source_sha=source_sha
    )
    if ci.status == "failed" or browser.status == "failed":
        failed = [
            name
            for name, dec in (("CI", ci), ("Browser Acceptance", browser))
            if dec.status == "failed"
        ]
        return SourceReleaseGatesDecision(
            "failed",
            ci,
            browser,
            f"Required source gate(s) failed: {', '.join(failed)}.",
        )
    if ci.status == "passed" and browser.status == "passed":
        return SourceReleaseGatesDecision(
            "passed",
            ci,
            browser,
            "Both CI and Browser Acceptance passed for the exact selected main source.",
        )
    status: Literal["pending", "missing"] = (
        "pending" if (ci.status == "pending" or browser.status == "pending") else "missing"
    )
    return SourceReleaseGatesDecision(
        status,
        ci,
        browser,
        f"Waiting on required source gate(s): CI={ci.status}, Browser Acceptance={browser.status}.",
    )


@dataclass(frozen=True)
class SelectedArtifact:
    run_id: str
    head_branch: str
    head_sha: str
    artifact_id: str
    artifact_digest: str | None


def _find_usable_state_artifact(run: WorkflowRunCandidate) -> ArtifactCandidate | None:
    for artifact in run.artifacts:
        if artifact.name == STATE_ARTIFACT_NAME and not artifact.expired and artifact.artifact_id:
            return artifact
    return None


def select_retryable_collection_state(
    runs: Sequence[WorkflowRunCandidate],
    *,
    repository: str,
    github_ref: str,
    github_ref_name: str = "main",
) -> SelectedArtifact | None:
    """Select the newest retryable collection state artifact for daily_crawl.yml.

    Main runs trust only main artifacts from the same repository. Non-cancelled,
    non-skipped failed runs remain eligible so pending outbox rows can be retried.
    Returns None when no usable non-expired state exists (caller rebuilds from
    public exports).
    """
    allowed_branches = (
        ("main",) if github_ref == "refs/heads/main" else (github_ref_name or "main", "main")
    )
    for branch in allowed_branches:
        for run in runs:
            if run.workflow_name != TRUSTED_COLLECTION_WORKFLOW:
                continue
            if run.head_repository != repository:
                continue
            if run.head_branch != branch:
                continue
            if run.status != "completed":
                continue
            if run.conclusion in (None, "cancelled", "skipped"):
                continue
            if run.event not in TRUSTED_COLLECTION_EVENTS:
                continue
            artifact = _find_usable_state_artifact(run)
            if artifact is not None:
                return SelectedArtifact(
                    run_id=run.run_id,
                    head_branch=run.head_branch,
                    head_sha=run.head_sha,
                    artifact_id=artifact.artifact_id,
                    artifact_digest=artifact.digest,
                )
    return None


def select_publication_collection_state(
    runs: Sequence[WorkflowRunCandidate],
    *,
    repository: str,
    requested_run_id: str | None = None,
) -> SelectedArtifact:
    """Select a trusted, successful main collection state for website publication.

    Unlike retryable collection restore, failed or cancelled runs and non-main or
    fork runs are strictly rejected. Raises ValueError when no eligible non-expired
    artifact exists so the existing deployed site is retained.
    """
    clean_requested = (requested_run_id or "").strip()
    if clean_requested:
        if not clean_requested.isdigit():
            raise ValueError("collection_run_id must be numeric.")
        candidates = [run for run in runs if run.run_id == clean_requested]
        if not candidates:
            raise ValueError(f"Requested collection_run_id {clean_requested} was not found.")
    else:
        candidates = list(runs)

    for run in candidates:
        if run.workflow_name != TRUSTED_COLLECTION_WORKFLOW:
            continue
        if run.head_repository != repository:
            continue
        if run.head_branch != "main":
            continue
        if run.status != "completed" or run.conclusion != "success":
            continue
        if run.event not in TRUSTED_COLLECTION_EVENTS:
            continue
        artifact = _find_usable_state_artifact(run)
        if artifact is None:
            if clean_requested:
                raise ValueError(
                    f"Collection run {run.run_id} has a missing or expired "
                    f"{STATE_ARTIFACT_NAME} artifact."
                )
            continue
        return SelectedArtifact(
            run_id=run.run_id,
            head_branch=run.head_branch,
            head_sha=run.head_sha,
            artifact_id=artifact.artifact_id,
            artifact_digest=artifact.digest,
        )

    if clean_requested:
        raise ValueError("Requested collection_run_id is not a successful main collection run.")
    raise ValueError(
        "No successful main collection with a non-expired open-prices-state artifact is available."
    )


def evaluate_main_deploy_gate(checked_out_sha: str, current_main_sha: str) -> tuple[bool, str]:
    """Allow Pages deployment only when checked_out_sha still matches current main."""
    expected = checked_out_sha.strip().lower()
    latest = current_main_sha.strip().lower()
    if not _SHA_RE.fullmatch(expected) or not _SHA_RE.fullmatch(latest):
        raise ValueError("Both checked_out_sha and current_main_sha must be 40-character hex SHAs.")
    if expected != latest:
        return (
            False,
            f"Skipped superseded source {expected}. Current main is {latest}.",
        )
    return (True, f"Source {expected} matches current main.")


def _is_relevant_release_path(path: str) -> bool:
    normalized = path.strip().lstrip("./")
    return any(
        normalized == prefix or normalized.startswith(prefix)
        for prefix in WEB_RELEASE_PATH_PREFIXES
    )


def evaluate_ci_recovery_publish(
    publish_runs: Sequence[WorkflowRunCandidate],
    *,
    repository: str,
    source_sha: str,
    changed_files: Sequence[str] | None = None,
    current_run_id: str | None = None,
) -> tuple[bool, str, str | None]:
    """Decide whether a passing CI or Browser Acceptance run on main needs recovery publication.

    Prevents a frontend change whose initial CI or Browser Acceptance check failed from
    staying unpublished when a subsequent retry or fix succeeds, while avoiding duplicate
    builds when a direct publication run is already active or succeeded for source_sha.
    Excludes current_run_id so an active recovery workflow_run does not mask the prior
    failed publication run in API listings.
    Returns (should_publish, reason, last_successful_head_sha).
    """
    target_sha = source_sha.strip().lower()
    if not _SHA_RE.fullmatch(target_sha):
        raise ValueError("source_sha must be a 40-character hex SHA.")
    excluded_id = (current_run_id or "").strip()

    trusted = [
        run
        for run in publish_runs
        if (
            run.workflow_name == TRUSTED_PUBLICATION_WORKFLOW
            and run.head_repository == repository
            and run.head_branch == "main"
            and run.run_id.isdigit()
            and int(run.run_id) > 0
            and run.run_id != excluded_id
        )
    ]
    latest_success = max(
        (r for r in trusted if r.status == "completed" and r.conclusion == "success"),
        key=lambda r: (int(r.run_id), r.run_attempt),
        default=None,
    )
    last_success_sha = latest_success.head_sha.lower() if latest_success is not None else None

    for run in trusted:
        if run.head_sha.lower() != target_sha:
            continue
        if run.status in ("queued", "in_progress") and run.event in ("push", "workflow_dispatch"):
            return (
                False,
                f"Publication run {run.run_id} is already {run.status} for {target_sha}.",
                last_success_sha,
            )
        if run.status == "completed" and run.conclusion == "success":
            return (
                False,
                f"Publication run {run.run_id} already succeeded for {target_sha}.",
                last_success_sha,
            )

    if trusted:
        newest = max(trusted, key=lambda r: (int(r.run_id), r.run_attempt))
        if newest.status == "completed" and newest.conclusion != "success":
            return (
                True,
                (
                    f"Latest publication run {newest.run_id} ended with "
                    f"{newest.conclusion}; recovering on {target_sha}."
                ),
                last_success_sha,
            )

    if last_success_sha is None:
        return (
            True,
            "No previous successful main publication run exists.",
            None,
        )

    if changed_files is None:
        return (
            True,
            "Changed file set unavailable since last deployment; running recovery publication.",
            last_success_sha,
        )

    matched = [path for path in changed_files if _is_relevant_release_path(path)]
    if matched:
        return (
            True,
            (
                f"Found unpublished release-relevant change ({matched[0]}) "
                f"since {last_success_sha[:7]}."
            ),
            last_success_sha,
        )
    return (
        False,
        f"No frontend or release-gate changes since published source {last_success_sha[:7]}.",
        last_success_sha,
    )


def resolve_readiness_run_id(
    event_name: str, *, trigger_run_id: str = "", requested_run_id: str | None = None
) -> str | None:
    """Pin automatic assessment to its trigger; only an unpinned manual run selects newest."""
    if event_name not in ("workflow_run", "workflow_dispatch"):
        raise ValueError("Unsupported readiness workflow event")
    selected = trigger_run_id if event_name == "workflow_run" else requested_run_id
    if not selected:
        if event_name == "workflow_run":
            raise ValueError("Missing triggering collection run ID")
        return None
    if not re.fullmatch(r"[1-9][0-9]*", selected):
        raise ValueError("Collection run ID must be a positive numeric ID")
    return selected


def _parse_workflow_runs(payload: dict) -> list[WorkflowRunCandidate]:
    return [
        WorkflowRunCandidate(
            run_id=str(raw["id"]),
            workflow_name=raw["name"],
            head_branch=raw["head_branch"],
            head_repository=raw["head_repository"]["full_name"],
            status=raw["status"],
            conclusion=raw["conclusion"],
            event=raw["event"],
            head_sha=raw["head_sha"],
            workflow_path=raw.get("path", ""),
            run_attempt=raw.get("run_attempt", 1),
        )
        for raw in payload["workflow_runs"]
    ]


def main() -> int:
    """Validate actual GitHub run/artifact metadata or the final source deploy gate."""
    import argparse
    import json
    import sys
    from dataclasses import asdict
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--purpose",
        choices=[
            "publication",
            "restore",
            "deploy",
            "source-ci",
            "source-release-gates",
            "readiness-source",
            "ci-recovery-gate",
        ],
        required=True,
    )
    parser.add_argument("--runs-file", type=Path)
    parser.add_argument("--browser-runs-file", type=Path)
    parser.add_argument("--run-file", type=Path)
    parser.add_argument("--artifacts-file", type=Path)
    parser.add_argument("--changed-files-file", type=Path)
    parser.add_argument("--requested-run-id", default=None)
    parser.add_argument("--current-run-id", default=None)
    parser.add_argument("--event-name", default="")
    parser.add_argument("--trigger-run-id", default="")
    parser.add_argument("--repository", default="")
    parser.add_argument("--ref", default="refs/heads/main")
    parser.add_argument("--ref-name", default="main")
    parser.add_argument("--source-sha", default="")
    parser.add_argument("--main-sha", default="")
    args = parser.parse_args()
    if args.purpose == "readiness-source":
        print(
            resolve_readiness_run_id(
                args.event_name,
                trigger_run_id=args.trigger_run_id,
                requested_run_id=args.requested_run_id,
            )
            or ""
        )
        return 0
    if args.purpose == "source-ci":
        if args.runs_file is None or not args.repository:
            parser.error("Runs file and repository are required for source CI")
        runs = _parse_workflow_runs(json.loads(args.runs_file.read_text(encoding="utf-8")))
        decision = evaluate_source_ci(runs, repository=args.repository, source_sha=args.source_sha)
        print("ci_status=" + decision.status)
        if decision.run_id is not None:
            print("ci_run_id=" + decision.run_id)
        print(decision.reason, file=sys.stderr)
        return (
            0
            if decision.status == "passed"
            else 3
            if decision.status in ("pending", "missing")
            else 1
        )
    if args.purpose == "source-release-gates":
        if args.runs_file is None or args.browser_runs_file is None or not args.repository:
            parser.error(
                "CI runs file, Browser Acceptance runs file, and repository are required"
            )
        ci_runs = _parse_workflow_runs(json.loads(args.runs_file.read_text(encoding="utf-8")))
        browser_runs = _parse_workflow_runs(
            json.loads(args.browser_runs_file.read_text(encoding="utf-8"))
        )
        gate = evaluate_source_release_gates(
            ci_runs, browser_runs, repository=args.repository, source_sha=args.source_sha
        )
        print("gate_status=" + gate.status)
        print("ci_status=" + gate.ci.status)
        if gate.ci.run_id is not None:
            print("ci_run_id=" + gate.ci.run_id)
        print("browser_acceptance_status=" + gate.browser_acceptance.status)
        if gate.browser_acceptance.run_id is not None:
            print("browser_acceptance_run_id=" + gate.browser_acceptance.run_id)
        print(gate.reason, file=sys.stderr)
        return (
            0
            if gate.status == "passed"
            else 3
            if gate.status in ("pending", "missing")
            else 1
        )
    if args.purpose == "ci-recovery-gate":
        if args.runs_file is None or not args.repository:
            parser.error("Runs file and repository are required for ci-recovery-gate")
        pub_runs = _parse_workflow_runs(json.loads(args.runs_file.read_text(encoding="utf-8")))
        changed: list[str] | None = None
        if args.changed_files_file is not None and args.changed_files_file.is_file():
            changed = [
                line.strip()
                for line in args.changed_files_file.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        should_publish, reason, base_sha = evaluate_ci_recovery_publish(
            pub_runs,
            repository=args.repository,
            source_sha=args.source_sha,
            changed_files=changed,
            current_run_id=args.current_run_id,
        )
        print("should_publish=" + str(should_publish).lower())
        if base_sha is not None:
            print("last_success_sha=" + base_sha)
        print(reason, file=sys.stderr)
        return 0
    if args.purpose == "deploy":
        allowed, reason = evaluate_main_deploy_gate(args.source_sha, args.main_sha)
        print("deploy=" + str(allowed).lower())
        print(reason, file=sys.stderr)
        return 0
    if args.run_file is None or args.artifacts_file is None or not args.repository:
        parser.error("Run file, artifacts file and repository are required")
    raw = json.loads(args.run_file.read_text(encoding="utf-8"))
    artifacts = json.loads(args.artifacts_file.read_text(encoding="utf-8"))
    run = WorkflowRunCandidate(
        run_id=str(raw["id"]),
        workflow_name=raw["name"],
        head_branch=raw["head_branch"],
        head_repository=raw["head_repository"]["full_name"],
        status=raw["status"],
        conclusion=raw["conclusion"],
        event=raw["event"],
        head_sha=raw["head_sha"],
        artifacts=tuple(
            ArtifactCandidate(str(a["id"]), a["name"], a["expired"], a.get("digest"))
            for a in artifacts["artifacts"]
        ),
    )
    selected: SelectedArtifact | None
    if args.purpose == "publication":
        selected = select_publication_collection_state(
            [run], repository=args.repository, requested_run_id=args.requested_run_id
        )
    else:
        selected = select_retryable_collection_state(
            [run], repository=args.repository, github_ref=args.ref, github_ref_name=args.ref_name
        )
        if selected is None:
            raise ValueError("No trusted retryable state artifact")
    print(json.dumps(asdict(selected)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
