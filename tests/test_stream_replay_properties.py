"""Stateful replay, fault-injection, and property tests for the streaming processor."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.stateful import Bundle, RuleBasedStateMachine, invariant, rule

from services.streaming.processor import KafkaRecord, process_batch, repricing_counts
from services.streaming.sinks import CassandraSink, RedisFeatureSink
from tests.stream_replay_helpers import (
    FaultyCassandra,
    FaultyDatabase,
    FaultyProducerTransport,
    FaultyRedis,
    ReplayOracle,
    assert_converged_state,
    assert_postgres_scd2_invariants,
    make_dlq_sink,
    make_synthetic_event_json,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "stream_replay"
BASE_TIME = datetime(2026, 11, 15, 12, 0, 0, tzinfo=UTC)


def _load_fixture_batches(name: str) -> tuple[bool, list[list[KafkaRecord]]]:
    data = json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))
    batches = [
        [
            KafkaRecord(
                raw=json.dumps(item["event"], separators=(",", ":")),
                topic=item["topic"],
                partition=item["partition"],
                offset=item["offset"],
            )
            for item in batch
        ]
        for batch in data["batches"]
    ]
    return bool(data.get("allow_synthetic", False)), batches


def _new_stack() -> tuple[
    FaultyDatabase,
    FaultyCassandra,
    FaultyRedis,
    FaultyProducerTransport,
    CassandraSink,
    RedisFeatureSink,
    Any,
    ReplayOracle,
]:
    db = FaultyDatabase()
    cass = FaultyCassandra()
    redis = FaultyRedis()
    dlq_sink, dlq_tx = make_dlq_sink()
    return (
        db,
        cass,
        redis,
        dlq_tx,
        CassandraSink(cass),
        RedisFeatureSink(redis),
        dlq_sink,
        ReplayOracle(),
    )


def test_scenario1_units_multipacks_and_independent_identities() -> None:
    allow_syn, batches = _load_fixture_batches("valid_units_and_multipacks.json")
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _new_stack()

    for batch in batches:
        got = process_batch(batch, db, cass_sink, redis_sink, dlq_sink, allow_syn)
        exp = oracle.apply_batch(batch, allow_syn)
        assert got == exp

    # Add a second retailer using the same external_sku to prove independent SCD2 histories.
    cross_retailer = [
        KafkaRecord(
            make_synthetic_event_json(
                retailer="other_mart",
                external_sku="fx-chips-1",
                weight_raw="20 oz",
                shelf_price=5.0,
                observed_at=BASE_TIME,
                region="store-z",
                is_synthetic=False,
            ),
            "groceries",
            1,
            10,
        )
    ]
    assert process_batch(cross_retailer, db, cass_sink, redis_sink, dlq_sink) == oracle.apply_batch(
        cross_retailer
    )
    assert len(db.inner.products) == 4
    assert assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx) == []


def test_scenario2_duplicates_and_offset_replay() -> None:
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _new_stack()
    ev1 = make_synthetic_event_json(
        external_sku="dup-sku-1",
        weight_raw="16 oz",
        shelf_price=4.0,
        observed_at=BASE_TIME,
    )
    ev2 = make_synthetic_event_json(
        external_sku="dup-sku-1",
        weight_raw="14 oz",
        shelf_price=4.25,
        observed_at=BASE_TIME + timedelta(days=1),
    )
    ev3 = make_synthetic_event_json(
        external_sku="dup-sku-1",
        weight_raw="14 oz",
        shelf_price=4.50,
        observed_at=BASE_TIME + timedelta(days=2),
    )
    batch1 = [KafkaRecord(ev1, "groceries", 0, 1), KafkaRecord(ev1, "groceries", 0, 2)]
    batch2 = [KafkaRecord(ev2, "groceries", 0, 3)]
    batch3 = [KafkaRecord(ev3, "groceries", 0, 4)]

    for batch in (batch1, batch2, batch3):
        assert process_batch(
            batch, db, cass_sink, redis_sink, dlq_sink, True
        ) == oracle.apply_batch(batch, True)

    # Simulate consumer restart rewinding to offset 1 and replaying all three batches.
    for batch in (batch1, batch2, batch3, batch1 + batch2 + batch3):
        assert process_batch(
            batch, db, cass_sink, redis_sink, dlq_sink, True
        ) == oracle.apply_batch(batch, True)

    assert len(db.inner.observations) == 3
    assert len(cass.inner.values) == 3
    assert assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx) == []


def test_scenario3_late_events_conflicts_and_cross_store_repricing() -> None:
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _new_stack()
    b1 = [
        KafkaRecord(
            make_synthetic_event_json(
                retailer="fixture_mart",
                external_sku="late-sku-1",
                weight_raw="16 oz",
                shelf_price=4.0,
                observed_at=BASE_TIME,
                region="store-a",
                is_synthetic=False,
            ),
            "groceries",
            0,
            1,
        ),
        KafkaRecord(
            make_synthetic_event_json(
                retailer="fixture_mart",
                external_sku="late-sku-1",
                weight_raw="16 oz",
                shelf_price=4.5,
                observed_at=BASE_TIME + timedelta(days=1),
                region="store-b",
                is_synthetic=False,
            ),
            "groceries",
            0,
            2,
        ),
        KafkaRecord(
            make_synthetic_event_json(
                retailer="fixture_mart",
                external_sku="late-sku-1",
                weight_raw="14 oz",
                shelf_price=4.5,
                observed_at=BASE_TIME + timedelta(days=5),
                region="store-a",
                is_synthetic=False,
            ),
            "groceries",
            0,
            3,
        ),
    ]
    # Late observation with older weight and different store price inside window, plus conflicts.
    b2 = [
        KafkaRecord(
            make_synthetic_event_json(
                retailer="fixture_mart",
                external_sku="late-sku-1",
                weight_raw="18 oz",
                shelf_price=3.8,
                observed_at=BASE_TIME - timedelta(days=2),
                region="store-a",
                is_synthetic=False,
            ),
            "groceries",
            0,
            4,
        ),
        KafkaRecord(
            make_synthetic_event_json(
                retailer="fixture_mart",
                external_sku="late-sku-1",
                weight_raw="16 oz",
                shelf_price=9.99,
                observed_at=BASE_TIME,
                region="store-a",
                is_synthetic=False,
            ),
            "groceries",
            0,
            5,
        ),
        KafkaRecord(
            make_synthetic_event_json(
                retailer="fixture_mart",
                external_sku="late-sku-1",
                weight_raw="12 oz",
                shelf_price=4.5,
                observed_at=BASE_TIME + timedelta(days=5),
                region="store-b",
                is_synthetic=False,
            ),
            "groceries",
            0,
            6,
        ),
    ]

    for batch in (b1, b2):
        assert process_batch(batch, db, cass_sink, redis_sink, dlq_sink) == oracle.apply_batch(
            batch
        )

    assert assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx) == []
    assert len(dlq_tx.deliveries) == 2


def test_replay_same_timestamp_cross_store_package_change_regression() -> None:
    allow_syn, batches = _load_fixture_batches("same_timestamp_cross_store_replay.json")
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _new_stack()

    for batch in batches:
        assert process_batch(
            batch, db, cass_sink, redis_sink, dlq_sink, allow_syn
        ) == oracle.apply_batch(batch, allow_syn)

    # Replaying batch index 1 (store-a, 16 oz at t2) after batch 2 (store-b, 13 oz at t2)
    # must succeed idempotently with 0 DLQ rejections.
    replay = batches[1]
    exp = oracle.apply_batch(replay, allow_syn)
    got = process_batch(replay, db, cass_sink, redis_sink, dlq_sink, allow_syn)
    assert got == exp
    assert assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx) == []


def test_cross_store_replay_repairs_sink_after_committed_advance() -> None:
    allow_syn, batches = _load_fixture_batches("same_timestamp_cross_store_replay.json")
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _new_stack()
    for batch in batches[:2]:
        process_batch(batch, db, cass_sink, redis_sink, dlq_sink, allow_syn)
        oracle.apply_batch(batch, allow_syn)
    cass.inner.fail_once = True
    with pytest.raises(RuntimeError):
        process_batch(batches[2], db, cass_sink, redis_sink, dlq_sink, allow_syn)
    oracle.apply_batch(batches[2], allow_syn)
    for batch in (batches[1], batches[2]):
        assert process_batch(batch, db, cass_sink, redis_sink, dlq_sink, allow_syn) == (1, 0)
    assert assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx) == []


@pytest.mark.parametrize("new_region", [False, True])
def test_cross_store_conflicts_do_not_mutate_package_history(new_region: bool) -> None:
    allow_syn, batches = _load_fixture_batches("same_timestamp_cross_store_replay.json")
    db, _, _, dlq_tx, cass_sink, redis_sink, dlq_sink, _ = _new_stack()
    for batch in batches:
        process_batch(batch, db, cass_sink, redis_sink, dlq_sink, allow_syn)
    saved = deepcopy((db.inner.packages, db.inner.observations))
    record = batches[1][0]
    event = json.loads(record.raw)
    event.update(weight_raw="8 oz", source_sha256="f" * 64)
    if new_region:
        event["region"] = "store-c"
    conflict = KafkaRecord(json.dumps(event), record.topic, record.partition, 99)
    assert process_batch([conflict], db, cass_sink, redis_sink, dlq_sink, allow_syn) == (0, 1)
    assert (db.inner.packages, db.inner.observations) == saved
    expected = "conflicting_package_time" if new_region else "conflicting_observation_identity"
    assert dlq_tx.deliveries[-1][2]["reason"] == expected


def test_scenario4_invalid_json_units_missing_fields_and_non_finite() -> None:
    data = json.loads((FIXTURES_DIR / "invalid_and_conflicting.json").read_text(encoding="utf-8"))
    records = [
        KafkaRecord(item["raw"], item["topic"], item["partition"], item["offset"])
        for item in data["records"]
    ]
    # Add Infinity, wrong bool type, and synthetic provenance mismatch.
    records.extend(
        [
            KafkaRecord(
                '{"retailer":"fixture_mart","external_sku":"fx-inf","name":"Fictional",'
                '"category":"snacks","shelf_price":Infinity,"weight_raw":"16 oz",'
                '"observed_at":"2026-12-01T00:00:00Z","source_sha256":"' + "a" * 64 + '"}',
                "groceries",
                0,
                106,
            ),
            KafkaRecord(
                make_synthetic_event_json(
                    retailer="fixture_mart",
                    region="store-a",
                    is_synthetic=True,
                ),
                "groceries",
                0,
                107,
            ),
            KafkaRecord(
                make_synthetic_event_json(
                    retailer="fixture_mart",
                    region="store-a",
                    extra_fields={"is_synthetic": "false"},
                ),
                "groceries",
                0,
                108,
            ),
        ]
    )

    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _new_stack()
    got = process_batch(records, db, cass_sink, redis_sink, dlq_sink, allow_synthetic=False)
    exp = oracle.apply_batch(records, allow_synthetic=False)
    assert got == exp == (0, len(records))
    assert assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx) == []


@pytest.mark.parametrize(
    ("target", "stage", "trigger_call"),
    [
        ("pg", "pg_product_upsert", 1),
        ("pg", "pg_scd2_update", 1),
        ("pg", "pg_scd2_insert", 1),
        ("pg", "pg_scd2_insert", 2),
        ("pg", "pg_obs_insert", 1),
        ("pg", "pg_obs_insert", 2),
        ("pg", "pg_obs_select", 1),
        ("pg", "pg_refresh_query", 1),
        ("cassandra", "cassandra_execute", 1),
        ("cassandra", "cassandra_execute", 2),
        ("redis", "redis_eval", 1),
        ("redis", "redis_eval", 2),
        ("dlq", "dlq_send", 1),
        ("dlq", "dlq_flush", 2),
    ],
)
def test_scenario5_all_sink_boundaries_recover_on_retry(
    target: str, stage: str, trigger_call: int
) -> None:
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _new_stack()
    seed_batch = [
        KafkaRecord(
            make_synthetic_event_json(
                external_sku="fault-sku-1",
                weight_raw="16 oz",
                shelf_price=4.0,
                observed_at=BASE_TIME,
            ),
            "groceries",
            0,
            1,
        ),
        KafkaRecord(
            make_synthetic_event_json(
                external_sku="fault-sku-2",
                weight_raw="10 ct",
                shelf_price=3.0,
                observed_at=BASE_TIME,
            ),
            "household",
            0,
            2,
        ),
    ]
    assert process_batch(
        seed_batch, db, cass_sink, redis_sink, dlq_sink, True
    ) == oracle.apply_batch(seed_batch, True)

    # Second batch updates both products (triggering UPDATE+INSERT SCD2, obs, Cassandra, Redis)
    # and includes two invalid records to exercise partial DLQ failures too.
    fault_batch = [
        KafkaRecord("{", "groceries", 0, 3),
        KafkaRecord('{"bad": true}', "groceries", 0, 4),
        KafkaRecord(
            make_synthetic_event_json(
                external_sku="fault-sku-1",
                weight_raw="14 oz",
                shelf_price=4.5,
                observed_at=BASE_TIME + timedelta(days=1),
            ),
            "groceries",
            0,
            5,
        ),
        KafkaRecord(
            make_synthetic_event_json(
                external_sku="fault-sku-2",
                weight_raw="8 ct",
                shelf_price=3.5,
                observed_at=BASE_TIME + timedelta(days=1),
            ),
            "household",
            0,
            6,
        ),
    ]

    if target == "pg":
        db.schedule_fault(stage, trigger_call)
    elif target == "cassandra":
        cass.schedule_fault(trigger_call)
    elif target == "redis":
        redis.schedule_fault(trigger_call)
    elif target == "dlq":
        dlq_tx.schedule_fault(stage, trigger_call)  # type: ignore[arg-type]

    with pytest.raises(RuntimeError):
        process_batch(fault_batch, db, cass_sink, redis_sink, dlq_sink, True)

    # Mid-failure Postgres state must remain structurally valid with no half-committed SCD2 rows.
    assert assert_postgres_scd2_invariants(db.inner) == []

    # Retrying the same batch must converge cleanly across all sinks.
    got = process_batch(fault_batch, db, cass_sink, redis_sink, dlq_sink, True)
    exp = oracle.apply_batch(fault_batch, True)
    assert got == exp
    assert assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx) == []


def test_scenario5_dlq_failure_after_observation_conflict_rollback() -> None:
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _new_stack()
    init = [
        KafkaRecord(
            make_synthetic_event_json(
                external_sku="conflict-sku",
                weight_raw="16 oz",
                shelf_price=4.0,
                observed_at=BASE_TIME,
            ),
            "groceries",
            0,
            1,
        )
    ]
    assert process_batch(init, db, cass_sink, redis_sink, dlq_sink, True) == oracle.apply_batch(
        init, True
    )

    conflict_batch = [
        KafkaRecord(
            make_synthetic_event_json(
                external_sku="conflict-sku",
                weight_raw="16 oz",
                shelf_price=7.5,
                observed_at=BASE_TIME,
            ),
            "groceries",
            0,
            2,
        )
    ]
    dlq_tx.schedule_fault("dlq_send", 1)
    with pytest.raises(RuntimeError):
        process_batch(conflict_batch, db, cass_sink, redis_sink, dlq_sink, True)
    assert assert_postgres_scd2_invariants(db.inner) == []

    assert process_batch(
        conflict_batch, db, cass_sink, redis_sink, dlq_sink, True
    ) == oracle.apply_batch(conflict_batch, True)
    assert assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx) == []


@given(
    events=st.lists(
        st.tuples(
            st.sampled_from(["sku-1", "sku-2", "sku-3", "sku-4"]),
            st.sampled_from(["store-a", "store-b"]),
            st.sampled_from([4.0, 4.004, 4.005, 4.006, 4.25, 4.75, 5.0]),
            st.integers(min_value=0, max_value=45),
        ),
        min_size=1,
        max_size=40,
    )
)
@settings(max_examples=40, deadline=None)
def test_repricing_sketch_against_exact_oracle(
    events: list[tuple[str, str, float, int]],
) -> None:
    """Compare Count-Min repricing estimates against exact per-store repricing counts."""
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _new_stack()
    # Deduplicate (sku, region, day) deterministically so no conflicts occur in this property test.
    seen: set[tuple[str, str, int]] = set()
    records: list[KafkaRecord] = []
    for idx, (sku, region, price, day_offset) in enumerate(events):
        if (sku, region, day_offset) in seen:
            continue
        seen.add((sku, region, day_offset))
        records.append(
            KafkaRecord(
                make_synthetic_event_json(
                    retailer="fixture_mart",
                    external_sku=sku,
                    weight_raw="16 oz",
                    shelf_price=price,
                    observed_at=BASE_TIME + timedelta(days=day_offset),
                    region=region,
                    is_synthetic=False,
                ),
                "groceries",
                0,
                idx,
            )
        )
    if not records:
        return

    assert process_batch(records, db, cass_sink, redis_sink, dlq_sink) == oracle.apply_batch(
        records
    )
    assert assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx) == []

    # Also verify narrow-width CountMinSketch obeys >= exact without assuming exact equality.
    as_of, exact_counts, total_reprices = oracle.exact_repricing_counts()
    assert as_of is not None
    rows = [
        (obs.external_sku, obs.region, float(obs.shelf_price), obs.observed_at)
        for obs in oracle.observations.values()
        if obs.shelf_price is not None
    ]
    narrow = repricing_counts(rows, as_of, width=8, depth=3)
    for (_ret, sku), exact in exact_counts.items():
        assert narrow[sku] >= exact
        assert narrow[sku] <= total_reprices


_WEIGHT_CHOICES = [
    "16 oz",
    "1 lb",
    "453.592 g",
    "14 oz",
    "12 x 1.5 oz",
    "13.5 Fl Oz (Pack of 2)",
    "4 ct / 12 fl oz",
    "1 l",
    "1000 ml",
    "10 ct",
    "12 ct",
]


class StreamReplayStateMachine(RuleBasedStateMachine):
    """Stateful Hypothesis machine exercising replay, out-of-order, conflicts, and multi-faults."""

    committed_batches = Bundle("committed_batches")

    def __init__(self) -> None:
        super().__init__()
        (
            self.db,
            self.cass,
            self.redis,
            self.dlq_tx,
            self.cass_sink,
            self.redis_sink,
            self.dlq_sink,
            self.oracle,
        ) = _new_stack()
        self.next_offset = 1
        # Track accepted (sku, day) weights to avoid Bug #1 inside general multi-fault exploration.
        self.day_weight_by_sku: dict[tuple[str, str, int], str] = {}

    def _clear_faults(self) -> None:
        self.db.faults.clear()
        self.cass.faults.clear()
        self.redis.faults.clear()
        self.dlq_tx.faults.clear()

    def _run_with_fault_retries(
        self, batch: list[KafkaRecord], fault_specs: list[tuple[str, str, int]]
    ) -> None:
        self._clear_faults()
        for target, stage, call_idx in fault_specs:
            if target == "pg":
                self.db.schedule_fault(stage, call_idx)
            elif target == "cassandra":
                self.cass.schedule_fault(call_idx)
            elif target == "redis":
                self.redis.schedule_fault(call_idx)
            elif target == "dlq":
                self.dlq_tx.schedule_fault(stage, call_idx)  # type: ignore[arg-type]

        try:
            for _ in range(len(fault_specs) + 2):
                try:
                    got = process_batch(
                        batch, self.db, self.cass_sink, self.redis_sink, self.dlq_sink, False
                    )
                    exp = self.oracle.apply_batch(batch, False)
                    assert got == exp
                    return
                except RuntimeError:
                    assert assert_postgres_scd2_invariants(self.db.inner) == []
            raise AssertionError("Batch failed to recover within scheduled retry budget")
        finally:
            self._clear_faults()

    @rule(
        target=committed_batches,
        specs=st.lists(
            st.tuples(
                st.sampled_from(["fx-a", "fx-b"]),
                st.sampled_from(["sku-1", "sku-2", "sku-3"]),
                st.sampled_from(["store-a", "store-b"]),
                st.integers(min_value=-5, max_value=35),
                st.sampled_from(_WEIGHT_CHOICES),
                st.sampled_from([None, 3.5, 3.504, 3.51, 4.25]),
                st.sampled_from(
                    ["valid", "duplicate_in_batch", "conflict_price", "bad_json", "bad_unit"]
                ),
            ),
            min_size=1,
            max_size=6,
        ),
        fault_specs=st.lists(
            st.sampled_from(
                [
                    ("pg", "pg_obs_insert", 1),
                    ("pg", "pg_scd2_insert", 1),
                    ("cassandra", "cassandra_execute", 1),
                    ("cassandra", "cassandra_execute", 2),
                    ("redis", "redis_eval", 1),
                    ("dlq", "dlq_send", 1),
                ]
            ),
            max_size=2,
        ),
    )
    def emit_batch(
        self,
        specs: list[tuple[str, str, str, int, str, float | None, str]],
        fault_specs: list[tuple[str, str, int]],
    ) -> list[KafkaRecord]:
        batch: list[KafkaRecord] = []
        last_valid_raw: str | None = None
        for retailer, sku, region, day_offset, weight_raw, price, kind in specs:
            ts = BASE_TIME + timedelta(days=day_offset)
            offset = self.next_offset
            self.next_offset += 1

            if kind == "bad_json":
                batch.append(KafkaRecord("{", "groceries", 0, offset))
                continue
            if kind == "bad_unit":
                raw = make_synthetic_event_json(
                    retailer=retailer,
                    external_sku=sku,
                    weight_raw="10 hogsheads",
                    shelf_price=price,
                    observed_at=ts,
                    region=region,
                    is_synthetic=False,
                )
                batch.append(KafkaRecord(raw, "groceries", 0, offset))
                continue
            if kind == "duplicate_in_batch" and last_valid_raw is not None:
                batch.append(KafkaRecord(last_valid_raw, "groceries", 0, offset))
                continue

            key = (retailer, sku, day_offset)
            chosen_weight = self.day_weight_by_sku.get(key, weight_raw)
            self.day_weight_by_sku.setdefault(key, chosen_weight)
            chosen_price = 9.99 if kind == "conflict_price" else price
            raw = make_synthetic_event_json(
                retailer=retailer,
                external_sku=sku,
                weight_raw=chosen_weight,
                shelf_price=chosen_price,
                observed_at=ts,
                region=region,
                is_synthetic=False,
            )
            last_valid_raw = raw
            batch.append(KafkaRecord(raw, "groceries", 0, offset))

        self._run_with_fault_retries(batch, fault_specs)
        return batch

    @rule(
        batch=committed_batches,
        fault_specs=st.lists(
            st.sampled_from(
                [
                    ("cassandra", "cassandra_execute", 1),
                    ("redis", "redis_eval", 1),
                    ("dlq", "dlq_send", 1),
                ]
            ),
            max_size=2,
        ),
    )
    def replay_committed_batch(
        self, batch: list[KafkaRecord], fault_specs: list[tuple[str, str, int]]
    ) -> None:
        self._run_with_fault_retries(batch, fault_specs)

    @invariant()
    def sinks_match_independent_oracle(self) -> None:
        assert (
            assert_converged_state(
                self.oracle, self.db.inner, self.cass.inner, self.redis.inner, self.dlq_tx
            )
            == []
        )


TestStreamReplayStateMachine = StreamReplayStateMachine.TestCase
TestStreamReplayStateMachine.settings = settings(
    max_examples=25, stateful_step_count=12, deadline=None
)
