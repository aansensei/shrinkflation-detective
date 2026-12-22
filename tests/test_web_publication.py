"""A release must contain exported prices, EN/VI basePath routes and traceable provenance."""

import hashlib
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from services.ingestion.quantity_evidence import export_quantity_evidence
from services.ingestion.web_catalog import write_catalog
from services.ingestion.web_publication import (
    PUBLIC_ROUTES,
    ReleaseManifest,
    build_release_manifest,
    main,
    verify_release_manifest_file,
    verify_web_export,
    write_release_manifest,
)
from services.ml.matching.frozen_scoring import (
    DEFAULT_FROZEN_BUNDLE_PATH,
    load_and_verify_frozen_bundle,
)
from services.ml.matching.schema import MatchingQueueArtifact
from tests.test_web_catalog import NOW
from tests.test_web_catalog import state as build_state


@pytest.fixture
def publication(tmp_path):
    snapshot = tmp_path / "open-prices.json"
    catalog = write_catalog(state(tmp_path), snapshot, NOW)
    site = tmp_path / "site"
    (site / "data").mkdir(parents=True)
    (site / "data/open-prices.json").write_bytes(snapshot.read_bytes())
    (site / "_next/static/chunks/app/(en)/products/[id]").mkdir(parents=True)
    (site / "_next/static/chunks/app/(en)/products/[id]/page-abc.js").write_text(
        "// chunk", encoding="utf-8"
    )
    (site / "_next/static/css").mkdir(parents=True)
    (site / "_next/static/css/app.css").write_text("body{}", encoding="utf-8")
    for route in PUBLIC_ROUTES:
        page = site / route / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(
            "<!doctype html>"
            '<link rel="stylesheet" href="/shrinkflation-detective/_next/static/css/app.css">'
            '<script src="/shrinkflation-detective/_next/static/chunks/'
            'app/(en)/products/%5Bid%5D/page-abc.js"></script>'
            '<a href="/shrinkflation-detective/vi/shop/">VI Shop</a>'
            "<title>Recorded prices</title>",
            encoding="utf-8",
        )
    return snapshot, site, catalog


def state(tmp_path):
    return build_state(tmp_path)


def test_release_preserves_exported_observations_and_source_bytes(publication):
    snapshot, site, catalog = publication
    before = snapshot.read_bytes()
    assert verify_web_export(snapshot, site, base_path="/shrinkflation-detective") == catalog
    assert snapshot.read_bytes() == before


def test_release_quantity_evidence_is_bound_to_snapshot_and_unchanged_source(publication, tmp_path):
    snapshot, site, _ = publication
    evidence = tmp_path / "quantity-evidence.json"
    artifact = export_quantity_evidence(output_path=evidence, snapshot_path=snapshot)
    deployed = site / "data/quantity-evidence.json"
    deployed.write_bytes(evidence.read_bytes())
    kwargs = dict(source_sha="a" * 40, collection_run_id="123", evidence_output=evidence)
    manifest = build_release_manifest(snapshot, site, **kwargs)
    assert manifest.quantity_evidence is not None
    assert manifest.quantity_evidence.registry_sha256 == artifact["registry_sha256"]
    assert manifest.quantity_evidence.sha256 == hashlib.sha256(evidence.read_bytes()).hexdigest()
    output = site / "data/release-manifest.json"
    write_release_manifest(output, manifest, site)
    verify_release_manifest_file(output, site, require_traceability=False)
    inconsistent = manifest.model_copy(deep=True)
    inconsistent.quantity_evidence.registry_sha256 = "0" * 64
    write_release_manifest(output, inconsistent, site)
    with pytest.raises(ValueError, match="provenance"):
        verify_release_manifest_file(output, site, require_traceability=False)
    with pytest.raises(ValueError, match="SQLite"):
        write_release_manifest(tmp_path / "state.sqlite3", manifest, site)
    artifact["cases"][0]["after"]["quantity"] = "99999"
    evidence.write_text(json.dumps(artifact), encoding="utf-8")
    deployed.write_bytes(evidence.read_bytes())
    with pytest.raises(ValueError, match="differs"):
        build_release_manifest(snapshot, site, **kwargs)


def test_release_rejects_missing_or_substituted_prices(publication):
    snapshot, site, _ = publication
    published = site / "data/open-prices.json"
    published.unlink()
    with pytest.raises(ValueError, match="snapshot"):
        verify_web_export(snapshot, site)
    document = json.loads(snapshot.read_text(encoding="utf-8"))
    document["observations"][0]["price"] = "999.00"
    published.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError, match="snapshot"):
        verify_web_export(snapshot, site)


