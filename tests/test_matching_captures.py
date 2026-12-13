"""Tests for immutable read-only cohort captures, versioning, retention, and change tracking."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from services.ml.matching.captures import (
    CaptureConsistencyError,
    RetentionPolicy,
    capture_cohort_snapshot,
    list_quantity_change_candidates,
    load_capture_manifest,
    load_capture_products,
)
from services.ml.matching.prospective_eval import (
    ProspectiveEvaluationError,
    build_prospective_manifest,
    validate_prospective_exclusions,
)


def _create_mini_sqlite(
    db_path: Path,
    *,
    downloaded_at: str | None = "2026-12-02T23:29:16.300139+00:00",
    provider_last_modified: str | None = "Wed, 02 Dec 2026 23:15:02 GMT",
    product1_qty: str | None = "16.9 fl oz",
    product1_code: str = "0012000504051",
    product2_qty: str | None = "2 Liter",
    include_snapshot_row: bool = True,
    source_last_synced: str | None = "2026-12-02T12:00:00Z",
) -> Path:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE source_snapshots (
            kind TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            metadata TEXT NOT NULL,
            PRIMARY KEY(kind, sha256)
        );
        CREATE TABLE current_records (
            kind TEXT NOT NULL,
            record_key TEXT NOT NULL,
            fact_hash TEXT NOT NULL,
            payload TEXT NOT NULL,
            snapshot TEXT NOT NULL,
            active INTEGER NOT NULL,
            PRIMARY KEY (kind, record_key)
        );
        """
    )
    snap_sha = "b" * 64
    if include_snapshot_row:
        meta: dict[str, str] = {"kind": "products", "license": "ODbL-1.0"}
        if downloaded_at is not None:
            meta["downloaded_at"] = downloaded_at
        if provider_last_modified is not None:
            meta["provider_last_modified"] = provider_last_modified
        conn.execute(
            "INSERT INTO source_snapshots VALUES (?, ?, ?)",
            ("products", snap_sha, json.dumps(meta)),
        )

    p1_payload: dict[str, object] = {
        "code": product1_code,
        "product_name": "Crisp Lime Fizz",
        "brands": "Crisp",
        "categories_tags": ["en:beverages", "en:sodas"],
        "labels_tags": [],
        "quantity": product1_qty,
        "product_quantity": 500.0,
        "product_quantity_unit": "ml",
        "source": "off",
    }
    p2_payload: dict[str, object] = {
        "code": "000078912345",
        "product_name": "Crisp Cola Classic",
        "brands": "Crisp",
        "categories_tags": ["en:beverages", "en:sodas"],
        "labels_tags": [],
        "quantity": product2_qty,
        "product_quantity": 2000.0,
        "product_quantity_unit": "ml",
        "source": "off",
    }
    if source_last_synced is not None:
        p1_payload["source_last_synced"] = source_last_synced
        p2_payload["source_last_synced"] = source_last_synced

    rows = [
        ("locations", "100", "f0", '{"osm_address_country_code": "US"}', "s1", 1),
        (
            "prices",
            "1001",
            "f1",
            '{"product_id": 1, "location_id": 100, "date": "2026-11-01"}',
            "s1",
            1,
        ),
        (
            "prices",
            "1002",
            "f2",
            '{"product_id": 2, "location_id": 100, "date": "2026-11-05"}',
            "s1",
            1,
        ),
        ("products", "1", "f3", json.dumps(p1_payload), snap_sha, 1),
        ("products", "2", "f4", json.dumps(p2_payload), snap_sha, 1),
    ]
    conn.executemany("INSERT INTO current_records VALUES (?, ?, ?, ?, ?, ?)", rows)
    conn.commit()
    conn.close()
    return db_path


