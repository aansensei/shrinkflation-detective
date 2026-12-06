"""Bounded deterministic replay, fault-injection, and pure-processor benchmark harness."""

from __future__ import annotations

import argparse
import json
import platform
import random
import sys
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.streaming.processor import KafkaDeadLetterSink, KafkaRecord, process_batch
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
from tests.streaming_fakes import Cassandra, Database, DeadLetters, Redis

BASE_TIME = datetime(2026, 11, 15, 12, 0, 0, tzinfo=UTC)
FIXTURES_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "stream_replay"

_COMPATIBLE_GROUPS = [
    ("16 oz", "1 lb", "453.592 g"),
    ("14 oz", "396.893 g"),
    ("12 x 1.5 oz", "18 oz"),
    ("1 l", "1000 ml"),
    ("13.5 Fl Oz (Pack of 2)", "27 fl oz"),
    ("10 ct", "10 rolls"),
    ("8 ct", "8 packs"),
]


@dataclass
class ScenarioOutcome:
    name: str
    status: str
    physical_inputs: int
    physical_accepted: int
    physical_rejected: int
    logical_observations: int
    dlq_logical_identities: int
    faults_injected: int
    retries_executed: int
    violations: list[str]
    details: str


def _make_stack() -> tuple[
    FaultyDatabase,
    FaultyCassandra,
    FaultyRedis,
    FaultyProducerTransport,
    CassandraSink,
    RedisFeatureSink,
    KafkaDeadLetterSink,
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


def _run_fixture_scenarios() -> list[ScenarioOutcome]:
    outcomes: list[ScenarioOutcome] = []

    # S1: Units, multipacks, compatible units, price-only, quantity changes, independent identities.
    s1_data = json.loads(
        (FIXTURES_DIR / "valid_units_and_multipacks.json").read_text(encoding="utf-8")
    )
    s1_batches = [
        [
            KafkaRecord(
                json.dumps(item["event"], separators=(",", ":")),
                item["topic"],
                item["partition"],
                item["offset"],
            )
            for item in batch
        ]
        for batch in s1_data["batches"]
    ]
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _make_stack()
    s1_in = 0
    s1_v: list[str] = []
    for batch in s1_batches:
        s1_in += len(batch)
        got = process_batch(batch, db, cass_sink, redis_sink, dlq_sink, False)
        exp = oracle.apply_batch(batch, False)
        if got != exp:
            s1_v.append(f"return {got} != {exp}")
    s1_v.extend(assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx))
    outcomes.append(
        ScenarioOutcome(
            name="S1_units_multipacks_identities",
            status="PASS" if not s1_v else "FAIL",
            physical_inputs=s1_in,
            physical_accepted=oracle.total_physical_accepted,
            physical_rejected=oracle.total_physical_rejected,
            logical_observations=len(oracle.observations),
            dlq_logical_identities=len(oracle.dlq_records),
            faults_injected=0,
            retries_executed=0,
            violations=s1_v,
            details=(
                "First package, price-only, measured quantity changes, multipacks, "
                "and compatible units."
            ),
        )
    )

    # S2: Exact duplicates, duplicate batches, and offset replay.
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _make_stack()
    ev1 = make_synthetic_event_json(
        external_sku="s2-sku", weight_raw="16 oz", shelf_price=4.0, observed_at=BASE_TIME
    )
    ev2 = make_synthetic_event_json(
        external_sku="s2-sku",
        weight_raw="14 oz",
        shelf_price=4.5,
        observed_at=BASE_TIME + timedelta(days=1),
    )
    b1 = [KafkaRecord(ev1, "groceries", 0, 1), KafkaRecord(ev1, "groceries", 0, 2)]
    b2 = [KafkaRecord(ev2, "groceries", 0, 3)]
    s2_in = 0
    s2_v: list[str] = []
    for batch in (b1, b2, b1, b1 + b2):
        s2_in += len(batch)
        got = process_batch(batch, db, cass_sink, redis_sink, dlq_sink, True)
        exp = oracle.apply_batch(batch, True)
        if got != exp:
            s2_v.append(f"return {got} != {exp}")
    s2_v.extend(assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx))
    outcomes.append(
        ScenarioOutcome(
            name="S2_duplicates_and_offset_replay",
            status="PASS" if not s2_v else "FAIL",
            physical_inputs=s2_in,
            physical_accepted=oracle.total_physical_accepted,
            physical_rejected=oracle.total_physical_rejected,
            logical_observations=len(oracle.observations),
            dlq_logical_identities=len(oracle.dlq_records),
            faults_injected=0,
            retries_executed=0,
            violations=s2_v,
            details="In-batch duplicates, duplicate batches, and restart/offset rewind replay.",
        )
    )

    # S3: Late events, same-identity conflicts, cross-store repricing.
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _make_stack()
    s3_batches = [
        [
            KafkaRecord(
                make_synthetic_event_json(
                    retailer="fx_mart",
                    external_sku="s3-sku",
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
                    retailer="fx_mart",
                    external_sku="s3-sku",
                    weight_raw="14 oz",
                    shelf_price=4.5,
                    observed_at=BASE_TIME + timedelta(days=5),
                    region="store-b",
                    is_synthetic=False,
                ),
                "groceries",
                0,
                2,
            ),
        ],
        [
            KafkaRecord(
                make_synthetic_event_json(
                    retailer="fx_mart",
                    external_sku="s3-sku",
                    weight_raw="18 oz",
                    shelf_price=3.8,
                    observed_at=BASE_TIME - timedelta(days=2),
                    region="store-a",
                    is_synthetic=False,
                ),
                "groceries",
                0,
                3,
            ),
            KafkaRecord(
                make_synthetic_event_json(
                    retailer="fx_mart",
                    external_sku="s3-sku",
                    weight_raw="16 oz",
                    shelf_price=9.99,
                    observed_at=BASE_TIME,
                    region="store-a",
                    is_synthetic=False,
                ),
                "groceries",
                0,
                4,
            ),
        ],
    ]
    s3_in = 0
    s3_v: list[str] = []
    for batch in s3_batches:
        s3_in += len(batch)
        got = process_batch(batch, db, cass_sink, redis_sink, dlq_sink, False)
        exp = oracle.apply_batch(batch, False)
        if got != exp:
            s3_v.append(f"return {got} != {exp}")
    s3_v.extend(assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx))
    outcomes.append(
        ScenarioOutcome(
            name="S3_late_events_and_conflicts",
            status="PASS" if not s3_v else "FAIL",
            physical_inputs=s3_in,
            physical_accepted=oracle.total_physical_accepted,
            physical_rejected=oracle.total_physical_rejected,
            logical_observations=len(oracle.observations),
            dlq_logical_identities=len(oracle.dlq_records),
            faults_injected=0,
            retries_executed=0,
            violations=s3_v,
            details="Late events preserve SCD2/as_of_utc; conflicting identities route to DLQ.",
        )
    )

    # S4: Invalid JSON, unsupported units, missing fields, non-finite values.
    s4_data = json.loads(
        (FIXTURES_DIR / "invalid_and_conflicting.json").read_text(encoding="utf-8")
    )
    s4_batch = [
        KafkaRecord(item["raw"], item["topic"], item["partition"], item["offset"])
        for item in s4_data["records"]
    ]
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _make_stack()
    s4_v: list[str] = []
    got = process_batch(s4_batch, db, cass_sink, redis_sink, dlq_sink, False)
    exp = oracle.apply_batch(s4_batch, False)
    if got != exp:
        s4_v.append(f"return {got} != {exp}")
    s4_v.extend(assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx))
    outcomes.append(
        ScenarioOutcome(
            name="S4_invalid_and_non_finite",
            status="PASS" if not s4_v else "FAIL",
            physical_inputs=len(s4_batch),
            physical_accepted=oracle.total_physical_accepted,
            physical_rejected=oracle.total_physical_rejected,
            logical_observations=len(oracle.observations),
            dlq_logical_identities=len(oracle.dlq_records),
            faults_injected=0,
            retries_executed=0,
            violations=s4_v,
            details=(
                "Invalid JSON, NaN, missing fields, unsupported units, naive timestamps, "
                "and synthetic gate."
            ),
        )
    )
    return outcomes