def test_release_rejects_an_empty_snapshot(publication):
    snapshot, site, catalog = publication
    empty = catalog.model_copy(update={"observations": []}).model_dump_json()
    snapshot.write_text(empty, encoding="utf-8")
    (site / "data/open-prices.json").write_text(empty, encoding="utf-8")
    with pytest.raises(ValueError, match="observations"):
        verify_web_export(snapshot, site)


@pytest.mark.parametrize("route", PUBLIC_ROUTES)
def test_release_requires_all_english_and_vietnamese_routes(publication, route):
    snapshot, site, _ = publication
    (site / route / "index.html").unlink()
    with pytest.raises(ValueError, match="public route"):
        verify_web_export(snapshot, site)


def test_release_rejects_a_sample_catalog(publication):
    snapshot, site, _ = publication
    document = json.loads(snapshot.read_text(encoding="utf-8"))
    document["is_sample"] = True
    snapshot.write_text(json.dumps(document), encoding="utf-8")
    (site / "data/open-prices.json").write_bytes(snapshot.read_bytes())
    with pytest.raises(ValueError):
        verify_web_export(snapshot, site)


def test_release_rejects_a_catalog_without_comparable_histories(publication):
    snapshot, site, catalog = publication
    history = catalog.history.model_copy(update={"series": []})
    empty = catalog.model_copy(update={"history": history}).model_dump_json()
    snapshot.write_text(empty, encoding="utf-8")
    (site / "data/open-prices.json").write_text(empty, encoding="utf-8")
    with pytest.raises(ValueError, match="histories"):
        verify_web_export(snapshot, site)


def test_base_path_verification_rejects_unprefixed_missing_or_escaping_refs(publication):
    snapshot, site, _ = publication
    shop_page = site / "shop/index.html"
    original_html = shop_page.read_text(encoding="utf-8")

    shop_page.write_text('<script src="/_next/static/app.js"></script>', encoding="utf-8")
    with pytest.raises(ValueError, match="without basePath"):
        verify_web_export(snapshot, site, base_path="/shrinkflation-detective")

    shop_page.write_text(
        '<script src="/shrinkflation-detective/_next/static/missing.js"></script>',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="missing static target"):
        verify_web_export(snapshot, site, base_path="/shrinkflation-detective")

    shop_page.write_text(
        '<a href="/shrinkflation-detective/../../etc/passwd">bad</a>',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="escapes site root"):
        verify_web_export(snapshot, site, base_path="/shrinkflation-detective")

    shop_page.write_text(original_html, encoding="utf-8")
    verify_web_export(snapshot, site, base_path="/shrinkflation-detective")


def test_release_manifest_binds_source_collection_and_snapshot_bytes(publication, tmp_path):
    snapshot, site, catalog = publication
    manifest_path = site / "data/release-manifest.json"
    expected_sha = hashlib.sha256(snapshot.read_bytes()).hexdigest()
    state_sha = "b" * 64
    artifact_digest = "sha256:" + ("c" * 64)

    manifest = build_release_manifest(
        snapshot,
        site,
        source_sha="fc41e650fe80209349e531894822edbe36b63100",
        source_ref="main",
        repository="aansensei/shrinkflation-detective",
        publication_run_id="47567194942",
        publication_event="workflow_run",
        collection_run_id="47567065332",
        collection_run_sha="fc41e650fe80209349e531894822edbe36b63100",
        collection_artifact_id="15952955222",
        collection_artifact_digest=artifact_digest,
        collection_state_sha256=state_sha,
        base_path="/shrinkflation-detective",
        require_traceability=True,
        published_at=NOW,
    )
    write_release_manifest(manifest_path, manifest, site)

    loaded = ReleaseManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    assert loaded.source_sha == "fc41e650fe80209349e531894822edbe36b63100"
    assert loaded.collection.run_id == "47567065332"
    assert loaded.collection.artifact_digest == artifact_digest
    assert loaded.collection.state_sha256 == state_sha
    assert loaded.snapshot.sha256 == expected_sha
    assert loaded.snapshot.published_observations == len(catalog.observations)
    assert loaded.snapshot.history_series == len(catalog.history.series)

    # Mutating deployed snapshot bytes after manifest generation must fail write check.
    (site / "data/open-prices.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="does not match deployed bytes"):
        write_release_manifest(manifest_path, manifest, site)


def test_release_manifest_requires_traceability_fields(publication):
    snapshot, site, _ = publication
    with pytest.raises(ValueError, match="source_sha"):
        build_release_manifest(
            snapshot,
            site,
            source_sha="not-a-sha",
            collection_run_id="47567065332",
            collection_state_sha256="a" * 64,
            require_traceability=True,
        )
    with pytest.raises(ValueError, match="collection_run_id"):
        build_release_manifest(
            snapshot,
            site,
            source_sha="fc41e65",
            collection_run_id="bad-id",
            collection_state_sha256="a" * 64,
            require_traceability=True,
        )
    with pytest.raises(ValueError, match="collection_artifact_digest"):
        build_release_manifest(
            snapshot,
            site,
            source_sha="fc41e65",
            collection_run_id="47567065332",
            require_traceability=True,
        )


def test_cli_writes_traceable_manifest_into_site(publication, monkeypatch):
    snapshot, site, _ = publication
    manifest_path = site / "data/release-manifest.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "web_publication",
            "--snapshot",
            str(snapshot),
            "--site",
            str(site),
            "--base-path",
            "/shrinkflation-detective",
            "--manifest",
            str(manifest_path),
            "--source-sha",
            "fc41e650fe80209349e531894822edbe36b63100",
            "--repository",
            "aansensei/shrinkflation-detective",
            "--collection-run-id",
            "47567065332",
            "--collection-state-sha256",
            "d" * 64,
            "--require-traceability",
        ],
    )
    assert main() == 0
    assert manifest_path.is_file()


