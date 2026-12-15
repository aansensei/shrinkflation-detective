"""Tests for streaming stack offline contract checks and honest partial service probes."""

from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from types import ModuleType
from typing import Any

import pytest

from services.streaming.validate_stack import (
    StreamingValidationError,
    main,
    validate_offline_contracts,
    validate_partial_service_probes,
)


def test_offline_contract_validator_verifies_replay_repair_backlog_and_conflicts(
    capsys: pytest.CaptureFixture[str],
) -> None:
    report = validate_offline_contracts()
    assert report["mode"] == "offline_contracts"
    assert report["full_stack_verified"] is False
    assert report["complete_live_services_verified"] is False
    assert report["live_services_verified"] is False
    assert "complete live services were not verified" in report["summary"].lower()
    assert report["services_tcp_probed"] == []
    assert report["services_operations_exercised"] == []
    assert set(report["services_not_tested"]) >= {
        "kafka",
        "spark",
        "postgresql",
        "cassandra",
        "redis",
    }
    assert report["batch_equivalence_verified"] is True
    assert report["sink_repair_verified"] is True
    assert report["late_event_preserved_scd2"] is True
    assert report["identity_conflict_dlq_verified"] is True
    assert report["valid_fixture_writes"] > 0
    assert "invalid_contract" in report["dlq_reasons_observed"]
    assert "unparseable_size" in report["dlq_reasons_observed"]
    assert "synthetic_disabled" in report["dlq_reasons_observed"]

    assert main(["--mode", "contracts"]) == 0
    cli_report = json.loads(capsys.readouterr().out)
    assert cli_report["batch_equivalence_verified"] is True
    assert cli_report["complete_live_services_verified"] is False


def test_service_probes_fail_closed_when_env_or_services_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("KAFKA_BOOTSTRAP_SERVERS", raising=False)

    with pytest.raises(StreamingValidationError, match="DATABASE_URL"):
        validate_partial_service_probes()

    assert main(["--mode", "service-probes"]) == 1
    assert "Streaming validation error" in capsys.readouterr().err

    with pytest.raises(SystemExit) as exc_info:
        main(["--mode", "unsupported"])
    assert exc_info.value.code != 0