def test_capture_source_immutability_and_leading_zero_codes(tmp_path: Path) -> None:
    db_path = _create_mini_sqlite(
        tmp_path / "state.sqlite3",
        product1_code="0012000504051",
    )
    capture_dir = tmp_path / "captures"
    before_sha = hashlib.sha256(db_path.read_bytes()).hexdigest()

    result = capture_cohort_snapshot(
        db_path,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )

    after_sha = hashlib.sha256(db_path.read_bytes()).hexdigest()
    assert before_sha == after_sha
    assert result.idempotent_replay is False
    assert result.new_versions_added == 2
    assert result.manifest.license == "ODbL-1.0"
    assert result.manifest.source_provider_last_modified == "Wed, 02 Dec 2026 23:15:02 GMT"

    manifest, products = load_capture_products(capture_dir)
    assert manifest.capture_id == result.manifest.capture_id
    codes = {p.product_id: p.code for p in products}
    assert codes[1] == "0012000504051"
    assert codes[2] == "000078912345"

    versions_text = (capture_dir / "product_versions.jsonl").read_text(encoding="utf-8")
    records = [json.loads(line) for line in versions_text.splitlines() if line.strip()]
    assert len(records) == 2
    assert records[0]["source_url"] == "https://world.openfoodfacts.org/product/0012000504051"
    assert records[0]["license"] == "ODbL-1.0"


def test_capture_detects_inconsistent_read_on_mid_read_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = _create_mini_sqlite(tmp_path / "state.sqlite3")
    capture_dir = tmp_path / "captures"

    calls = {"count": 0}
    real_sha = hashlib.sha256(db_path.read_bytes()).hexdigest()

    def changing_sha(_path: Path) -> str:
        calls["count"] += 1
        return real_sha if calls["count"] == 1 else ("f" * 64)

    monkeypatch.setattr("services.ml.matching.captures._sha256_file", changing_sha)

    with pytest.raises(CaptureConsistencyError) as exc_info:
        capture_cohort_snapshot(
            db_path,
            capture_dir=capture_dir,
            as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
        )
    assert exc_info.value.code == "inconsistent_source_read"
    assert not (capture_dir / "capture_manifests.jsonl").exists()