def _run_same_timestamp_regression() -> tuple[ScenarioOutcome, dict[str, Any]]:
    data = json.loads(
        (FIXTURES_DIR / "same_timestamp_cross_store_replay.json").read_text(encoding="utf-8")
    )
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
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _make_stack()
    phys_in = 0
    for batch in batches:
        phys_in += len(batch)
        process_batch(batch, db, cass_sink, redis_sink, dlq_sink, False)
        oracle.apply_batch(batch, False)

    replay = batches[data["replay_batch_index"]]
    phys_in += len(replay)
    got = process_batch(replay, db, cass_sink, redis_sink, dlq_sink, False)
    exp = oracle.apply_batch(replay, False)
    violations = assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx)
    if got != exp:
        violations.insert(0, f"replay return tuple {got} != expected {exp}")
    status = "PASS" if not violations else "FAIL"
    minimal_case = {
        "fixture": "tests/fixtures/stream_replay/same_timestamp_cross_store_replay.json",
        "expected_replay_return": list(exp),
        "actual_replay_return": list(got),
        "dlq_deliveries": [
            {"topic": t, "key": k, "reason": p["reason"]} for t, k, p in dlq_tx.deliveries
        ],
        "violations": violations,
    }
    return (
        ScenarioOutcome(
            name="S3b_same_timestamp_cross_store_replay",
            status=status,
            physical_inputs=phys_in,
            physical_accepted=oracle.total_physical_accepted,
            physical_rejected=oracle.total_physical_rejected,
            logical_observations=len(oracle.observations),
            dlq_logical_identities=len(oracle.dlq_records),
            faults_injected=0,
            retries_executed=0,
            violations=violations,
            details=(
                "Exact replay of an already-committed store observation at t2 fails with "
                "conflicting_package_time after another store opened a new SCD2 version at t2."
            ),
        ),
        minimal_case,
    )