def _install_fake_probe_drivers(monkeypatch: pytest.MonkeyPatch) -> tuple[dict[str, Any], Any]:
    state: dict[str, Any] = {
        "tcp_probes": [],
        "dropped_schemas": [],
        "rolled_back": False,
        "redis_deleted": [],
        "redis_store": {},
    }

    @contextmanager
    def fake_tcp(addr: tuple[str, int], timeout: float = 2.0):
        del timeout
        state["tcp_probes"].append(addr)
        yield object()

    monkeypatch.setattr("services.streaming.validate_stack.socket.create_connection", fake_tcp)

    class _FakeCursor:
        def __init__(self, rows: list[tuple[Any, ...]]) -> None:
            self._rows = rows

        def fetchone(self) -> tuple[Any, ...] | None:
            return self._rows[0] if self._rows else None

        def fetchall(self) -> list[tuple[Any, ...]]:
            return self._rows

    class _FakeRollback(Exception):
        pass

    class _FakeConn:
        def __init__(self) -> None:
            self.products: dict[tuple[str, str], int] = {}
            self.packages: dict[int, list[tuple[Any, ...]]] = {}
            self.observations: dict[tuple[int, str, Any], tuple[Any, ...]] = {}

        def __enter__(self) -> _FakeConn:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        @contextmanager
        def transaction(self):
            try:
                yield
            except _FakeRollback:
                state["rolled_back"] = True

        def execute(self, query: Any, params: tuple[Any, ...] = ()) -> _FakeCursor:
            text = str(query)
            if "DROP SCHEMA" in text:
                state["dropped_schemas"].append(text)
                return _FakeCursor([])
            if "CREATE SCHEMA" in text or "SET LOCAL" in text or "CREATE TABLE" in text:
                return _FakeCursor([])
            if text.startswith("INSERT INTO products"):
                key = (str(params[1]), str(params[0]))
                if key not in self.products:
                    self.products[key] = len(self.products) + 1
                return _FakeCursor([(self.products[key],)])
            if text.startswith("SELECT product_id FROM products"):
                return _FakeCursor([(pid,) for pid in self.products.values()])
            if text.startswith("SELECT weight_raw"):
                rows = self.packages.get(int(params[0]), [])
                return _FakeCursor([rows[-1]] if rows else [])
            if text.startswith("INSERT INTO product_package_scd2"):
                self.packages.setdefault(int(params[0]), []).append(params[1:])
                return _FakeCursor([])
            if text.startswith("INSERT INTO stream_price_observations"):
                self.observations.setdefault((int(params[0]), str(params[1]), params[2]), params)
                return _FakeCursor([])
            if text.startswith("SELECT event_fingerprint"):
                row = self.observations.get((int(params[0]), str(params[1]), params[2]))
                return _FakeCursor([(row[4],)] if row is not None else [])
            if text.startswith("SELECT MAX"):
                return _FakeCursor([(max((k[2] for k in self.observations), default=None),)])
            if text.startswith("SELECT product_id, region, shelf_price"):
                return _FakeCursor(
                    [
                        (p[0], p[1], p[3], p[2])
                        for p in self.observations.values()
                        if p[3] is not None
                    ]
                )
            if text.startswith("WITH history"):
                return _FakeCursor([(pid, None) for pid in self.packages])
            return _FakeCursor([])

    fake_psycopg = ModuleType("psycopg")
    fake_psycopg.Rollback = _FakeRollback  # type: ignore[attr-defined]
    fake_psycopg.connect = lambda url, autocommit=True: _FakeConn()  # type: ignore[attr-defined]

    class _FakeSql:
        @staticmethod
        def SQL(template: str) -> _FakeSqlString:
            return _FakeSqlString(template)

        @staticmethod
        def Identifier(name: str) -> str:
            return name

    class _FakeSqlString:
        def __init__(self, template: str) -> None:
            self.template = template

        def format(self, arg: str) -> str:
            return self.template.replace("{}", arg)

    fake_psycopg.sql = _FakeSql  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "psycopg", fake_psycopg)

    class _FakeRedisClient:
        def ping(self) -> bool:
            return True

        def eval(self, script: str, numkeys: int, *args: Any) -> int:
            del script, numkeys
            key = str(args[0])
            bucket = state["redis_store"].setdefault(key, {})
            bucket["as_of_utc"] = str(args[1])
            pairs = args[3:]
            for i in range(0, len(pairs), 2):
                bucket[str(pairs[i])] = str(pairs[i + 1])
            return 1

        def hgetall(self, key: str) -> dict[str, str]:
            return dict(state["redis_store"].get(key, {}))

        def delete(self, *keys: str) -> int:
            state["redis_deleted"].extend(keys)
            for k in keys:
                state["redis_store"].pop(k, None)
            return len(keys)

    fake_redis_mod = ModuleType("redis")

    class _FakeRedisFactory:
        @staticmethod
        def from_url(url: str, decode_responses: bool = True) -> _FakeRedisClient:
            del url, decode_responses
            return _FakeRedisClient()

    fake_redis_mod.Redis = _FakeRedisFactory  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "redis", fake_redis_mod)
    return state, fake_psycopg


def test_partial_service_probes_never_claim_complete_live_verification_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    state, _ = _install_fake_probe_drivers(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@127.0.0.1:5432/db")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092")

    report = validate_partial_service_probes(cassandra_host="127.0.0.1")
    assert report["mode"] == "partial_service_probes"
    assert report["full_stack_verified"] is False
    assert report["complete_live_services_verified"] is False
    assert report["live_services_verified"] is False
    assert "complete live services were not verified" in report["summary"].lower()
    assert report["services_tcp_probed"] == ["postgresql", "redis", "kafka", "cassandra"]
    assert report["services_operations_exercised"] == ["postgresql", "redis"]
    assert report["services_not_tested"] == [
        "kafka_round_trip",
        "spark_streaming",
        "cassandra_operations",
    ]
    assert report["noop_adapters_used"] == ["cassandra"]
    assert report["kafka_round_trip_verified"] is False
    assert report["spark_streaming_verified"] is False
    assert report["cassandra_operations_verified"] is False
    assert report["redis_readback_verified"] is True
    assert state["rolled_back"] is True
    assert len(state["dropped_schemas"]) == 1
    assert len(state["redis_deleted"]) == 1
    assert state["redis_store"] == {}

    assert main(["--mode", "service-probes"]) == 0
    cli_report = json.loads(capsys.readouterr().out)
    assert cli_report["complete_live_services_verified"] is False
    assert cli_report["full_stack_verified"] is False
    assert cli_report["live_services_verified"] is False
