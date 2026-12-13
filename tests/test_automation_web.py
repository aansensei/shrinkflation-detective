"""Live release checks reject stale, substituted and untraceable snapshots."""

import hashlib
import json
from datetime import timedelta
from unittest.mock import patch

import httpx
import pytest

from services.automation.web import check_site, main, validate_release
from services.ingestion.web_publication import build_release_manifest
from tests.test_web_catalog import NOW
from tests.test_web_publication import publication as publication


@pytest.fixture
def release(publication):
    path, site, _ = publication
    manifest = build_release_manifest(
        path,
        site,
        source_sha="a" * 40,
        collection_run_id="123",
        repository="aansensei/shrinkflation-detective",
        source_ref="main",
        publication_run_id="200",
        publication_event="push",
        collection_run_sha="b" * 40,
        collection_artifact_id="300",
        collection_state_sha256="c" * 64,
    ).model_dump(mode="json")
    manifest["published_at"] = NOW.isoformat()
    return manifest, path.read_bytes()


def test_healthy_current_and_superseding_release(release):
    manifest, raw = release
    assert validate_release(manifest, raw, now=NOW, expected_run_id="200") == "current"
    assert validate_release(manifest, raw, now=NOW, expected_run_id="199") == "superseded"


@pytest.mark.parametrize("fault", ["stale", "future", "digest", "sample", "empty", "older", "repo"])
def test_unhealthy_release_fails(release, fault):
    manifest, raw = release
    if fault in {"stale", "future"}:
        manifest["published_at"] = (
            NOW + timedelta(hours=-73 if fault == "stale" else 1)
        ).isoformat()
    elif fault == "digest":
        raw += b" "
    elif fault in {"sample", "empty"}:
        doc = json.loads(raw)
        if fault == "sample":
            doc["is_sample"] = True
        else:
            doc["observations"] = []
        raw = json.dumps(doc).encode()
        manifest["snapshot"].update(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
    elif fault == "older":
        manifest["publication_run_id"] = "198"
    else:
        manifest["repository"] = "outside/repository"
    with pytest.raises(ValueError):
        validate_release(manifest, raw, now=NOW, expected_run_id="200")


def test_site_check_reads_both_bound_files_before_browser(release, tmp_path):
    manifest, raw = release
    paths = []

    def respond(request):
        assert request.method == "GET"
        paths.append(request.url.path)
        if request.url.path.endswith("release-manifest.json"):
            return httpx.Response(200, json=manifest)
        return httpx.Response(200, content=raw)

    client = httpx.Client(transport=httpx.MockTransport(respond))
    with (
        patch("services.automation.web.httpx.Client", return_value=client),
        patch("services.automation.web.datetime") as clock,
        patch("services.automation.web.browser_smoke", return_value=4) as browser,
    ):
        clock.now.return_value = NOW
        result = check_site(
            "https://example.test/project",
            expected_run_id="200",
            artifact_dir=tmp_path,
        )
    assert paths == ["/project/data/release-manifest.json", "/project/data/open-prices.json"]
    assert result["status"] == "passed"
    assert result["browser_contexts"] == 4
    browser.assert_called_once()


@pytest.mark.parametrize("recover", [False, True])
def test_cli_bounds_retries_and_preserves_health_report(tmp_path, monkeypatch, recover):
    monkeypatch.setattr("sys.argv", ["web", "--artifact-dir", str(tmp_path)])
    outcomes = [RuntimeError("unavailable"), RuntimeError("unavailable")]
    outcomes.append({"status": "passed"} if recover else RuntimeError("unavailable"))
    with (
        patch("services.automation.web.check_site", side_effect=outcomes) as check,
        patch("services.automation.web.time.sleep") as sleep,
    ):
        assert main() == (0 if recover else 1)
    assert check.call_count == 3
    assert sleep.call_count == 2
    report = json.loads((tmp_path / "web-health.json").read_text())
    assert report["status"] == ("passed" if recover else "failed")
