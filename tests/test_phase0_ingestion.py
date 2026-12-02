"""Phase 0 contracts verified without network services or credentials."""

from __future__ import annotations

import copy
import gzip
import hashlib
import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from services.ingestion import locations as locations_module
from services.ingestion import run_daily_crawl as daily_module
from services.ingestion.bronze_sink import BronzeSink, connect_database
from services.ingestion.kafka_producer import RetailEventPublisher, build_product_events
from services.ingestion.kroger_client import (
    KrogerClient,
    KrogerCredentials,
    parse_location_ids,
)
from services.ingestion.locations import find_location_ids
from services.ingestion.raw_landing import save_raw_payload
from services.ingestion.replay_bronze import parse_utc, replay_bronze
from services.ingestion.run_daily_crawl import parse_publish_to_kafka, run_daily_crawl

NOW = datetime(2026, 12, 2, tzinfo=UTC)
PRODUCT = {
    "productId": "fixture-001",
    "description": "Fictional Test Oats",
    "brand": "Fictional Test Pantry",
    "items": [{"size": "16 oz", "price": {"regular": 4.0}}],
}


class FakeCursor:
    def __init__(self, rowcount: int = 1, rows: list[tuple[Any, ...]] | None = None) -> None:
        self.rowcount = rowcount
        self.rows = rows or []

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows


class FakeConnection:
    """Model committed state and rollback, including a failure after an insert."""

    def __init__(self) -> None:
        self.payloads: dict[str, tuple[Any, ...]] = {}
        self.runs: dict[Any, dict[str, Any]] = {}
        self.commits = 0
        self.rollbacks = 0
        self.fail_accounting = False

    @contextmanager
    def transaction(self) -> Iterator[None]:
        saved = copy.deepcopy((self.payloads, self.runs))
        try:
            yield
        except Exception:
            self.payloads, self.runs = saved
            self.rollbacks += 1
            raise
        else:
            self.commits += 1

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> FakeCursor:
        if query.startswith("INSERT INTO bronze_crawl_runs"):
            self.runs[params[0]] = {
                "status": "running",
                "products": 0,
                "batches": 0,
                "inserted": 0,
                "skipped": 0,
            }
        elif query.startswith("INSERT INTO bronze_raw_payloads"):
            if params[0] in self.payloads:
                return FakeCursor(0)
            self.payloads[params[0]] = params
        elif "products_fetched = products_fetched +" in query:
            if self.fail_accounting:
                raise RuntimeError("Simulated accounting failure")
            run = self.runs[params[3]]
            run["products"] += params[0]
            run["batches"] += 1
            run["inserted"] += params[1]
            run["skipped"] += params[2]
        elif "SET finished_at" in query:
            self.runs[params[4]].update(status=params[1], failed=params[2], published=params[3])
        elif query.startswith("SELECT sha256"):
            start, end, last_time, last_sha, limit = params
            rows = sorted(
                [
                    (p[0], p[2], p[3], p[4], p[5])
                    for p in self.payloads.values()
                    if start <= p[4] < end and (p[4], p[0]) > (last_time, last_sha)
                ],
                key=lambda row: (row[3], row[0]),
            )
            return FakeCursor(rows=rows[:limit])
        else:
            raise AssertionError(f"Unexpected SQL: {query}")
        return FakeCursor()

    def close(self) -> None:
        pass


class FakeTransport:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.flushed = 0

    def send(self, topic: str, key: bytes, value: bytes) -> None:
        self.events.append(json.loads(value))

    def flush(self) -> None:
        self.flushed += 1


def make_client(handler: Any) -> KrogerClient:
    return KrogerClient(
        KrogerCredentials("fixture-id", "fixture-secret"),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, ()), (" , ", ()), (" 001,002,001,, ", ("001", "002"))],
)
def test_location_env_parsing(value: str | None, expected: tuple[str, ...]) -> None:
    assert parse_location_ids(value) == expected


@pytest.mark.parametrize("value", [None, "false", " FALSE "])
def test_kafka_is_disabled_by_default(value: str | None) -> None:
    assert not parse_publish_to_kafka(value)


def test_explicit_kafka_opt_in_and_invalid_flag() -> None:
    assert parse_publish_to_kafka(" TRUE ")
    with pytest.raises(ValueError):
        parse_publish_to_kafka("yes")