def test_capture_unchanged_source_is_idempotent(tmp_path: Path) -> None:
    db_path = _create_mini_sqlite(tmp_path / "state.sqlite3")
    capture_dir = tmp_path / "captures"

    first = capture_cohort_snapshot(
        db_path,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )
    second = capture_cohort_snapshot(
        db_path,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 8, 1, 0, tzinfo=UTC),
    )

    assert first.idempotent_replay is False
    assert second.idempotent_replay is True
    assert second.new_versions_added == 0
    assert second.capture_sha256 == first.capture_sha256

    version_lines = [
        line
        for line in (capture_dir / "product_versions.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    manifest_lines = [
        line
        for line in (capture_dir / "capture_manifests.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    assert len(version_lines) == 2
    assert len(manifest_lines) == 1


def test_dec2_repackaged_today_does_not_fabricate_prospective_availability(
    tmp_path: Path,
) -> None:
    dec2_ts = "2026-12-02T23:29:16.300139+00:00"
    dec2_db = _create_mini_sqlite(
        tmp_path / "dec2.sqlite3",
        downloaded_at=dec2_ts,
        source_last_synced="2026-12-02T12:00:00Z",
    )
    capture_dir = tmp_path / "captures"

    res1 = capture_cohort_snapshot(
        dec2_db,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )
    assert res1.manifest.captured_at == datetime(2026, 12, 7, 1, 0, tzinfo=UTC)
    assert res1.manifest.source_fetched_at == datetime(2026, 12, 2, 23, 29, 16, 300139, tzinfo=UTC)

    # Repackage identical product facts in a newer SQLite with later downloaded_at and sync time.
    repackaged_db = _create_mini_sqlite(
        tmp_path / "repackaged.sqlite3",
        downloaded_at="2026-12-07T00:00:00+00:00",
        source_last_synced="2026-12-07T00:00:00Z",
    )
    res2 = capture_cohort_snapshot(
        repackaged_db,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 7, 2, 0, tzinfo=UTC),
    )
    assert res2.new_versions_added == 0

    _, products = load_capture_products(capture_dir, capture_id=res2.manifest.capture_id)
    for prod in products:
        assert prod.available_at == datetime(2026, 12, 2, 23, 29, 16, 300139, tzinfo=UTC)

    # Cutoff after Dec 2 must reject these products as pre-cutoff rather than prospective.
    labels_path = Path("services/ml/matching/pilot_labels.v1.jsonl")
    if labels_path.is_file():
        from services.ml.matching.frozen_scoring import DEFAULT_FROZEN_BUNDLE_PATH

        prosp_manifest = build_prospective_manifest(
            manifest_id="test-cutoff",
            source_state_sha256="a" * 64,
            bundle_path=DEFAULT_FROZEN_BUNDLE_PATH,
            pilot_labels_path=labels_path,
            created_at=datetime(2026, 12, 5, 0, 0, tzinfo=UTC),
            cutoff_at=datetime(2026, 12, 5, 0, 0, tzinfo=UTC),
        )
        with pytest.raises(ProspectiveEvaluationError) as exc_info:
            validate_prospective_exclusions(
                prosp_manifest,
                products=products,
                events=(),
                prospective_state_sha256=res2.manifest.source_state_sha256,
            )
        assert exc_info.value.code == "pre_cutoff_product_capture"


def test_unknown_source_availability_remains_none(tmp_path: Path) -> None:
    db_path = _create_mini_sqlite(
        tmp_path / "unknown_avail.sqlite3",
        downloaded_at=None,
        provider_last_modified=None,
    )
    capture_dir = tmp_path / "captures"

    res = capture_cohort_snapshot(
        db_path,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )
    assert res.manifest.source_fetched_at is None
    assert res.manifest.source_provider_last_modified is None

    _, products = load_capture_products(capture_dir)
    assert all(p.available_at is None for p in products)

    rows = [
        json.loads(line)
        for line in (capture_dir / "product_versions.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    assert all(row["first_known_available_at"] is None for row in rows)
    assert all(row["source_fetched_at"] is None for row in rows)


def test_changed_quantity_retains_prior_version_and_emits_candidate(tmp_path: Path) -> None:
    capture_dir = tmp_path / "captures"
    db1 = _create_mini_sqlite(
        tmp_path / "state1.sqlite3",
        downloaded_at="2026-12-02T23:29:16Z",
        product1_qty="16.9 fl oz",
    )
    db2 = _create_mini_sqlite(
        tmp_path / "state2.sqlite3",
        downloaded_at="2026-12-06T20:45:14Z",
        product1_qty="15.5 fl oz",
    )

    res1 = capture_cohort_snapshot(
        db1,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 3, 0, 0, tzinfo=UTC),
    )
    res2 = capture_cohort_snapshot(
        db2,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 7, 0, 0, tzinfo=UTC),
    )

    assert res1.new_versions_added == 2
    assert res2.new_versions_added == 1
    assert res2.total_retained_versions == 3

    candidates = list_quantity_change_candidates(capture_dir)
    assert len(candidates) == 1
    cand = candidates[0]
    assert cand.product_id == 1
    assert cand.code == "0012000504051"
    assert cand.status == "metadata_change_candidate"
    assert cand.is_verified_shrinkflation is False
    assert cand.previous_quantity_raw == "16.9 fl oz"
    assert cand.current_quantity_raw == "15.5 fl oz"

    _, products_v1 = load_capture_products(capture_dir, capture_id=res1.manifest.capture_id)
    _, products_v2 = load_capture_products(capture_dir, capture_id=res2.manifest.capture_id)
    assert {p.product_id: p.quantity_raw for p in products_v1}[1] == "16.9 fl oz"
    assert {p.product_id: p.quantity_raw for p in products_v2}[1] == "15.5 fl oz"


def test_workflow_artifact_restore_retains_prior_quantity_versions(tmp_path: Path) -> None:
    workflow = (Path(__file__).parents[1] / ".github/workflows/daily_crawl.yml").read_text("utf-8")
    state_step = workflow.split("name: open-prices-state", 1)[1].split("      - name:", 1)[0]
    paths = re.search(r"(?m)^          path: \|\n((?:            .+\n)+)", state_step)
    assert paths is not None, "State recovery must include the capture ledger beside SQLite"
    upload_paths = [line.strip() for line in paths[1].splitlines()]
    assert set(upload_paths) == {
        "data/open_prices/state.sqlite3", "data/open_prices/matching/captures/"
    }
    assert "--name open-prices-state --dir data/open_prices" in workflow

    runner1 = tmp_path / "runner1"
    state_root = runner1 / "data/open_prices"
    state_root.mkdir(parents=True)
    db1 = _create_mini_sqlite(state_root / "state.sqlite3", product1_qty="16.9 fl oz")
    capture_dir = state_root / "matching/captures"
    first = capture_cohort_snapshot(
        db1, capture_dir=capture_dir, as_of=datetime(2026, 12, 3, tzinfo=UTC)
    )
    restored_root = tmp_path / "runner2/data/open_prices"
    restored_root.mkdir(parents=True)
    # Artifact paths are relative to their common data/open_prices root.
    for upload in upload_paths:
        relative = Path(upload).relative_to("data/open_prices")
        source, target = state_root / relative, restored_root / relative
        if source.is_dir():
            shutil.copytree(source, target)
        else:
            shutil.copy2(source, target)
    db2 = _create_mini_sqlite(
        restored_root / "state.sqlite3", downloaded_at="2026-12-06T20:45:14Z",
        product1_qty="15.5 fl oz",
    )
    restored_captures = restored_root / "matching/captures"
    second = capture_cohort_snapshot(
        db2, capture_dir=restored_captures, as_of=datetime(2026, 12, 7, tzinfo=UTC)
    )
    assert second.new_versions_added == 1
    _, old_products = load_capture_products(restored_captures, capture_id=first.manifest.capture_id)
    assert next(p.quantity_raw for p in old_products if p.product_id == 1) == "16.9 fl oz"
    change = list_quantity_change_candidates(restored_captures)[0]
    assert change.previous_quantity_raw == "16.9 fl oz"
    assert change.current_quantity_raw == "15.5 fl oz"
    assert change.is_verified_shrinkflation is False


def test_retention_policy_bounds_manifests_and_versions(tmp_path: Path) -> None:
    capture_dir = tmp_path / "captures"
    policy = RetentionPolicy(
        max_capture_manifests=2,
        max_versions_per_product=2,
        max_total_versions=4,
    )
    for idx, qty in enumerate(["12 fl oz", "14 fl oz", "16 fl oz"], start=1):
        db = _create_mini_sqlite(
            tmp_path / f"state_{idx}.sqlite3",
            downloaded_at=f"2026-12-0{idx}T12:00:00Z",
            product1_qty=qty,
        )
        res = capture_cohort_snapshot(
            db,
            capture_dir=capture_dir,
            as_of=datetime(2026, 12, idx, 18, 0, tzinfo=UTC),
            retention_policy=policy,
        )
    assert res.total_retained_manifests == 2
    assert res.total_retained_versions <= 4

    manifest, products = load_capture_products(capture_dir)
    assert manifest.capture_id == res.manifest.capture_id
    assert {p.product_id: p.quantity_raw for p in products}[1] == "16 fl oz"

    # Coverage start pruning drops older manifests cleanly.
    policy_cutoff = RetentionPolicy(
        max_capture_manifests=10,
        max_versions_per_product=10,
        max_total_versions=100,
        coverage_start_at=datetime(2026, 12, 3, 0, 0, tzinfo=UTC),
    )
    db4 = _create_mini_sqlite(
        tmp_path / "state_4.sqlite3",
        downloaded_at="2026-12-04T12:00:00Z",
        product1_qty="20 fl oz",
    )
    res4 = capture_cohort_snapshot(
        db4,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 4, 18, 0, tzinfo=UTC),
        retention_policy=policy_cutoff,
    )
    assert res4.total_retained_manifests == 2
    assert load_capture_manifest(capture_dir).capture_id == res4.manifest.capture_id


def test_real_dec2_and_dec6_sqlite_capture_comparison(tmp_path: Path) -> None:
    dec2_path = Path("data/open_prices/state.sqlite3")
    dec6_path = Path("data/open_prices/remote_47699540465/state.sqlite3")
    if not dec2_path.is_file() or not dec6_path.is_file():
        pytest.skip("Local Dec 2 or Dec 6 Open Prices SQLite snapshots are absent.")

    dec2_sha_before = hashlib.sha256(dec2_path.read_bytes()).hexdigest()
    dec6_sha_before = hashlib.sha256(dec6_path.read_bytes()).hexdigest()
    capture_dir = tmp_path / "real_captures"

    cap_dec2 = capture_cohort_snapshot(
        dec2_path,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 7, 1, 0, tzinfo=UTC),
    )
    cap_dec2_replay = capture_cohort_snapshot(
        dec2_path,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 7, 1, 5, tzinfo=UTC),
    )
    cap_dec6 = capture_cohort_snapshot(
        dec6_path,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 7, 1, 10, tzinfo=UTC),
    )

    assert hashlib.sha256(dec2_path.read_bytes()).hexdigest() == dec2_sha_before
    assert hashlib.sha256(dec6_path.read_bytes()).hexdigest() == dec6_sha_before

    assert cap_dec2.manifest.source_state_sha256 == (
        "a8caa09b1a2331e2727bae66f198af3b94d766b4e112a638ff31c8b7a61b1313"
    )
    assert cap_dec2.manifest.cohort_products_named_branded == 1595
    assert cap_dec2_replay.idempotent_replay is True
    assert cap_dec2_replay.new_versions_added == 0

    assert cap_dec6.manifest.source_state_sha256 == (
        "a9a4c4e11de9d0255aa872160d94ebe64cefa86ca061bc30b66c08a125987904"
    )
    assert cap_dec6.manifest.cohort_products_named_branded == 1600
    assert cap_dec6.idempotent_replay is False
    assert cap_dec6.new_versions_added > 0
    assert cap_dec6.manifest.source_fetched_at is not None
    assert cap_dec2.manifest.source_fetched_at is not None
    assert cap_dec6.manifest.source_fetched_at > cap_dec2.manifest.source_fetched_at

    # Real metadata change candidate (product 1081953 quantity_raw casing update) is tracked.
    changes = list_quantity_change_candidates(capture_dir)
    assert any(c.product_id == 1081953 and not c.is_verified_shrinkflation for c in changes)
    # Leading-zero codes are preserved intact in real capture products.
    _, dec6_products = load_capture_products(capture_dir)
    assert sum(1 for p in dec6_products if p.code.startswith("0")) > 1500
    # Unchanged Dec 2 products retain their earliest Dec 2 availability in Dec 6 capture.
    dec6_by_id = {p.product_id: p for p in dec6_products}
    unchanged_pid = next(
        p.product_id
        for p in dec6_products
        if p.available_at == cap_dec2.manifest.source_fetched_at
    )
    assert dec6_by_id[unchanged_pid].available_at == cap_dec2.manifest.source_fetched_at
    # Added products first seen in Dec 6 get Dec 6 availability.
    _, dec2_products = load_capture_products(capture_dir, capture_id=cap_dec2.manifest.capture_id)
    added_ids = {p.product_id for p in dec6_products} - {p.product_id for p in dec2_products}
    assert len(added_ids) == 5
    for added_pid in added_ids:
        assert dec6_by_id[added_pid].available_at == cap_dec6.manifest.source_fetched_at