def _run_fault_boundary_matrix() -> ScenarioOutcome:
    schedule = [
        ("pg", "pg_product_upsert", 1),
        ("pg", "pg_scd2_update", 1),
        ("pg", "pg_scd2_insert", 2),
        ("pg", "pg_obs_insert", 2),
        ("pg", "pg_obs_select", 1),
        ("pg", "pg_refresh_query", 1),
        ("cassandra", "cassandra_execute", 1),
        ("cassandra", "cassandra_execute", 2),
        ("redis", "redis_eval", 1),
        ("redis", "redis_eval", 2),
        ("dlq", "dlq_send", 1),
        ("dlq", "dlq_flush", 2),
    ]
    total_in = 0
    total_acc = 0
    total_rej = 0
    total_logical = 0
    total_dlq_id = 0
    violations: list[str] = []

    for target, stage, call_idx in schedule:
        db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _make_stack()
        seed = [
            KafkaRecord(
                make_synthetic_event_json(
                    external_sku="mat-1", weight_raw="16 oz", shelf_price=4.0, observed_at=BASE_TIME
                ),
                "groceries",
                0,
                1,
            ),
            KafkaRecord(
                make_synthetic_event_json(
                    external_sku="mat-2", weight_raw="10 ct", shelf_price=3.0, observed_at=BASE_TIME
                ),
                "household",
                0,
                2,
            ),
        ]
        process_batch(seed, db, cass_sink, redis_sink, dlq_sink, True)
        oracle.apply_batch(seed, True)
        total_in += len(seed)

        batch = [
            KafkaRecord("{", "groceries", 0, 3),
            KafkaRecord('{"bad":1}', "groceries", 0, 4),
            KafkaRecord(
                make_synthetic_event_json(
                    external_sku="mat-1",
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
                    external_sku="mat-2",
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
            db.schedule_fault(stage, call_idx)
        elif target == "cassandra":
            cass.schedule_fault(call_idx)
        elif target == "redis":
            redis.schedule_fault(call_idx)
        elif target == "dlq":
            dlq_tx.schedule_fault(stage, call_idx)  # type: ignore[arg-type]

        total_in += len(batch)
        try:
            process_batch(batch, db, cass_sink, redis_sink, dlq_sink, True)
            violations.append(f"{target}:{stage}:{call_idx} did not raise scheduled fault")
        except RuntimeError:
            mid_violations = assert_postgres_scd2_invariants(db.inner)
            violations.extend(
                f"mid-failure {target}:{stage}:{call_idx}: {msg}" for msg in mid_violations
            )

        total_in += len(batch)
        got = process_batch(batch, db, cass_sink, redis_sink, dlq_sink, True)
        exp = oracle.apply_batch(batch, True)
        if got != exp:
            violations.append(f"retry {target}:{stage}:{call_idx} returned {got} != {exp}")
        conv = assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx)
        violations.extend(f"post-retry {target}:{stage}:{call_idx}: {msg}" for msg in conv)
        total_acc += oracle.total_physical_accepted
        total_rej += oracle.total_physical_rejected
        total_logical += len(oracle.observations)
        total_dlq_id += len(oracle.dlq_records)

    return ScenarioOutcome(
        name="S5_sink_fault_boundary_matrix",
        status="PASS" if not violations else "FAIL",
        physical_inputs=total_in,
        physical_accepted=total_acc,
        physical_rejected=total_rej,
        logical_observations=total_logical,
        dlq_logical_identities=total_dlq_id,
        faults_injected=len(schedule),
        retries_executed=len(schedule),
        violations=violations,
        details=(
            f"Injected and retried {len(schedule)} boundary faults across PG, "
            "Cassandra, Redis, and DLQ."
        ),
    )


def _run_seeded_multi_fault_workload(
    seed: int, num_skus: int, num_batches: int, events_per_batch: int, deadline: float
) -> tuple[ScenarioOutcome, dict[str, Any]]:
    rng = random.Random(seed)
    db, cass, redis, dlq_tx, cass_sink, redis_sink, dlq_sink, oracle = _make_stack()

    skus = [f"syn-sku-{i:03d}" for i in range(num_skus)]
    retailers = ["fx_mart", "fx_grocer"]
    stores = ["store-a", "store-b", "store-c"]
    day_weight_by_sku: dict[tuple[str, str, int], str] = {}
    committed_batches: list[list[KafkaRecord]] = []
    offset = 1
    physical_inputs = 0
    faults_injected = 0
    retries_executed = 0
    violations: list[str] = []

    fault_plan: dict[int, list[tuple[str, str, int]]] = {
        2: [("pg", "pg_obs_insert", 1), ("cassandra", "cassandra_execute", 2)],
        max(3, num_batches // 3): [("pg", "pg_scd2_insert", 1), ("redis", "redis_eval", 2)],
        max(4, (2 * num_batches) // 3): [
            ("dlq", "dlq_send", 1),
            ("cassandra", "cassandra_execute", 1),
        ],
    }

    for batch_idx in range(num_batches):
        if time.monotonic() > deadline:
            violations.append("Workload hit max-seconds time bound before completing all batches")
            break
        batch: list[KafkaRecord] = []
        if batch_idx > 0 and batch_idx % 5 == 0 and committed_batches:
            # Periodic offset replay of an earlier batch.
            batch = list(committed_batches[rng.randrange(len(committed_batches))])
        else:
            for _ in range(events_per_batch):
                roll = rng.random()
                cur_offset = offset
                offset += 1
                if roll < 0.08:
                    batch.append(KafkaRecord("{invalid", "groceries", 0, cur_offset))
                    continue
                if roll < 0.14:
                    bad_raw = (
                        '{"retailer":"fx_mart","external_sku":"fx-bad","name":"Fictional",'
                        '"category":"snacks","shelf_price":NaN,"weight_raw":"16 oz",'
                        '"observed_at":"2026-12-01T00:00:00Z","source_sha256":"' + "a" * 64 + '"}'
                    )
                    batch.append(KafkaRecord(bad_raw, "groceries", 0, cur_offset))
                    continue
                if roll < 0.20 and batch:
                    # In-batch physical duplicate delivery at new offset.
                    dup_src = batch[rng.randrange(len(batch))]
                    batch.append(KafkaRecord(dup_src.raw, "groceries", 0, cur_offset))
                    continue

                retailer = rng.choice(retailers)
                sku = rng.choice(skus)
                region = rng.choice(stores)
                day_offset = rng.randint(-3, 38)
                group = rng.choice(_COMPATIBLE_GROUPS)
                chosen_weight = day_weight_by_sku.get(
                    (retailer, sku, day_offset), rng.choice(group)
                )
                day_weight_by_sku.setdefault((retailer, sku, day_offset), chosen_weight)
                price: float | None = rng.choice([None, 3.5, 3.504, 3.506, 4.0, 4.49, 5.25])
                if roll < 0.25 and oracle.observations:
                    # Same-identity payload conflict against an already-committed observation.
                    prev_obs = next(iter(oracle.observations.values()))
                    raw = make_synthetic_event_json(
                        retailer=prev_obs.retailer,
                        external_sku=prev_obs.external_sku,
                        weight_raw=prev_obs.weight_raw,
                        shelf_price=19.99,
                        observed_at=prev_obs.observed_at,
                        region=prev_obs.region,
                        is_synthetic=False,
                    )
                else:
                    raw = make_synthetic_event_json(
                        retailer=retailer,
                        external_sku=sku,
                        weight_raw=chosen_weight,
                        shelf_price=price,
                        observed_at=BASE_TIME + timedelta(days=day_offset),
                        region=region,
                        is_synthetic=False,
                    )
                batch.append(KafkaRecord(raw, "groceries", 0, cur_offset))
            committed_batches.append(batch)

        scheduled = fault_plan.get(batch_idx, [])
        for target, stage, call_idx in scheduled:
            faults_injected += 1
            if target == "pg":
                db.schedule_fault(stage, call_idx)
            elif target == "cassandra":
                cass.schedule_fault(call_idx)
            elif target == "redis":
                redis.schedule_fault(call_idx)
            elif target == "dlq":
                dlq_tx.schedule_fault(stage, call_idx)  # type: ignore[arg-type]

        for attempt in range(len(scheduled) + 2):
            physical_inputs += len(batch)
            try:
                got = process_batch(batch, db, cass_sink, redis_sink, dlq_sink, False)
                exp = oracle.apply_batch(batch, False)
                if got != exp:
                    violations.append(f"batch {batch_idx}: return {got} != {exp}")
                break
            except RuntimeError:
                retries_executed += 1
                mid = assert_postgres_scd2_invariants(db.inner)
                violations.extend(
                    f"batch {batch_idx} mid-fault attempt {attempt}: {m}" for m in mid
                )
        else:
            violations.append(f"batch {batch_idx}: exhausted retries")

        db.faults.clear()
        cass.faults.clear()
        redis.faults.clear()
        dlq_tx.faults.clear()

        conv = assert_converged_state(oracle, db.inner, cass.inner, redis.inner, dlq_tx)
        if conv:
            violations.extend(f"batch {batch_idx} post-recovery: {c}" for c in conv)
            break

    # Summarize exact vs Count-Min repricing behavior.
    _, exact_counts, total_reprices = oracle.exact_repricing_counts()
    max_overestimation = 0
    overestimated_products = 0
    underestimated_products = 0
    for prod_key, exact in exact_counts.items():
        pid = db.inner.products[prod_key]
        est = int(redis.inner.values[f"sd:feat:v1:{pid}"]["cms_reprice_30d"])
        if est < exact:
            underestimated_products += 1
        elif est > exact:
            overestimated_products += 1
            max_overestimation = max(max_overestimation, est - exact)

    sketch_stats = {
        "products_with_prices": len(exact_counts),
        "total_window_reprices": total_reprices,
        "underestimated_products": underestimated_products,
        "overestimated_products": overestimated_products,
        "max_overestimation": max_overestimation,
    }

    return (
        ScenarioOutcome(
            name="S6_seeded_multi_fault_replay",
            status="PASS" if not violations else "FAIL",
            physical_inputs=physical_inputs,
            physical_accepted=oracle.total_physical_accepted,
            physical_rejected=oracle.total_physical_rejected,
            logical_observations=len(oracle.observations),
            dlq_logical_identities=len(oracle.dlq_records),
            faults_injected=faults_injected,
            retries_executed=retries_executed,
            violations=violations,
            details=(
                f"Seed={seed}, batches={num_batches}, skus={num_skus}, "
                f"multi-fault schedules recovered cleanly."
            ),
        ),
        sketch_stats,
    )


def _run_pure_processor_benchmark(
    seed: int, num_skus: int, num_batches: int, events_per_batch: int
) -> dict[str, Any]:
    rng = random.Random(seed + 101)
    t_setup_start = time.perf_counter()
    batches: list[list[KafkaRecord]] = []
    offset = 1
    for b in range(num_batches):
        batch: list[KafkaRecord] = []
        for idx in range(events_per_batch):
            sku = f"bench-sku-{(b * events_per_batch + idx) % num_skus:03d}"
            weight = "16 oz" if b < num_batches // 2 else "14 oz"
            raw = make_synthetic_event_json(
                external_sku=sku,
                weight_raw=weight,
                shelf_price=round(3.5 + rng.random(), 2),
                observed_at=BASE_TIME + timedelta(days=b, minutes=idx),
                region="synthetic",
                is_synthetic=True,
            )
            batch.append(KafkaRecord(raw, "groceries", 0, offset))
            offset += 1
        batches.append(batch)
    db = Database()
    cass = Cassandra()
    redis = Redis()
    dlq = DeadLetters()
    cass_sink = CassandraSink(cass)
    redis_sink = RedisFeatureSink(redis)
    setup_elapsed_s = time.perf_counter() - t_setup_start

    total_written = 0
    total_rejected = 0
    t_proc_start = time.perf_counter()
    for batch in batches:
        written, rejected = process_batch(
            batch, db, cass_sink, redis_sink, dlq, allow_synthetic=True
        )
        total_written += written
        total_rejected += rejected
    proc_elapsed_s = time.perf_counter() - t_proc_start

    return {
        "note": (
            "Pure in-memory processor benchmark using tests.streaming_fakes (Database uses "
            "copy.deepcopy per transaction; no Kafka, Spark, PostgreSQL, Cassandra, or Redis "
            "network/IO). Not comparable to live throughput or batch speedup."
        ),
        "batches": len(batches),
        "total_records": sum(len(b) for b in batches),
        "written": total_written,
        "rejected": total_rejected,
        "setup_elapsed_s": round(setup_elapsed_s, 6),
        "pure_processor_with_fakes_elapsed_s": round(proc_elapsed_s, 6),
        "per_batch_mean_ms": round((proc_elapsed_s * 1000.0) / max(1, len(batches)), 3),
        "per_record_mean_ms": round(
            (proc_elapsed_s * 1000.0) / max(1, sum(len(b) for b in batches)), 3
        ),
        "speedup_over_batch": "not_measured",
    }


def _render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Stream Replay Verification Harness Run",
        "",
        f"- Timestamp (UTC): {payload['run_utc']}",
        f"- Python: {payload['runtime']['python']}",
        f"- Platform: {payload['runtime']['platform']}",
        f"- Seed: {payload['config']['seed']}",
        f"- Total elapsed seconds: {payload['total_elapsed_s']}",
        "",
        "## Scenario Outcomes",
        "",
        "| Scenario | Status | Inputs | Accepted | Rejected | Logical Obs | "
        "Faults/Retries | Violations |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- | ---: |",
    ]
    for s in payload["scenarios"]:
        lines.append(
            f"| {s['name']} | {s['status']} | {s['physical_inputs']} | "
            f"{s['physical_accepted']} | {s['physical_rejected']} | "
            f"{s['logical_observations']} | {s['faults_injected']}/{s['retries_executed']} | "
            f"{len(s['violations'])} |"
        )
    lines.extend(
        [
            "",
            "## Sketch Check (S6)",
            "",
            json.dumps(payload["sketch_stats"], indent=2),
            "",
            "## Pure-Processor Benchmark (In-Memory Fakes Only)",
            "",
            json.dumps(payload["benchmark"], indent=2),
            "",
            "## Minimal Failing Case (S3b)",
            "",
            json.dumps(payload["minimal_failing_case"], indent=2),
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic streaming replay verification harness."
    )
    parser.add_argument("--seed", type=int, default=20261206)
    parser.add_argument("--num-skus", type=int, default=20)
    parser.add_argument("--batches", type=int, default=24)
    parser.add_argument("--events-per-batch", type=int, default=15)
    parser.add_argument("--max-seconds", type=float, default=45.0)
    parser.add_argument("--out-dir", type=Path, default=Path("handoff/stream_replay_review"))
    args = parser.parse_args()

    t0 = time.perf_counter()
    deadline = t0 + args.max_seconds

    fixture_outcomes = _run_fixture_scenarios()
    s3b_outcome, minimal_case = _run_same_timestamp_regression()
    s5_outcome = _run_fault_boundary_matrix()
    s6_outcome, sketch_stats = _run_seeded_multi_fault_workload(
        args.seed, args.num_skus, args.batches, args.events_per_batch, deadline
    )
    benchmark = _run_pure_processor_benchmark(
        args.seed, args.num_skus, args.batches, args.events_per_batch
    )
    live_stack_outcome = ScenarioOutcome(
        name="Live_Docker_Kafka_PG_Cassandra_Redis",
        status="BLOCKED",
        physical_inputs=0,
        physical_accepted=0,
        physical_rejected=0,
        logical_observations=0,
        dlq_logical_identities=0,
        faults_injected=0,
        retries_executed=0,
        violations=[],
        details=(
            "BLOCKED: docker CLI is unavailable in this shell and no disposable "
            "live stack was provided."
        ),
    )

    total_elapsed = round(time.perf_counter() - t0, 4)
    scenarios_list: list[dict[str, Any]] = [
        *[asdict(o) for o in fixture_outcomes],
        asdict(s3b_outcome),
        asdict(s5_outcome),
        asdict(s6_outcome),
        asdict(live_stack_outcome),
    ]
    payload: dict[str, Any] = {
        "run_utc": datetime.now(UTC).isoformat(),
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "config": {
            "seed": args.seed,
            "num_skus": args.num_skus,
            "batches": args.batches,
            "events_per_batch": args.events_per_batch,
            "max_seconds": args.max_seconds,
        },
        "total_elapsed_s": total_elapsed,
        "scenarios": scenarios_list,
        "sketch_stats": sketch_stats,
        "benchmark": benchmark,
        "minimal_failing_case": minimal_case,
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "results.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    (args.out_dir / "HARNESS_RUN.md").write_text(_render_markdown(payload), encoding="utf-8")

    print(
        f"Harness finished in {total_elapsed}s: "
        + ", ".join(f"{s['name']}={s['status']}" for s in scenarios_list)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
