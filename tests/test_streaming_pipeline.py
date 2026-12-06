"""Pure SCD2, event validation, sink values and failure/replay checks."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from services.streaming.events import normalize_fields, prepare_event
from services.streaming.processor import KafkaDeadLetterSink, KafkaRecord, process_batch
from services.streaming.scd2 import PackageState, Scd2Writer, plan_scd2_transition
from services.streaming.sinks import CassandraSink, RedisFeatureSink
from services.streaming.spark_jobs import run_kafka_to_polyglot_stream
from tests.streaming_fakes import Cassandra, Database, DeadLetters, Redis

NOW = datetime(2026, 12, 2, tzinfo=UTC)


def raw_event(**updates: object) -> str:
    event = {
        "retailer": "fixture",
        "external_sku": "fixture-1",
        "name": "Fictional Fixture",
        "brand": "Fictional Pantry",
        "category": "snacks",
        "weight_raw": "16 oz",
        "shelf_price": 4.0,
        "promo_price": None,
        "observed_at": NOW.isoformat(),
        "source_sha256": "a" * 64,
        "region": "store-a",
        "is_synthetic": False,
    }
    return json.dumps(event | updates)


def test_scd2_transition_rules() -> None:
    first = PackageState("16 oz", 453.592, "g", NOW, "a" * 64)
    assert plan_scd2_transition(None, first).action == "OPEN_FIRST"
    assert plan_scd2_transition(first, first).reason == "source_replay"
    later = replace(first, valid_from=NOW + timedelta(days=1), source_sha256="b" * 64)
    assert plan_scd2_transition(first, replace(later, weight_normalized=453.59201)).action == "NOOP"
    assert plan_scd2_transition(first, replace(later, base_unit="ml")).action == "CLOSE_AND_OPEN"
    assert (
        plan_scd2_transition(first, replace(later, weight_normalized=400)).action
        == "CLOSE_AND_OPEN"
    )
    assert (
        plan_scd2_transition(first, replace(later, valid_from=NOW - timedelta(days=1))).reason
        == "older_than_current"
    )
    conflict = replace(later, valid_from=NOW, weight_normalized=400)
    assert plan_scd2_transition(first, conflict).reason == "conflicting_event_time"
    with pytest.raises(ValueError):
        plan_scd2_transition(None, replace(first, weight_normalized=float("nan")))
    with pytest.raises(ValueError):
        plan_scd2_transition(None, replace(first, valid_from=NOW.replace(tzinfo=None)))


@pytest.mark.parametrize(
    ("updates", "reason"),
    [
        ({"weight_raw": "unknown"}, "unparseable_size"),
        ({"weight_raw": "1/0 gal"}, "unparseable_size"),
        ({"weight_raw": "0 oz"}, "unparseable_size"),
        ({"shelf_price": -1.0}, "invalid_contract"),
        ({"is_synthetic": "false"}, "invalid_contract"),
        ({"observed_at": "2026-12-02T00:00:00"}, "invalid_contract"),
        ({"source_sha256": "bad"}, "invalid_contract"),
        ({"name": "  "}, "invalid_contract"),
        ({"region": "synthetic"}, "synthetic_label_missing"),
    ],
)
def test_event_rejection(updates: dict[str, object], reason: str) -> None:
    prepared, actual = prepare_event(raw_event(**updates))
    assert prepared is None and actual == reason


def test_event_defaults_millisecond_time_and_synthetic_opt_in() -> None:
    event = json.loads(raw_event(observed_at="2026-12-01T18:00:00.123999-06:00"))
    del event["region"]
    del event["is_synthetic"]
    prepared, reason = prepare_event(json.dumps(event))
    assert reason is None and prepared is not None
    assert prepared.event.region == "unknown"
    assert prepared.event.observed_at == NOW + timedelta(milliseconds=123)
    assert prepare_event("{")[1] == "invalid_contract"
    synthetic = raw_event(retailer="synthetic", region="synthetic", is_synthetic=True)
    assert prepare_event(synthetic)[1] == "synthetic_disabled"
    assert prepare_event(synthetic, True)[0] is not None
    assert prepare_event(raw_event(is_synthetic=True), True)[1] == "synthetic_provenance_mismatch"
    assert normalize_fields(None, None) == {"weight": None, "base_unit": None}


def test_scd_writer_locks_products_and_rolls_back_failed_version_insert() -> None:
    db = Database()
    first, _ = prepare_event(raw_event())
    second, _ = prepare_event(
        raw_event(
            weight_raw="13 oz",
            observed_at=(NOW + timedelta(days=1)).isoformat(),
            source_sha256="b" * 64,
        )
    )
    assert first is not None and second is not None
    writer = Scd2Writer(db)
    assert writer.write(first).transition.action == "OPEN_FIRST"
    assert writer.write(first).transition.action == "NOOP"
    db.fail_insert = True
    with pytest.raises(RuntimeError):
        writer.write(second)
    assert len(db.packages[1]) == 1 and db.packages[1][0]["current"]
    db.fail_insert = False
    assert writer.write(second).transition.action == "CLOSE_AND_OPEN"
    assert db.packages[1][0]["valid_to"] == NOW + timedelta(days=1)
    assert sum(row["current"] for row in db.packages[1]) == 1
    assert any("FOR UPDATE" in query for query in db.queries)


def test_cassandra_values_and_redis_known_fields_and_ttl() -> None:
    prepared, _ = prepare_event(raw_event())
    assert prepared is not None
    cassandra = Cassandra()
    CassandraSink(cassandra).write(1, prepared)
    values = next(iter(cassandra.values.values()))
    assert values[8] == Decimal("4.0") / Decimal(str(prepared.weight_normalized))
    redis = Redis()
    sink = RedisFeatureSink(redis)
    sink.write(1, NOW, None, 0)
    assert redis.values["sd:feat:v1:1"]["cms_reprice_30d"] == "0"
    assert "weight_delta_pct" not in redis.values["sd:feat:v1:1"]
    assert redis.ttls["sd:feat:v1:1"] == 86400
    sink.write(1, NOW - timedelta(days=1), -20.0, 99)
    assert redis.values["sd:feat:v1:1"]["cms_reprice_30d"] == "0"
    with pytest.raises(ValueError):
        sink.write(1, NOW, float("nan"))


def test_batch_retry_repairs_cassandra_without_double_counting_and_restarts() -> None:
    db, cassandra, redis, dlq = Database(), Cassandra(), Redis(), DeadLetters()
    rows = [
        KafkaRecord(raw_event(), "groceries", 0, 1),
        KafkaRecord(
            raw_event(
                weight_raw="13 oz",
                shelf_price=4.2,
                observed_at=(NOW + timedelta(days=1)).isoformat(),
                source_sha256="b" * 64,
            ),
            "groceries",
            0,
            2,
        ),
    ]
    cassandra.fail_once = True
    with pytest.raises(RuntimeError):
        process_batch(rows, db, CassandraSink(cassandra), RedisFeatureSink(redis), dlq)
    assert len(db.observations) == 1 and not cassandra.values
    assert process_batch(rows, db, CassandraSink(cassandra), RedisFeatureSink(redis), dlq) == (2, 0)
    assert len(db.observations) == len(cassandra.values) == 2
    assert len(db.packages[1]) == 2
    assert redis.values["sd:feat:v1:1"]["cms_reprice_30d"] == "1"
    assert float(redis.values["sd:feat:v1:1"]["weight_delta_pct"]) < 0
    assert process_batch(rows, db, CassandraSink(cassandra), RedisFeatureSink(redis), dlq) == (2, 0)
    assert len(db.packages[1]) == len(db.observations) == len(cassandra.values) == 2
    assert redis.values["sd:feat:v1:1"]["cms_reprice_30d"] == "1"


def test_conflicting_rows_go_to_dlq_and_late_rows_do_not_rewind_packages() -> None:
    db, cassandra, redis, dlq = Database(), Cassandra(), Redis(), DeadLetters()

    def run(rows: list[KafkaRecord]) -> tuple[int, int]:
        return process_batch(rows, db, CassandraSink(cassandra), RedisFeatureSink(redis), dlq)

    assert run([KafkaRecord(raw_event(), "groceries", 0, 0)]) == (1, 0)
    assert run([KafkaRecord(raw_event(shelf_price=5.0), "groceries", 0, 1)]) == (0, 1)
    assert run(
        [KafkaRecord(raw_event(weight_raw="13 oz", source_sha256="b" * 64), "groceries", 0, 4)]
    ) == (0, 1)
    assert run([KafkaRecord("invalid", "groceries", 0, 2)]) == (0, 1)
    assert run(
        [KafkaRecord(raw_event(weight_raw="13 oz", source_sha256="b" * 64,
                              region="store-b"), "groceries", 0, 5)]
    ) == (0, 1)
    late = raw_event(
        observed_at=(NOW - timedelta(days=2)).isoformat(),
        weight_raw="18 oz",
        source_sha256="c" * 64,
    )
    assert run([KafkaRecord(late, "groceries", 0, 3)]) == (1, 0)
    assert len(db.packages[1]) == 1 and len(cassandra.values) == 2
    assert "conflicting_observation_identity" in dlq.reasons
    assert "conflicting_package_time" in dlq.reasons
    assert "invalid_contract" in dlq.reasons


def test_dead_letter_contains_reason_and_stable_source_identity() -> None:
    class Transport:
        def send(self, topic: str, key: bytes, value: bytes) -> None:
            assert topic == "retail-events-dlq" and key == b"groceries:1:12"
            assert json.loads(value)["reason"] == "invalid_contract"

        def flush(self) -> None:
            pass

    KafkaDeadLetterSink(Transport()).write(
        KafkaRecord("invalid", "groceries", 1, 12), "invalid_contract"
    )


def test_stream_configuration_errors_need_no_spark(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError):
        run_kafka_to_polyglot_stream("", [], "")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        run_kafka_to_polyglot_stream("localhost:9092", ["groceries"], "/tmp/checkpoint")


def test_null_shelf_price_does_not_create_fake_repricing_feature() -> None:
    db, cassandra, redis, dlq = Database(), Cassandra(), Redis(), DeadLetters()
    process_batch(
        [KafkaRecord(raw_event(shelf_price=None), "groceries", 0, 0)],
        db,
        CassandraSink(cassandra),
        RedisFeatureSink(redis),
        dlq,
    )
    assert set(redis.values["sd:feat:v1:1"]) == {"as_of_utc"}
    assert next(iter(cassandra.values.values()))[8] is None


def test_cli_sanitizes_sink_failure(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from services.streaming import run_stream

    def fail(*args: object) -> None:
        raise RuntimeError("sensitive-fixture-must-not-appear")

    monkeypatch.setattr(run_stream, "run_kafka_to_polyglot_stream", fail)
    assert run_stream.main() == 1
    assert "sensitive-fixture" not in capsys.readouterr().out