def test_release_verifies_matching_queue_ready_and_unavailable_states(publication, tmp_path):
    snapshot, site, _ = publication
    verified_bundle = load_and_verify_frozen_bundle(DEFAULT_FROZEN_BUNDLE_PATH)
    b = verified_bundle.bundle
    preview = json.loads(
        Path("services/ml/matching/sample_queue_preview.v1.json").read_text(encoding="utf-8")
    )
    state_sha = "e" * 64
    preview["generated_at"] = NOW.isoformat()
    # The manifest verifier reads the wall clock, so the ready queue expires relative to it.
    preview["expires_at"] = (datetime.now(UTC) + timedelta(days=14)).isoformat()
    preview["source_state_sha256"] = state_sha
    preview["capture_id"] = "cap-20261206T204514Z-test"
    preview["capture_sha256"] = "1" * 64
    preview["bundle_id"] = b.bundle_id
    preview["bundle_sha256"] = verified_bundle.bundle_file_sha256
    preview["model_parameters_sha256"] = b.model_parameters_sha256
    preview["feature_version"] = b.feature_version
    preview["feature_schema_sha256"] = b.feature_schema_sha256
    preview["feature_implementation_sha256"] = b.provenance.feature_implementation_sha256
    preview["model_version"] = b.model_version
    preview["score_kind"] = b.score_kind
    preview["threshold_scale"] = b.threshold_scale
    preview["cohort_coverage"] = {
        "total_active_products": 100,
        "cohort_products_named_branded": 20,
        "distinct_families": 5,
        "eligible_candidates_total": len(preview["items"]),
        "unreviewed_candidates_in_queue": len(preview["items"]),
        "inspected_pilot_in_queue": 0,
    }
    for item in preview["items"]:
        item["pilot_pair_status"] = "unreviewed_candidate"
    MatchingQueueArtifact.model_validate(preview)

    queue_out = tmp_path / "matching-queue.json"
    queue_out.write_text(json.dumps(preview, indent=2) + "\n", encoding="utf-8")
    deployed_q = site / "matching-queue.json"
    deployed_q.write_bytes(queue_out.read_bytes())

    manifest = build_release_manifest(
        snapshot,
        site,
        source_sha="a" * 40,
        collection_run_id="123",
        collection_state_sha256=state_sha,
        queue_output=queue_out,
        queue_bundle=DEFAULT_FROZEN_BUNDLE_PATH,
        published_at=NOW,
    )
    assert manifest.matching_queue is not None
    assert manifest.matching_queue.availability == "ready"
    assert manifest.matching_queue.bundle_sha256 == verified_bundle.bundle_file_sha256
    manifest_path = site / "data/release-manifest.json"
    write_release_manifest(manifest_path, manifest, site)
    verify_release_manifest_file(manifest_path, site, require_traceability=False)

    # Expired ready queue must fail publication validation.
    expired = dict(preview)
    expired["generated_at"] = (NOW - timedelta(days=15)).isoformat()
    expired["expires_at"] = (NOW - timedelta(hours=1)).isoformat()
    queue_out.write_text(json.dumps(expired), encoding="utf-8")
    deployed_q.write_bytes(queue_out.read_bytes())
    with pytest.raises(ValueError, match="expired"):
        build_release_manifest(
            snapshot,
            site,
            source_sha="a" * 40,
            collection_run_id="123",
            collection_state_sha256=state_sha,
            queue_output=queue_out,
            queue_bundle=DEFAULT_FROZEN_BUNDLE_PATH,
            published_at=NOW,
        )

    # Ready queue missing provenance must fail publication validation.
    no_prov = dict(preview)
    del no_prov["bundle_sha256"]
    queue_out.write_text(json.dumps(no_prov), encoding="utf-8")
    deployed_q.write_bytes(queue_out.read_bytes())
    with pytest.raises(ValueError, match="missing required capture or bundle provenance"):
        build_release_manifest(
            snapshot,
            site,
            source_sha="a" * 40,
            collection_run_id="123",
            collection_state_sha256=state_sha,
            queue_output=queue_out,
            published_at=NOW,
        )

    # Explicit unavailability payload is accepted with recorded reason.
    unavail = {
        "schema_version": 1,
        "availability": "unavailable",
        "reason": "stale_capture",
        "details": "Capture older than threshold.",
        "cohort": "US:en:beverages",
        "generated_at": NOW.isoformat(),
    }
    queue_out.write_text(json.dumps(unavail), encoding="utf-8")
    deployed_q.write_bytes(queue_out.read_bytes())
    unavail_manifest = build_release_manifest(
        snapshot,
        site,
        source_sha="a" * 40,
        collection_run_id="123",
        collection_state_sha256=state_sha,
        queue_output=queue_out,
        published_at=NOW,
    )
    assert unavail_manifest.matching_queue is not None
    assert unavail_manifest.matching_queue.availability == "unavailable"
    assert unavail_manifest.matching_queue.unavailable_reason == "stale_capture"


