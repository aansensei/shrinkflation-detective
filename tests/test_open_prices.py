"""Public-source imports preserve history, provenance and retryable delivery."""

import gzip
import hashlib
import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from services.ingestion.open_prices import (
    BASE_URL,
    OpenPricesLedger,
    enforce_export_request,
    project_record,
)
from services.ingestion.run_open_prices import main


def exported(tmp_path: Path, kind: str, rows: list[dict], tag: str = "one") -> dict:
    path = tmp_path / f"{kind}-{tag}.jsonl.gz"
    path.write_bytes(gzip.compress(b"\n".join(json.dumps(row).encode() for row in rows)))
    return {
        "kind": kind,
        "path": str(path),
        "url": f"{BASE_URL}/{kind}.jsonl.gz",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "downloaded_at": "2026-12-02T12:17:00+00:00",
        "license": "ODbL-1.0",
    }


def price(identity: int = 1, amount: str = "2.50", date: str = "2024-01-09") -> dict:
    return {
        "id": identity,
        "product_code": "0123456789012",
        "product_id": 10,
        "price": amount,
        "currency": "USD",
        "date": date,
        "location_id": 20,
        "owner_comment": "Private contributor text is not part of the analytical projection",
    }


def test_projection_omits_contributors_and_ignores_refresh_clock():
    record = price()
    key, payload, digest = project_record("prices", record)
    assert key == "1" and "owner_comment" not in payload
    record["updated"] = "2026-12-02T12:00:00Z"
    assert project_record("prices", record)[2] == digest
    record["price"] = "2.75"
    assert project_record("prices", record)[2] != digest
    with pytest.raises(ValueError):
        project_record("prices", {"id": True})


def test_replay_is_idempotent_but_price_edits_and_retirements_are_preserved(tmp_path):
    ledger = OpenPricesLedger(tmp_path / "state.sqlite3")
    try:
        first = exported(tmp_path, "prices", [price(), price(2)])
        assert ledger.import_export(first)["changed"] == 2
        assert ledger.import_export(first)["changed"] == 0
        second = exported(tmp_path, "prices", [price(amount="3.00")], "two")
        result = ledger.import_export(second)
        assert result["changed"] == result["removed"] == 1
        events = []
        for (body,) in ledger.connection.execute("SELECT body_gz FROM outbox"):
            events.extend(json.loads(gzip.decompress(body))["records"])
        assert sum(event["operation"] == "retire" for event in events) == 1
        assert len(events) == 4
    finally:
        ledger.close()


def test_invalid_snapshot_rolls_back_catalog_and_outbox(tmp_path):
    ledger = OpenPricesLedger(tmp_path / "state.sqlite3")
    try:
        ledger.import_export(exported(tmp_path, "prices", [price()]))
        before = ledger.connection.execute("SELECT count(*) FROM outbox").fetchone()[0]
        with pytest.raises(ValueError, match="empty export"):
            ledger.import_export(exported(tmp_path, "prices", [], "empty"))
        assert ledger.quality_report()["price_rows"] == 1
        assert ledger.connection.execute("SELECT count(*) FROM outbox").fetchone()[0] == before
        broken = exported(tmp_path, "prices", [price(amount="3.00"), {"id": None}], "bad")
        with pytest.raises(ValueError, match="identity"):
            ledger.import_export(broken, batch_size=1)
        current = ledger.connection.execute(
            "SELECT payload FROM current_records WHERE kind='prices' AND record_key='1'"
        ).fetchone()[0]
        assert json.loads(current)["price"] == "2.50"
        assert ledger.connection.execute("SELECT count(*) FROM outbox").fetchone()[0] == before
    finally:
        ledger.close()


def test_remote_failure_keeps_outbox_for_retry(tmp_path):
    ledger = OpenPricesLedger(tmp_path / "state.sqlite3")

    class Sink:
        fail = True

        def start_run(self):
            return uuid4()

        def write_batch(self, run_id, landing, raw_dir, count):
            body = gzip.decompress((raw_dir / landing.relative_path).read_bytes())
            assert hashlib.sha256(body).hexdigest() == landing.sha256
            if self.fail:
                raise RuntimeError("Simulated remote outage")

        def finish_run(self, *args):
            pass

    try:
        ledger.import_export(exported(tmp_path, "prices", [price()]))
        sink = Sink()
        first = ledger.persist_pending(sink, tmp_path / "raw")
        assert first["pending_batches"] == first["database_failures"] == 1
        sink.fail = False
        second = ledger.persist_pending(sink, tmp_path / "raw")
        assert second["database_batches"] == 1 and second["pending_batches"] == 0
        assert ledger.persist_pending(sink, tmp_path / "raw")["queued_records"] == 0
    finally:
        ledger.close()


