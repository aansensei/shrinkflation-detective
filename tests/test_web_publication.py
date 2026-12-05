"""A release must contain the actual exported prices and both shopping routes."""

import json

import pytest

from services.ingestion.web_catalog import write_catalog
from services.ingestion.web_publication import verify_web_export
from tests.test_web_catalog import NOW, state


@pytest.fixture
def publication(tmp_path):
    snapshot = tmp_path / "open-prices.json"
    catalog = write_catalog(state(tmp_path), snapshot, NOW)
    site = tmp_path / "site"
    (site / "data").mkdir(parents=True)
    (site / "data/open-prices.json").write_bytes(snapshot.read_bytes())
    for route in ("", "vi", "wall", "vi/wall", "history", "vi/history",
                  "macro-health", "vi/macro-health", "shop", "vi/shop", "examples", "vi/examples"):
        page = site / route / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("<!doctype html><title>Recorded prices</title>", encoding="utf-8")
    return snapshot, site, catalog


def test_release_preserves_exported_observations_and_source_bytes(publication):
    snapshot, site, catalog = publication
    before = snapshot.read_bytes()
    assert verify_web_export(snapshot, site) == catalog
    assert snapshot.read_bytes() == before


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


@pytest.mark.parametrize("route", ["", "vi", "wall", "vi/wall", "history", "vi/history",
                                  "macro-health", "vi/macro-health", "shop", "vi/shop"])
def test_release_requires_both_language_routes(publication, route):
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