def test_bare_root_link_fails_base_path_verification(publication):
    snapshot, site, _ = publication
    (site / "index.html").write_text('<html><a href="/">Home</a></html>', encoding="utf-8")
    with pytest.raises(ValueError, match="without basePath"):
        verify_web_export(snapshot, site, base_path="/shrinkflation-detective")


def test_public_routes_cover_all_static_app_pages_and_ci_route_check():
    required = {"method", "vi/method", "shop/tools", "vi/shop/tools", "lab", "vi/lab"}
    assert required.issubset(set(PUBLIC_ROUTES))

    app_dir = Path("apps/web/src/app")
    discovered: set[str] = set()
    for root, prefix in ((app_dir / "(en)", ""), (app_dir / "vi", "vi")):
        for page in root.rglob("page.tsx"):
            rel = page.parent.relative_to(root).as_posix()
            if "[" in rel:
                continue
            route = prefix if rel == "." else (f"{prefix}/{rel}" if prefix else rel)
            discovered.add(route)

    assert discovered == set(PUBLIC_ROUTES)

    ci_text = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")
    for route in PUBLIC_ROUTES:
        assert f'"{route}"' in ci_text


def _release(snapshot, site):
    return build_release_manifest(
        snapshot, site, source_sha="fc41e650fe80209349e531894822edbe36b63100",
        collection_run_id="47567065332", collection_state_sha256="b" * 64,
        base_path="/shrinkflation-detective", published_at=NOW,
    )


def test_release_manifest_binds_the_study_and_precision_files(publication):
    snapshot, site, _ = publication
    assert _release(snapshot, site).research is None
    study = site / "data/package-size-study.json"
    precision = site / "data/package-size-precision.json"
    study.write_text('{"fixture": "study"}', encoding="utf-8")
    precision.write_text('{"schema_version": 1, "status": "unmeasured"}', encoding="utf-8")
    manifest = _release(snapshot, site)
    assert manifest.research is not None
    assert manifest.research.package_size_study.sha256 == hashlib.sha256(
        study.read_bytes()
    ).hexdigest()
    manifest_path = site / "data/release-manifest.json"
    write_release_manifest(manifest_path, manifest, site)
    verify_release_manifest_file(manifest_path, site, require_traceability=False)

    precision.write_text('{"schema_version": 1, "status": "measured"}', encoding="utf-8")
    with pytest.raises(ValueError, match="package_size_precision does not match"):
        verify_release_manifest_file(manifest_path, site, require_traceability=False)
    with pytest.raises(ValueError, match="package_size_precision does not match"):
        write_release_manifest(manifest_path, manifest, site)