def test_quality_joins_countries_but_never_backfills_historical_quantities(tmp_path):
    ledger = OpenPricesLedger(tmp_path / "state.sqlite3")
    try:
        ledger.import_export(exported(tmp_path, "prices", [price(), price(2, date="2024-01-10")]))
        ledger.import_export(
            exported(
                tmp_path,
                "products",
                [
                    {
                        "id": 10,
                        "code": "0123456789012",
                        "product_quantity": 400,
                        "product_quantity_unit": "g",
                        "quantity": "400 g",
                    }
                ],
            )
        )
        ledger.import_export(
            exported(
                tmp_path,
                "locations",
                [
                    {
                        "id": 20,
                        "osm_address_country_code": "us",
                    }
                ],
            )
        )
        report = ledger.quality_report()
        assert report["country_price_counts"] == {"US": 2}
        assert report["products_with_quantity_metadata"] == 1
        assert report["barcode_store_currency_series_with_2_dates"] == 1
        assert report["flagged_price_dates"] == 0
        output = tmp_path / "prices.csv.gz"
        assert ledger.export_pending_prices(output) == 2
        with gzip.open(output, "rt") as source:
            assert "quantity" not in source.readline().split(",")
    finally:
        ledger.close()


def test_transport_restricts_requests_to_the_three_public_exports():
    enforce_export_request(httpx.Request("GET", BASE_URL + "/prices.jsonl.gz"))
    with pytest.raises(ValueError, match="three public"):
        enforce_export_request(httpx.Request("GET", "https://example.com/telemetry"))
    with pytest.raises(ValueError, match="three public"):
        enforce_export_request(httpx.Request("POST", BASE_URL + "/prices.jsonl.gz"))


class ArchiveConnection:
    """Exercise the real bronze sink SQL contract without a network dependency."""

    def __init__(self):
        self.rows = {}
        self.hide_archive = False

    def transaction(self):
        return nullcontext()

    def execute(self, query, params=()):
        if query.startswith("INSERT INTO bronze_raw_payloads"):
            digest, source, _region, kind, _fetched, compressed, size = params
            body = gzip.decompress(compressed)
            assert source == "open_prices" and len(body) == size
            assert hashlib.sha256(body).hexdigest() == digest
            inserted = digest not in self.rows
            self.rows[digest] = (size, kind)
            return SimpleNamespace(rowcount=int(inserted))
        if query.startswith("SELECT sha256"):
            rows = [] if self.hide_archive else [
                (digest, size, kind) for digest, (size, kind) in self.rows.items()
            ]
            return SimpleNamespace(fetchall=lambda: rows)
        return SimpleNamespace(rowcount=1)

    def close(self):
        pass


@pytest.mark.parametrize("remote_missing", [False, True])
def test_delivery_only_never_downloads_and_verifies_remote_archive(
    tmp_path, monkeypatch, remote_missing
):
    state = tmp_path / "state.sqlite3"
    ledger = OpenPricesLedger(state)
    ledger.import_export(exported(tmp_path, "prices", [price()]))
    ledger.close()
    connection = ArchiveConnection()
    connection.hide_archive = remote_missing
    monkeypatch.setattr("services.ingestion.run_open_prices.connect_database", lambda: connection)
    monkeypatch.setattr("services.ingestion.run_open_prices.application_database_url", lambda: None)
    monkeypatch.setenv("DATABASE_URL", "fixture-not-a-real-connection")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)

    def forbid_download(*args, **kwargs):
        pytest.fail("Delivery-only must not contact the source")

    monkeypatch.setattr("services.ingestion.run_open_prices.httpx.Client", forbid_download)
    monkeypatch.setattr(
        "sys.argv",
        [
            "collector", "--deliver-only", "--require-database", "--state", str(state),
            "--raw-dir", str(tmp_path / "raw"), "--output", str(tmp_path / "output"),
        ],
    )
    assert main() == int(remote_missing)
    report = json.loads((tmp_path / "output/collection_report.json").read_text())
    assert report["verification"]["verified_batches"] == int(not remote_missing)
    assert report["status"] == (
        "database_verification_failed" if remote_missing else "success"
    )
    ledger = OpenPricesLedger(state)
    try:
        assert ledger.connection.execute("SELECT sent FROM outbox").fetchone()[0] == (
            0 if remote_missing else 1
        )
    finally:
        ledger.close()


def test_delivery_only_requires_existing_state(tmp_path, monkeypatch):
    state = tmp_path / "missing.sqlite3"
    monkeypatch.setattr("sys.argv", ["collector", "--deliver-only", "--state", str(state)])
    with pytest.raises(SystemExit) as result:
        main()
    assert result.value.code == 2
    assert not state.exists()


def test_verification_rejects_wrong_category_and_size(tmp_path):
    ledger = OpenPricesLedger(tmp_path / "state.sqlite3")
    try:
        ledger.import_export(exported(tmp_path, "prices", [price()]))
        digest = ledger.connection.execute("SELECT sha256 FROM outbox").fetchone()[0]
        connection = ArchiveConnection()
        connection.rows[digest] = (0, "products")
        report = ledger.verify_database(connection)
        assert report["missing_or_mismatched_batches"] == 1
    finally:
        ledger.close()