def test_credentials_and_database_env_are_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KROGER_CLIENT_ID", raising=False)
    monkeypatch.delenv("KROGER_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="KROGER_CLIENT_ID"):
        KrogerCredentials.from_env()
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        connect_database()
    monkeypatch.setenv("KROGER_CLIENT_ID", " fixture-id ")
    monkeypatch.setenv("KROGER_CLIENT_SECRET", " fixture-secret ")
    assert KrogerCredentials.from_env() == KrogerCredentials("fixture-id", "fixture-secret")


def test_discovery_sends_documented_zip_parameter_and_deduplicates() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/locations"
        assert dict(request.url.params) == {"filter.zipCode.near": "53703", "filter.limit": "10"}
        assert request.headers["Authorization"] == "Bearer fixture-token"
        return httpx.Response(
            200,
            json={"data": [{"locationId": "001"}, {"locationId": "001"}, {"locationId": "002"}]},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        assert find_location_ids(http, "fixture-token", "53703") == ["001", "002"]
        with pytest.raises(ValueError):
            find_location_ids(http, "fixture-token", "invalid")
        with pytest.raises(ValueError):
            find_location_ids(http, "fixture-token", "53703", limit=0)


def test_discovery_cli_writes_ids_and_logs_counts(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "location_ids.json"
    monkeypatch.setattr(sys, "argv", ["locations", "53703", "--output", str(output)])
    monkeypatch.setenv("KROGER_CLIENT_ID", "fixture-id")
    monkeypatch.setenv("KROGER_CLIENT_SECRET", "fixture-secret")
    http_client = httpx.Client

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("token"):
            return httpx.Response(200, json={"access_token": "fixture-token"})
        return httpx.Response(200, json={"data": [{"locationId": "001"}]})

    monkeypatch.setattr(
        locations_module.httpx,
        "Client",
        lambda **kwargs: http_client(transport=httpx.MockTransport(handler)),
    )
    assert locations_module.main() == 0
    assert json.loads(output.read_text()) == ["001"]
    assert capsys.readouterr().out == "locations=1\n"


def test_store_tagging_and_observation_hashes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("KROGER_LOCATION_IDS", "001,002,001")
    stores: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("token"):
            return httpx.Response(200, json={"access_token": "fixture-token"})
        stores.append(request.url.params["filter.locationId"])
        assert request.url.params["filter.start"] == "1"
        return httpx.Response(200, json={"data": [PRODUCT]})

    client = make_client(handler)
    batches = client.crawl_and_land(tmp_path, ("snacks",))
    assert stores == ["001", "002"]
    assert [b[2].meta["region"] for b in batches] == ["kroger:001", "kroger:002"]
    assert len({b[2].sha256 for b in batches}) == 2
    for _, products, landing in batches:
        body = gzip.decompress((tmp_path / landing.relative_path).read_bytes())
        envelope = json.loads(body)
        assert envelope["products"] == products
        assert envelope["fetched_at"] == landing.fetched_at_utc
        assert envelope["region"] == landing.meta["region"]
    repeated = client.crawl_and_land(tmp_path, ("snacks",))
    assert repeated[0][2].sha256 != batches[0][2].sha256


def test_missing_locations_warns_once_for_all_categories(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("KROGER_LOCATION_IDS", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("token"):
            return httpx.Response(200, json={"access_token": "fixture-token"})
        assert "filter.locationId" not in request.url.params
        return httpx.Response(200, json={"data": [PRODUCT]})

    with pytest.warns(UserWarning, match="without store context") as warnings:
        batches = make_client(handler).crawl_and_land(tmp_path, ("snacks", "dairy"))
    assert len(warnings) == 1
    assert all(b[2].meta["region"] == "unknown" for b in batches)


def test_mid_crawl_refresh_discards_partial_results(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("KROGER_LOCATION_IDS", "001")
    tokens = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal tokens
        if request.url.path.endswith("token"):
            tokens += 1
            return httpx.Response(200, json={"access_token": f"fixture-token-{tokens}"})
        page = request.url.params["filter.start"]
        if tokens == 1 and page == "51":
            return httpx.Response(401)
        return httpx.Response(200, json={"data": [PRODUCT] * (50 if page == "1" else 1)})

    batches = make_client(handler).crawl_and_land(tmp_path, ("snacks",))
    assert tokens == 2
    assert len(batches[0][1]) == 51


def test_repeated_401_omits_incomplete_batch(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("KROGER_LOCATION_IDS", "001")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("token"):
            return httpx.Response(200, json={"access_token": "fixture-token"})
        return httpx.Response(401)

    client = make_client(handler)
    assert client.crawl_and_land(tmp_path, ("snacks",)) == []
    assert client.failed_batches == 1


def land_fixture(tmp_path: Path, body: bytes = b"[]", now: datetime = NOW) -> Any:
    return save_raw_payload(
        tmp_path,
        "kroger",
        "https://api.kroger.com/v1/products",
        {},
        body,
        meta={"category": "snacks", "region": "kroger:001"},
        now=now,
    )


def test_bronze_idempotency_counts_and_integrity(tmp_path: Path) -> None:
    db = FakeConnection()
    sink = BronzeSink(db)
    run_id = sink.start_run(NOW)
    record = land_fixture(tmp_path)
    first = sink.write_batch(run_id, record, tmp_path, 0)
    second = sink.write_batch(run_id, record, tmp_path, 0)
    assert (first.inserted, first.skipped) == (1, 0)
    assert (second.inserted, second.skipped) == (0, 1)
    assert len(db.payloads) == 1
    assert db.runs[run_id]["inserted"] == db.runs[run_id]["skipped"] == 1
    row = db.payloads[record.sha256]
    assert row[2] == "kroger:001" and row[6] == 2
    assert gzip.decompress(row[5]) == b"[]"
    (tmp_path / record.relative_path).write_bytes(gzip.compress(b"corrupted"))
    with pytest.raises(ValueError, match="digest"):
        sink.write_batch(run_id, record, tmp_path, 0)


def test_bronze_rolls_back_payload_and_counts_together(tmp_path: Path) -> None:
    db = FakeConnection()
    sink = BronzeSink(db)
    run_id = sink.start_run()
    db.fail_accounting = True
    with pytest.raises(RuntimeError):
        sink.write_batch(run_id, land_fixture(tmp_path), tmp_path, 1)
    assert not db.payloads
    assert db.runs[run_id]["batches"] == 0
    assert db.rollbacks == 1
    assert db.commits == 1


def test_event_defaults_and_publisher_provenance() -> None:
    event = build_product_events("snacks", [PRODUCT], "a" * 64, NOW)[0]
    assert event["region"] == "unknown" and event["is_synthetic"] is False
    transport = FakeTransport()
    publisher = RetailEventPublisher(transport)
    assert (
        publisher.publish_batch(
            "snacks",
            [PRODUCT],
            "a" * 64,
            region="kroger:001",
            observed_at=NOW,
        )
        == 1
    )
    assert transport.events[0]["region"] == "kroger:001"
    assert transport.events[0]["observed_at"] == NOW.isoformat()
    assert transport.flushed == 1


@pytest.mark.parametrize("delivery_fails", [False, True])
def test_publisher_inspects_acknowledgements(delivery_fails: bool) -> None:
    class Receipt:
        checked = False

        def get(self, timeout: int) -> None:
            self.checked = True
            assert timeout == 30
            if delivery_fails:
                raise RuntimeError("Simulated delivery failure")

    receipt = Receipt()

    class Transport:
        def send(self, topic: str, key: bytes, value: bytes) -> Receipt:
            return receipt

        def flush(self) -> None:
            pass

    publisher = RetailEventPublisher(Transport())
    if delivery_fails:
        with pytest.raises(RuntimeError, match="delivery failure"):
            publisher.publish_batch("snacks", [PRODUCT], "a" * 64)
    else:
        assert publisher.publish_batch("snacks", [PRODUCT], "a" * 64) == 1
    assert receipt.checked


@pytest.mark.parametrize(
    ("mode", "expected_code", "expected_status"),
    [
        ("success", 0, "success"),
        ("partial", 0, "partial"),
        ("empty", 1, "failed"),
        ("failed", 1, "failed"),
    ],
)
def test_daily_crawl_statuses(
    mode: str,
    expected_code: int,
    expected_status: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("KROGER_LOCATION_IDS", "001")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("token"):
            return httpx.Response(200, json={"access_token": "fixture-token"})
        if mode == "failed" or (
            mode == "partial" and request.url.params["filter.term"] == "snacks"
        ):
            return httpx.Response(429)
        return httpx.Response(200, json={"data": [] if mode == "empty" else [PRODUCT]})

    db = FakeConnection()
    assert run_daily_crawl(make_client(handler), BronzeSink(db), tmp_path) == expected_code
    run = next(iter(db.runs.values()))
    assert run["status"] == expected_status
    if mode == "success":
        assert run["products"] == run["batches"] == 5
    if mode == "partial":
        assert run["failed"] == 1 and run["products"] == 4


def test_daily_landing_failures_are_nonzero(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("KROGER_LOCATION_IDS", "001")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"access_token": "fixture-token", "data": [PRODUCT]})

    db = FakeConnection()
    db.fail_accounting = True
    assert run_daily_crawl(make_client(handler), BronzeSink(db), tmp_path) == 1
    assert not db.payloads
    assert next(iter(db.runs.values()))["failed"] == 5


def test_main_default_never_constructs_kafka(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("KROGER_LOCATION_IDS", "001")
    monkeypatch.setenv("KROGER_CLIENT_ID", "fixture-id")
    monkeypatch.setenv("KROGER_CLIENT_SECRET", "fixture-secret")
    monkeypatch.setenv("RAW_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("PUBLISH_TO_KAFKA", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"access_token": "fixture-token", "data": [PRODUCT]})

    db = FakeConnection()
    client = make_client(handler)
    monkeypatch.setattr(daily_module, "connect_database", lambda: db)
    monkeypatch.setattr(daily_module, "KrogerClient", lambda credentials: client)

    def forbidden_producer() -> None:
        raise AssertionError("Default daily crawl must not construct a Kafka producer")

    monkeypatch.setattr(daily_module, "RetailEventPublisher", forbidden_producer)
    assert daily_module.main() == 0
    assert client._client.is_closed
    assert len(db.payloads) == 5


def test_main_sanitizes_exception_output(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("KROGER_CLIENT_ID", "fixture-id")
    monkeypatch.setenv("KROGER_CLIENT_SECRET", "fixture-secret")
    monkeypatch.delenv("PUBLISH_TO_KAFKA", raising=False)

    def fail_connection() -> None:
        raise RuntimeError("sensitive-fixture-must-not-appear")

    monkeypatch.setattr(daily_module, "connect_database", fail_connection)
    assert daily_module.main() == 1
    assert "sensitive-fixture" not in capsys.readouterr().out


def test_broker_failure_preserves_bronze(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("KROGER_LOCATION_IDS", "001")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"access_token": "fixture-token", "data": [PRODUCT]})

    class FailedTransport(FakeTransport):
        def flush(self) -> None:
            raise RuntimeError("Simulated broker failure")

    db = FakeConnection()
    assert (
        run_daily_crawl(
            make_client(handler), BronzeSink(db), tmp_path, RetailEventPublisher(FailedTransport())
        )
        == 0
    )
    assert len(db.payloads) == 5
    run = next(iter(db.runs.values()))
    assert run["status"] == "partial" and run["failed"] == 5 and run["published"] == 0


def test_replay_paginates_preserves_time_region_and_date_bounds(tmp_path: Path) -> None:
    db = FakeConnection()
    sink = BronzeSink(db)
    run_id = sink.start_run()
    for i, day_offset in enumerate([0, 0, 1, 2]):
        body = json.dumps({"products": [PRODUCT], "observation": i}).encode()
        sink.write_batch(
            run_id, land_fixture(tmp_path, body, NOW + timedelta(days=day_offset)), tmp_path, 1
        )
    transport = FakeTransport()
    publisher = RetailEventPublisher(transport)
    assert replay_bronze(db, publisher, NOW, NOW + timedelta(days=2), page_size=1) == 3
    assert [e["observed_at"] for e in transport.events] == [
        NOW.isoformat(),
        NOW.isoformat(),
        (NOW + timedelta(days=1)).isoformat(),
    ]
    assert all(e["region"] == "kroger:001" for e in transport.events)
    for event in transport.events:
        assert event["source_sha256"] in db.payloads
    assert replay_bronze(db, publisher, NOW + timedelta(days=9), NOW + timedelta(days=10)) == 0


def test_replay_integrity_and_range_validation(tmp_path: Path) -> None:
    db = FakeConnection()
    sink = BronzeSink(db)
    run_id = sink.start_run()
    record = land_fixture(tmp_path, json.dumps([PRODUCT]).encode())
    sink.write_batch(run_id, record, tmp_path, 1)
    publisher = RetailEventPublisher(FakeTransport())
    assert replay_bronze(db, publisher, NOW, NOW + timedelta(days=1)) == 1
    row = list(db.payloads[record.sha256])
    row[5] = gzip.compress(b"[]")
    assert hashlib.sha256(b"[]").hexdigest() != record.sha256
    db.payloads[record.sha256] = tuple(row)
    with pytest.raises(ValueError, match="digest"):
        replay_bronze(db, publisher, NOW, NOW + timedelta(days=1))
    with pytest.raises(ValueError):
        replay_bronze(db, publisher, NOW, NOW)
    with pytest.raises(ValueError):
        replay_bronze(db, publisher, NOW.replace(tzinfo=None), NOW + timedelta(days=1))
    with pytest.raises(ValueError):
        replay_bronze(db, publisher, NOW, NOW + timedelta(days=1), page_size=0)
    assert parse_utc("2026-12-02") == NOW
    assert parse_utc("2026-12-01T18:00:00-06:00") == NOW