def test_per_row_product_snapshot_clock_prevents_latest_snapshot_bleed(tmp_path: Path) -> None:
    db_path = _create_mini_sqlite(
        tmp_path / "mixed_snapshots.sqlite3",
        downloaded_at="2026-12-01T00:00:00+00:00",
    )
    conn = sqlite3.connect(db_path)
    newer_sha = "c" * 64
    conn.execute(
        "INSERT INTO source_snapshots VALUES (?, ?, ?)",
        (
            "products",
            newer_sha,
            json.dumps({"kind": "products", "downloaded_at": "2026-12-10T00:00:00+00:00"}),
        ),
    )
    # Attach product 2 to the newer snapshot while leaving product 1 on the older snapshot.
    conn.execute(
        "UPDATE current_records SET snapshot = ? WHERE kind='products' AND record_key='2'",
        (newer_sha,),
    )
    conn.commit()
    conn.close()

    capture_dir = tmp_path / "captures"
    capture_cohort_snapshot(
        db_path,
        capture_dir=capture_dir,
        as_of=datetime(2026, 12, 10, 1, 0, tzinfo=UTC),
    )
    _, captured = load_capture_products(capture_dir)
    captured_by_id = {p.product_id: p for p in captured}
    assert captured_by_id[1].available_at == datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
    assert captured_by_id[2].available_at == datetime(2026, 12, 10, 0, 0, tzinfo=UTC)
