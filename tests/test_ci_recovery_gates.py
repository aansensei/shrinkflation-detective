"""Focused failure-path tests for CI/CD publication gates, artifact trust, and outbox recovery."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from uuid import uuid4

import pytest

from services.ingestion.open_prices import BASE_URL, OpenPricesLedger
from services.ingestion.web_catalog import write_catalog
from services.ingestion.web_publication import (
    PUBLIC_ROUTES,
    build_release_manifest,
    verify_release_manifest_file,
    write_release_manifest,
)
from services.ingestion.workflow_gates import (
    TRUSTED_COLLECTION_WORKFLOW,
    ArtifactCandidate,
    WorkflowRunCandidate,
    evaluate_main_deploy_gate,
    select_publication_collection_state,
    select_retryable_collection_state,
)
from services.ml.readiness import ReadinessOperationalError, assess_readiness
from tests.test_web_catalog import NOW
from tests.test_web_catalog import state as build_catalog_state

REPO = "aansensei/shrinkflation-detective"
SHA_MAIN = "40dd1d0763fc110b804fcf4f94c80867cfc53e78"
SHA_NEWER = "9999999999999999999999999999999999999999"


def _run(
    run_id: str,
    *,
    workflow_name: str = TRUSTED_COLLECTION_WORKFLOW,
    head_branch: str = "main",
    head_repository: str = REPO,
    status: str = "completed",
    conclusion: str | None = "success",
    event: str = "schedule",
    head_sha: str = SHA_MAIN,
    artifacts: tuple[ArtifactCandidate, ...] = (
        ArtifactCandidate(
            artifact_id="1001",
            name="open-prices-state",
            expired=False,
            digest="sha256:" + ("a" * 64),
        ),
    ),
) -> WorkflowRunCandidate:
    return WorkflowRunCandidate(
        run_id=run_id,
        workflow_name=workflow_name,
        head_branch=head_branch,
        head_repository=head_repository,
        status=status,
        conclusion=conclusion,
        event=event,
        head_sha=head_sha,
        artifacts=artifacts,
    )


def test_publication_selection_trusts_only_successful_main_runs_from_same_repo() -> None:
    runs = [
        _run("501", head_repository="attacker/shrinkflation-detective"),
        _run("502", head_branch="feature/unreviewed"),
        _run("503", event="pull_request"),
        _run("504", conclusion="failure"),
        _run("505", conclusion="cancelled"),
        _run("506", workflow_name="Other Workflow"),
        _run("507", conclusion="success"),
    ]
    selected = select_publication_collection_state(runs, repository=REPO)
    assert selected.run_id == "507"
    assert selected.head_branch == "main"

    # Explicit request for a failed, fork, or non-numeric run must fail closed.
    for bad_id in ("501", "502", "503", "504", "505", "not-numeric", "999999"):
        with pytest.raises(ValueError):
            select_publication_collection_state(runs, repository=REPO, requested_run_id=bad_id)


def test_retryable_state_preserves_failed_outbox_rejecting_cancelled_and_forks() -> None:
    runs = [
        _run("601", head_repository="fork/shrinkflation-detective", conclusion="success"),
        _run("602", head_branch="feature/branch", conclusion="success"),
        _run("603", conclusion="cancelled"),
        _run("604", conclusion="skipped"),
        _run("605", status="in_progress", conclusion=None),
        _run("606", conclusion="failure"),
        _run("607", conclusion="success"),
    ]
    # On main, retryable restore picks non-cancelled failed run 606 so pending outbox is retried.
    retryable = select_retryable_collection_state(
        runs, repository=REPO, github_ref="refs/heads/main", github_ref_name="main"
    )
    assert retryable is not None
    assert retryable.run_id == "606"

    # By contrast, website publication MUST NOT select failed run 606; it selects successful 607.
    published = select_publication_collection_state(runs, repository=REPO)
    assert published.run_id == "607"


def test_missing_or_expired_state_artifacts_are_rejected_without_promoting_stale_state() -> None:
    expired_artifact = ArtifactCandidate(
        artifact_id="2001", name="open-prices-state", expired=True, digest="sha256:" + ("b" * 64)
    )
    other_artifact = ArtifactCandidate(
        artifact_id="2002", name="open-prices-changes-701", expired=False
    )
    runs = [
        _run("701", artifacts=(expired_artifact,)),
        _run("702", artifacts=(other_artifact,)),
    ]
    assert (
        select_retryable_collection_state(runs, repository=REPO, github_ref="refs/heads/main")
        is None
    )
    with pytest.raises(ValueError, match="No successful main collection"):
        select_publication_collection_state(runs, repository=REPO)
    with pytest.raises(ValueError, match="missing or expired"):
        select_publication_collection_state(runs, repository=REPO, requested_run_id="701")


def test_superseded_source_gate_blocks_stale_commit_deployment() -> None:
    allowed, msg_ok = evaluate_main_deploy_gate(SHA_MAIN, SHA_MAIN)
    assert allowed is True
    assert SHA_MAIN in msg_ok

    blocked, msg_skip = evaluate_main_deploy_gate(SHA_MAIN, SHA_NEWER)
    assert blocked is False
    assert "superseded" in msg_skip.lower()
    assert SHA_NEWER in msg_skip

    with pytest.raises(ValueError, match="40-character hex"):
        evaluate_main_deploy_gate("shortsha", SHA_MAIN)


def test_release_manifest_verification_rejects_malformed_json_and_sha_mismatches(
    tmp_path: Path,
) -> None:
    snapshot = tmp_path / "open-prices.json"
    write_catalog(build_catalog_state(tmp_path), snapshot, NOW)
    site = tmp_path / "site"
    (site / "data").mkdir(parents=True)
    (site / "data/open-prices.json").write_bytes(snapshot.read_bytes())
    for route in PUBLIC_ROUTES:
        page = site / route / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("<!doctype html><title>ok</title>", encoding="utf-8")

    manifest_path = site / "data/release-manifest.json"
    manifest = build_release_manifest(
        snapshot,
        site,
        source_sha=SHA_MAIN,
        source_ref="main",
        repository=REPO,
        publication_run_id="801",
        publication_event="push",
        collection_run_id="701",
        collection_state_sha256="d" * 64,
        require_traceability=True,
        published_at=NOW,
    )
    write_release_manifest(manifest_path, manifest, site)

    verified = verify_release_manifest_file(manifest_path, site, expected_source_sha=SHA_MAIN)
    assert verified.source_sha == SHA_MAIN

    unsafe = manifest.model_copy(
        update={"snapshot": manifest.snapshot.model_copy(update={"path": "../outside.json"})}
    )
    manifest_path.write_text(unsafe.model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError, match="snapshot path"):
        verify_release_manifest_file(manifest_path, site)
    manifest_path.write_text(manifest.model_dump_json(), encoding="utf-8")

    # Mismatched expected source SHA must fail.
    with pytest.raises(ValueError, match="source_sha"):
        verify_release_manifest_file(manifest_path, site, expected_source_sha=SHA_NEWER)

    # Mismatched deployed snapshot bytes must fail.
    original_deployed = (site / "data/open-prices.json").read_bytes()
    (site / "data/open-prices.json").write_bytes(original_deployed + b" ")
    with pytest.raises(ValueError, match="snapshot sha256"):
        verify_release_manifest_file(manifest_path, site, expected_source_sha=SHA_MAIN)
    (site / "data/open-prices.json").write_bytes(original_deployed)

    # Malformed JSON manifest must fail.
    manifest_path.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError):
        verify_release_manifest_file(manifest_path, site, expected_source_sha=SHA_MAIN)

    # Manifest missing a required route must fail.
    bad_routes = manifest.model_copy(update={"routes_verified": ["/"]})
    manifest_path.write_text(bad_routes.model_dump_json(indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="public routes"):
        verify_release_manifest_file(manifest_path, site, expected_source_sha=SHA_MAIN)


def test_pending_outbox_survives_db_outage_and_recovers_on_subsequent_run(tmp_path: Path) -> None:
    state_db = tmp_path / "state.sqlite3"
    export_file = tmp_path / "prices-one.jsonl.gz"
    row = {
        "id": 101,
        "product_code": "0012345678905",
        "product_id": 10,
        "price": "3.25",
        "currency": "USD",
        "date": "2026-11-15",
        "location_id": 20,
    }
    export_file.write_bytes(gzip.compress(json.dumps(row).encode("utf-8")))
    metadata = {
        "kind": "prices",
        "path": str(export_file),
        "url": f"{BASE_URL}/prices.jsonl.gz",
        "sha256": hashlib.sha256(export_file.read_bytes()).hexdigest(),
        "downloaded_at": "2026-12-02T12:17:00+00:00",
        "license": "ODbL-1.0",
    }

    class FlakySink:
        def __init__(self, should_fail: bool) -> None:
            self.should_fail = should_fail
            self.delivered: list[str] = []

        def start_run(self):
            return uuid4()

        def write_batch(self, run_id, landing, raw_dir, count):
            if self.should_fail:
                raise RuntimeError("Transient Neon outage")
            self.delivered.append(landing.sha256)

        def finish_run(self, *args):
            pass

    # Run 1: import succeeds, database delivery fails -> pending batch remains in SQLite state.
    ledger1 = OpenPricesLedger(state_db)
    try:
        ledger1.import_export(metadata)
        storage1 = ledger1.persist_pending(FlakySink(should_fail=True), tmp_path / "raw")
        assert storage1["pending_batches"] == 1
        assert storage1["database_batches"] == 0
        assert storage1["database_failures"] == 1
    finally:
        ledger1.close()

    # Run 2: reopen preserved state.sqlite3 -> retry delivers the pending batch cleanly.
    ledger2 = OpenPricesLedger(state_db)
    try:
        sink2 = FlakySink(should_fail=False)
        storage2 = ledger2.persist_pending(sink2, tmp_path / "raw")
        assert storage2["pending_batches"] == 0
        assert storage2["database_batches"] == 1
        assert storage2["database_failures"] == 0
        assert len(sink2.delivered) == 1
    finally:
        ledger2.close()


def test_readiness_rejects_relative_path_aliasing_source_or_sibling_report(tmp_path: Path) -> None:
    sub = tmp_path / "nested"
    sub.mkdir()
    state_db = tmp_path / "state.sqlite3"
    state_db.write_bytes(b"sqlite-placeholder-must-not-change")
    aliased_state = sub / ".." / "state.sqlite3"
    with pytest.raises(ReadinessOperationalError, match="must differ"):
        assess_readiness(state_db, output_path=aliased_state)
    assert state_db.read_bytes() == b"sqlite-placeholder-must-not-change"

    aliased_report = sub / ".." / "readiness.json"
    with pytest.raises(ReadinessOperationalError, match="must differ"):
        assess_readiness(
            state_db,
            output_path=tmp_path / "readiness.json",
            report_path=aliased_report,
        )


@pytest.mark.parametrize(
    "purpose,conclusion,allowed",
    [
        ("restore", "failure", True),
        ("publication", "failure", False),
        ("publication", "success", True),
        ("restore", "cancelled", False),
    ],
)
def test_workflow_cli_validates_real_api_metadata(
    tmp_path, monkeypatch, purpose, conclusion, allowed
):
    import sys

    from services.ingestion.workflow_gates import main

    run = tmp_path / "run.json"
    artifacts = tmp_path / "artifacts.json"
    run.write_text(
        json.dumps(
            {
                "id": 1,
                "name": TRUSTED_COLLECTION_WORKFLOW,
                "head_branch": "main",
                "head_repository": {"full_name": REPO},
                "status": "completed",
                "conclusion": conclusion,
                "event": "schedule",
                "head_sha": SHA_MAIN,
            }
        )
    )
    artifacts.write_text(
        json.dumps(
            {
                "artifacts": [
                    {"id": 2, "name": "open-prices-state", "expired": False},
                ]
            }
        )
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "workflow_gates",
            "--purpose",
            purpose,
            "--repository",
            REPO,
            "--run-file",
            str(run),
            "--artifacts-file",
            str(artifacts),
        ],
    )
    if allowed:
        assert main() == 0
    else:
        with pytest.raises(ValueError):
            main()
    artifacts.write_text(
        json.dumps(
            {
                "artifacts": [
                    {"id": 2, "name": "open-prices-state", "expired": True},
                ]
            }
        )
    )
    with pytest.raises(ValueError):
        main()
