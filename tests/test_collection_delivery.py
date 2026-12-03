"""Collected data must survive storage failures and retain verifiable provenance."""

import csv
import gzip
import hashlib
import json
from types import SimpleNamespace

import httpx
import pytest

from scripts.configure_daily_collection import set_repository_secret
from scripts.fetch_reference_prices import audit
from services.ingestion.export_prices import envelope_rows, export_prices
from services.ingestion.kroger_client import KrogerClient, KrogerCredentials
from services.ingestion.run_daily_crawl import run_daily_crawl


def payload(price=4.0):
    return {
        "source": "kroger",
        "region": "kroger:001",
        "category": "snacks",
        "fetched_at": "2026-12-02T12:17:00+00:00",
        "products": [
            {
                "productId": "fixture-001",
                "description": "Fictional Pantry Oats",
                "items": [{"itemId": "item-1", "size": "16 oz", "price": {"regular": price}}],
            }
        ],
    }


def test_export_preserves_missing_prices_and_store_provenance(tmp_path):
    body = json.dumps(payload(None)).encode()
    digest = hashlib.sha256(body).hexdigest()
    folder = tmp_path / "raw/kroger/2026-12-02"
    folder.mkdir(parents=True)
    (folder / f"{digest}.json.gz").write_bytes(gzip.compress(body))
    summary = export_prices(tmp_path / "raw", tmp_path / "export")
    assert summary["exported_item_rows"] == 1
    assert summary["priced_item_rows"] == 0
    assert summary["sized_item_rows"] == 1
    with gzip.open(tmp_path / "export/prices.csv.gz", "rt", encoding="utf-8") as output:
        row = next(csv.DictReader(output))
    assert row["shelf_price"] == row["shelf_unit_price_base"] == ""
    assert row["region"] == "kroger:001" and row["currency"] == "USD"
    assert row["source_sha256"] == digest


def test_export_computes_price_from_the_collected_size():
    body = json.dumps(payload()).encode()
    row = envelope_rows(body, hashlib.sha256(body).hexdigest())[0]
    assert row["weight_normalized"] == pytest.approx(16 * 28.3495)
    assert row["shelf_unit_price_base"] == pytest.approx(4 / (16 * 28.3495))


def test_export_rejects_corrupt_or_unlocated_data():
    body = json.dumps(payload()).encode()
    with pytest.raises(ValueError, match="digest"):
        envelope_rows(body, "a" * 64)
    missing = payload()
    missing["region"] = "unknown"
    body = json.dumps(missing).encode()
    with pytest.raises(ValueError, match="timestamp and store"):
        envelope_rows(body, hashlib.sha256(body).hexdigest())


def test_raw_collection_survives_without_database(tmp_path, monkeypatch):
    monkeypatch.setenv("KROGER_LOCATION_IDS", "001")

    def handler(request):
        if request.url.path.endswith("token"):
            return httpx.Response(200, json={"access_token": "fixture-token"})
        return httpx.Response(200, json={"data": payload()["products"]})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = KrogerClient(KrogerCredentials("fixture-id", "fixture-secret"), http_client=http)
    try:
        assert run_daily_crawl(client, None, tmp_path) == 1
    finally:
        client.close()
    summary = json.loads((tmp_path / "run_summary.json").read_text())
    assert summary["status"] == "raw_only"
    assert summary["priced_products"] == 5
    assert summary["database_batches"] == 0
    assert len(list((tmp_path / "kroger").glob("*/*.json.gz"))) == 5


def test_secret_upload_uses_stdin_and_does_not_log_value(monkeypatch, capsys):
    calls = []

    def run(arguments, **kwargs):
        calls.append((arguments, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("scripts.configure_daily_collection.subprocess.run", run)
    set_repository_secret("gh", "owner/repo", "KROGER_CLIENT_SECRET", "fixture-secret")
    assert "fixture-secret" not in " ".join(calls[0][0])
    assert calls[0][1]["input"] == "fixture-secret"
    assert "fixture-secret" not in capsys.readouterr().out


def test_reference_audit_counts_actual_dates_and_invalid_prices(tmp_path):
    duckdb = pytest.importorskip("duckdb")
    path = tmp_path / "prices.parquet"
    with duckdb.connect() as connection:
        connection.execute(
            "CREATE TABLE observations AS SELECT * FROM (VALUES "
            "('shop-a', '2.0', TIMESTAMP '2024-01-09', 'Fictional Oats'), "
            "('shop-a', 'bad', TIMESTAMP '2024-01-10', 'Fictional Oats'), "
            "('shop-b', '3.0', TIMESTAMP '2024-01-10', 'Fictional Rice')) "
            "AS t(supermarket_name, price_gbp, capture_date, product_name)"
        )
        connection.execute("COPY observations TO ? (FORMAT PARQUET)", [str(path)])
    report = audit(path)
    assert report["rows"] == 3
    assert report["capture_dates"] == report["retailers"] == 2
    assert report["positive_price_rows"] == report["retailer_product_names"] == 2
