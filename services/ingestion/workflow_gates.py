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
TRUSTED_COLLECTION_EVENTS = frozenset({"schedule", "workflow_dispatch"})
STATE_ARTIFACT_NAME = "open-prices-state"
_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")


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


def evaluate_source_ci(
    runs: Sequence[WorkflowRunCandidate],
    *,
    repository: str,
    source_sha: str,
) -> SourceCiDecision:
    """Require the latest trusted CI attempt for the exact source selected for deployment."""
    source_sha = source_sha.strip().lower()
    if not _SHA_RE.fullmatch(source_sha):
        raise ValueError("source_sha must be a 40-character hex SHA.")
    trusted = [
        run
        for run in runs
        if (
            run.workflow_name == "CI"
            and run.workflow_path == ".github/workflows/ci.yml"
            and run.head_repository == repository
            and run.head_branch == "main"
            and run.event == "push"
            and run.head_sha.lower() == source_sha
            and run.run_id.isdigit()
            and int(run.run_id) > 0
            and run.run_attempt > 0
        )
    ]
    if not trusted:
        return SourceCiDecision(
            "missing", None, "No trusted CI push run for the selected main source."
        )
    latest = max(trusted, key=lambda run: (int(run.run_id), run.run_attempt))
    if latest.status != "completed":
        return SourceCiDecision("pending", latest.run_id, "Source CI is still running or waiting.")
    if latest.conclusion != "success":
        return SourceCiDecision("failed", latest.run_id, "Source CI did not complete successfully.")
    return SourceCiDecision(
        "passed", latest.run_id, "Source CI passed for the exact selected source."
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
        choices=["publication", "restore", "deploy", "source-ci", "readiness-source"],
        required=True,
    )
    parser.add_argument("--runs-file", type=Path)
    parser.add_argument("--run-file", type=Path)
    parser.add_argument("--artifacts-file", type=Path)
    parser.add_argument("--requested-run-id", default=None)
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
        payload = json.loads(args.runs_file.read_text(encoding="utf-8"))
        runs = [
            WorkflowRunCandidate(
                run_id=str(raw["id"]),
                workflow_name=raw["name"],
                head_branch=raw["head_branch"],
                head_repository=raw["head_repository"]["full_name"],
                status=raw["status"],
                conclusion=raw["conclusion"],
                event=raw["event"],
                head_sha=raw["head_sha"],
                workflow_path=raw["path"],
                run_attempt=raw.get("run_attempt", 1),
            )
            for raw in payload["workflow_runs"]
        ]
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