def test_release_requires_the_study_and_precision_files_to_ship_together(publication):
    snapshot, site, _ = publication
    (site / "data/package-size-study.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="must ship together"):
        _release(snapshot, site)


def _distribution(generated_at, state_sha, **changes):
    artifact = {
        "schema_version": 1, "as_of": generated_at.isoformat(), "state_sha256": state_sha,
        "series": 3, "gap_pairs": 2,
        "longest_run_bins": [{"min_days": 1, "max_days": 1, "count": 3}],
        "gap_bins": [{"min_days": 2, "max_days": None, "count": 2}],
    }
    artifact.update(changes)
    return json.dumps(artifact)


def test_release_binds_the_forecast_distribution_to_snapshot_and_collection_state(publication):
    snapshot, site, catalog = publication
    path = site / "data/forecast-feasibility-distribution.json"
    assert _release(snapshot, site).forecast_distribution is None

    path.write_text(_distribution(catalog.generated_at, "b" * 64), encoding="utf-8")
    manifest = _release(snapshot, site)
    assert manifest.forecast_distribution is not None
    manifest_path = site / "data/release-manifest.json"
    write_release_manifest(manifest_path, manifest, site)
    verify_release_manifest_file(manifest_path, site, require_traceability=False)

    path.write_text(
        _distribution(catalog.generated_at, "b" * 64, series=4), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="does not match deployed bytes"):
        verify_release_manifest_file(manifest_path, site, require_traceability=False)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"state_sha256": "c" * 64}, "state_sha256"),
        ({"as_of": "2020-01-01T00:00:00+00:00"}, "as_of"),
        ({"series": 9}, "does not sum"),
        ({"gap_pairs": 9}, "does not sum"),
    ],
)
def test_release_rejects_an_inconsistent_forecast_distribution(publication, changes, message):
    snapshot, site, catalog = publication
    (site / "data/forecast-feasibility-distribution.json").write_text(
        _distribution(catalog.generated_at, "b" * 64, **changes), encoding="utf-8"
    )
    with pytest.raises(ValueError, match=message):
        _release(snapshot, site)


def _study_and_design(site, **design_changes):
    study = {
        "headline": {"total_reductions": 5, "total_enlargements": 3},
        "provenance": {"verification_sample_size": 4},
    }
    design = {
        "schema_version": 1, "manifest_sha256": "a" * 64, "population_size": 8, "sample_size": 4,
        "strata": [{"label": "x", "population": 5, "sample": 2},
                   {"label": "y", "population": 3, "sample": 2}],
    }
    design.update(design_changes)
    (site / "data/package-size-study.json").write_text(json.dumps(study), encoding="utf-8")
    (site / "data/package-size-precision.json").write_text(
        '{"schema_version": 1, "status": "unmeasured"}', encoding="utf-8"
    )
    (site / "data/package-size-sample-design.json").write_text(
        json.dumps(design), encoding="utf-8"
    )


def test_release_binds_the_sample_design_to_the_study_totals(publication):
    snapshot, site, _ = publication
    _study_and_design(site)
    manifest = _release(snapshot, site)
    assert manifest.research is not None
    assert manifest.research.package_size_sample_design is not None
    manifest_path = site / "data/release-manifest.json"
    write_release_manifest(manifest_path, manifest, site)
    verify_release_manifest_file(manifest_path, site, require_traceability=False)

    design_file = site / "data/package-size-sample-design.json"
    design_file.write_text(design_file.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="package_size_sample_design does not match"):
        verify_release_manifest_file(manifest_path, site, require_traceability=False)


@pytest.mark.parametrize(
    "changes",
    [
        {"population_size": 9},
        {"sample_size": 5},
        {"manifest_sha256": "xyz"},
        {"strata": [{"label": "x", "population": 5, "sample": 2},
                    {"label": "y", "population": 3, "sample": 9}]},
    ],
)
def test_release_rejects_a_sample_design_that_disagrees_with_the_study(publication, changes):
    snapshot, site, _ = publication
    _study_and_design(site, **changes)
    with pytest.raises(ValueError, match="sample design does not match the study"):
        _release(snapshot, site)


def test_release_binds_the_combined_precision_file_when_present(publication):
    snapshot, site, _ = publication
    _study_and_design(site)
    assert _release(snapshot, site).research.package_size_precision_combined is None
    combined = site / "data/package-size-precision-combined.json"
    combined.write_text('{"schema_version": 1}', encoding="utf-8")
    manifest = _release(snapshot, site)
    assert manifest.research.package_size_precision_combined.sha256 == hashlib.sha256(
        combined.read_bytes()
    ).hexdigest()
    manifest_path = site / "data/release-manifest.json"
    write_release_manifest(manifest_path, manifest, site)
    verify_release_manifest_file(manifest_path, site, require_traceability=False)

    combined.write_text('{"schema_version": 2}', encoding="utf-8")
    with pytest.raises(ValueError, match="package_size_precision_combined does not match"):
        verify_release_manifest_file(manifest_path, site, require_traceability=False)
