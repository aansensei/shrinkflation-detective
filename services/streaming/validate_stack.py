"""Deterministic offline contract checks and partial live-service probes for the streaming stack."""

from __future__ import annotations

import argparse
import copy
import json
import os
import socket
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from services.streaming.processor import KafkaRecord, process_batch
from services.streaming.sinks import CassandraSink, RedisFeatureSink

DEFAULT_FIXTURES_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "stream_replay"
DEFAULT_POSTGRES_DIR = Path(__file__).resolve().parents[2] / "db" / "postgres"


class StreamingValidationError(RuntimeError):
    """Raised when required probe endpoints are unreachable or a stack contract fails."""


class _MemoryCursor:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.rows = rows

    def fetchone(self) -> tuple[Any, ...] | None:
        return self.rows[0] if self.rows else None

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows


class _MemoryDatabase:
    def __init__(self) -> None:
        self.products: dict[tuple[str, str], int] = {}
        self.packages: dict[int, list[dict[str, Any]]] = {}
        self.observations: dict[tuple[int, str, datetime], tuple[Any, ...]] = {}

    @contextmanager
    def transaction(self) -> Iterator[None]:
        saved = copy.deepcopy((self.products, self.packages, self.observations))
        try:
            yield
        except Exception:
            self.products, self.packages, self.observations = saved
            raise

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> _MemoryCursor:
        if query.startswith("INSERT INTO products"):
            key = (str(params[1]), str(params[0]))
            if key not in self.products:
                self.products[key] = len(self.products) + 1
            return _MemoryCursor([(self.products[key],)])
        if query.startswith("SELECT weight_raw"):
            active = [row for row in self.packages.get(int(params[0]), []) if row["current"]]
            return _MemoryCursor([active[0]["state"]] if active else [])
        if query.startswith("UPDATE product_package_scd2"):
            for row in self.packages[int(params[1])]:
                if row["current"]:
                    row["current"] = False
                    row["valid_to"] = params[0]
            return _MemoryCursor([])
        if query.startswith("INSERT INTO product_package_scd2"):
            self.packages.setdefault(int(params[0]), []).append(
                {"state": params[1:], "current": True, "valid_to": None}
            )
            return _MemoryCursor([])
        if query.startswith("INSERT INTO stream_price_observations"):
            obs_key = (int(params[0]), str(params[1]), params[2])
            self.observations.setdefault(obs_key, params)
            return _MemoryCursor([])
        if query.startswith("SELECT event_fingerprint"):
            obs = self.observations.get((int(params[0]), str(params[1]), params[2]))
            return _MemoryCursor([(obs[4],)] if obs is not None else [])
        if query.startswith("SELECT MAX"):
            return _MemoryCursor([(max((k[2] for k in self.observations), default=None),)])
        if query.startswith("SELECT product_id, region, shelf_price"):
            return _MemoryCursor(
                [(p[0], p[1], p[3], p[2]) for p in self.observations.values() if p[3] is not None]
            )
        if query.startswith("WITH history"):
            rows: list[tuple[Any, ...]] = []
            for pid, versions in self.packages.items():
                current = next(row for row in versions if row["current"])["state"]
                prior = versions[-2]["state"] if len(versions) > 1 else None
                delta = (
                    (current[1] / prior[1] - 1) * 100
                    if prior is not None and current[2] == prior[2]
                    else None
                )
                rows.append((pid, delta))
            return _MemoryCursor(rows)
        raise AssertionError(f"Unrecognized SQL contract query: {query}")


class _MemoryCassandra:
    def __init__(self) -> None:
        self.values: dict[tuple[Any, ...], tuple[Any, ...]] = {}
        self.fail_once = False

    def prepare(self, query: str) -> str:
        assert "USING TIMESTAMP" in query
        return query

    def execute(self, statement: str, parameters: tuple[Any, ...]) -> None:
        del statement
        if self.fail_once:
            self.fail_once = False
            raise RuntimeError("Injected Cassandra transient write failure")
        key = parameters[:3]
        ts = int(parameters[10])
        prior = self.values.get(key)
        if prior is None or int(prior[10]) <= ts:
            self.values[key] = parameters


class _MemoryRedis:
    def __init__(self) -> None:
        self.values: dict[str, dict[str, str]] = {}
        self.ttls: dict[str, int] = {}

    def eval(self, script: str, numkeys: int, *args: Any) -> int:
        del script
        assert numkeys == 1
        key = str(args[0])
        as_of = str(args[1])
        ttl = int(args[2])
        bucket = self.values.setdefault(key, {})
        current = bucket.get("as_of_utc")
        if current is not None and current > as_of:
            return 0
        bucket.pop("weight_delta_pct", None)
        bucket.pop("cms_reprice_30d", None)
        bucket["as_of_utc"] = as_of
        pairs = args[3:]
        for idx in range(0, len(pairs), 2):
            bucket[str(pairs[idx])] = str(pairs[idx + 1])
        self.ttls[key] = ttl
        return 1


class _MemoryDeadLetters:
    def __init__(self) -> None:
        self.records: list[tuple[KafkaRecord, str]] = []

    def write(self, record: KafkaRecord, reason: str) -> None:
        self.records.append((record, reason))


def _load_valid_batches(path: Path) -> tuple[bool, list[list[KafkaRecord]]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    allow_synthetic = bool(payload.get("allow_synthetic", False))
    batches: list[list[KafkaRecord]] = [
        [
            KafkaRecord(
                raw=json.dumps(item["event"], separators=(",", ":")),
                topic=str(item["topic"]),
                partition=int(item["partition"]),
                offset=int(item["offset"]),
            )
            for item in batch
        ]
        for batch in payload["batches"]
    ]
    return allow_synthetic, batches


def validate_offline_contracts(fixtures_dir: Path = DEFAULT_FIXTURES_DIR) -> dict[str, Any]:
    """Verify replay, dedup, late events, sink repair, and batch equivalence offline."""
    t0 = time.perf_counter()
    if not fixtures_dir.is_dir():
        raise StreamingValidationError(f"Missing fixtures directory: {fixtures_dir}")

    batch_fixtures = ("valid_units_and_multipacks.json", "same_timestamp_cross_store_replay.json")
    total_written = 0
    total_rejected = 0
    backlog_sizes: list[int] = []

    for filename in batch_fixtures:
        allow_syn, batches = _load_valid_batches(fixtures_dir / filename)
        backlog_sizes.append(sum(len(batch) for batch in batches))

        # Path A: micro-batched incremental delivery plus replay pass.
        db_a, cass_a, redis_a, dlq_a = (
            _MemoryDatabase(),
            _MemoryCassandra(),
            _MemoryRedis(),
            _MemoryDeadLetters(),
        )
        for batch in batches:
            w, r = process_batch(
                batch, db_a, CassandraSink(cass_a), RedisFeatureSink(redis_a), dlq_a, allow_syn
            )
            total_written += w
            total_rejected += r
        for batch in batches:
            process_batch(
                batch, db_a, CassandraSink(cass_a), RedisFeatureSink(redis_a), dlq_a, allow_syn
            )

        # Path B: single flattened backlog delivery.
        flat_batch = [rec for batch in batches for rec in batch]
        db_b, cass_b, redis_b, dlq_b = (
            _MemoryDatabase(),
            _MemoryCassandra(),
            _MemoryRedis(),
            _MemoryDeadLetters(),
        )
        process_batch(
            flat_batch, db_b, CassandraSink(cass_b), RedisFeatureSink(redis_b), dlq_b, allow_syn
        )

        if (
            db_a.products != db_b.products
            or db_a.packages != db_b.packages
            or db_a.observations != db_b.observations
            or cass_a.values != cass_b.values
            or redis_a.values != redis_b.values
            or len(dlq_a.records) != len(dlq_b.records)
        ):
            raise StreamingValidationError(
                f"Batch equivalence failed between incremental and backlog modes for {filename}"
            )

    # Invalid contracts and identity conflicts fixture check.
    invalid_payload = json.loads((fixtures_dir / "invalid_and_conflicting.json").read_text("utf-8"))
    db_c, cass_c, redis_c, dlq_c = (
        _MemoryDatabase(),
        _MemoryCassandra(),
        _MemoryRedis(),
        _MemoryDeadLetters(),
    )
    invalid_records = [
        KafkaRecord(
            raw=str(row["raw"]),
            topic=str(row["topic"]),
            partition=int(row["partition"]),
            offset=int(row["offset"]),
        )
        for row in invalid_payload["records"]
    ]
    w_inv, r_inv = process_batch(
        invalid_records,
        db_c,
        CassandraSink(cass_c),
        RedisFeatureSink(redis_c),
        dlq_c,
        bool(invalid_payload.get("allow_synthetic", False)),
    )
    if w_inv != 0 or r_inv != len(invalid_records):
        raise StreamingValidationError(
            f"Expected {len(invalid_records)} invalid records rejected; got w={w_inv}, r={r_inv}"
        )
    dlq_reasons = sorted({reason for _rec, reason in dlq_c.records})

    # Sink failure recovery + late event ordering contract.
    allow_syn, sample_batches = _load_valid_batches(
        fixtures_dir / "valid_units_and_multipacks.json"
    )
    first_batch = sample_batches[0]
    db_r, cass_r, redis_r, dlq_r = (
        _MemoryDatabase(),
        _MemoryCassandra(),
        _MemoryRedis(),
        _MemoryDeadLetters(),
    )
    cass_r.fail_once = True
    failed_during_sink = False
    try:
        process_batch(
            first_batch, db_r, CassandraSink(cass_r), RedisFeatureSink(redis_r), dlq_r, allow_syn
        )
    except RuntimeError:
        failed_during_sink = True
    if not failed_during_sink:
        raise StreamingValidationError("Expected transient Cassandra failure simulation to raise")
    repaired_written, repaired_rejected = process_batch(
        first_batch, db_r, CassandraSink(cass_r), RedisFeatureSink(redis_r), dlq_r, allow_syn
    )
    if (
        repaired_written != len(first_batch)
        or repaired_rejected != 0
        or len(cass_r.values) != len(db_r.observations)
    ):
        raise StreamingValidationError("Sink retry failed to converge Postgres and Cassandra")

    # Late observation with altered size must not rewind active package version.
    late_event = {
        "retailer": "fixture_mart",
        "external_sku": "fx-chips-1",
        "name": "Fictional Kettle Chips",
        "brand": "Fictional Crunch",
        "category": "snacks",
        "shelf_price": 3.5,
        "promo_price": None,
        "weight_raw": "18 oz",
        "observed_at": "2026-11-10T12:00:00Z",
        "source_sha256": "9" * 64,
        "region": "store-a",
        "is_synthetic": False,
    }
    packages_before = copy.deepcopy(db_r.packages)
    w_late, r_late = process_batch(
        [KafkaRecord(json.dumps(late_event), "groceries", 0, 99)],
        db_r,
        CassandraSink(cass_r),
        RedisFeatureSink(redis_r),
        dlq_r,
        allow_syn,
    )
    if w_late != 1 or r_late != 0 or db_r.packages != packages_before:
        raise StreamingValidationError("Late out-of-order event mutated active SCD2 state")

    # Conflicting observation identity at an already ingested timestamp routes to DLQ cleanly.
    conflict_payload = json.loads(first_batch[0].raw)
    conflict_payload["shelf_price"] = 99.0
    w_conf, r_conf = process_batch(
        [KafkaRecord(json.dumps(conflict_payload), "groceries", 0, 100)],
        db_r,
        CassandraSink(cass_r),
        RedisFeatureSink(redis_r),
        dlq_r,
        allow_syn,
    )
    if w_conf != 0 or r_conf != 1 or dlq_r.records[-1][1] != "conflicting_observation_identity":
        raise StreamingValidationError("Identity conflict did not route to DLQ")

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "schema_version": 2,
        "mode": "offline_contracts",
        "full_stack_verified": False,
        "complete_live_services_verified": False,
        "live_services_verified": False,
        "summary": (
            "Offline deterministic processor contracts verified with in-memory fakes. "
            "Complete live services were not verified."
        ),
        "services_tcp_probed": [],
        "services_operations_exercised": [],
        "services_not_tested": ["kafka", "spark", "postgresql", "cassandra", "redis"],
        "fixtures_verified": list(batch_fixtures) + ["invalid_and_conflicting.json"],
        "batch_equivalence_verified": True,
        "sink_repair_verified": True,
        "late_event_preserved_scd2": True,
        "identity_conflict_dlq_verified": True,
        "backlog_fixture_sizes": backlog_sizes,
        "valid_fixture_writes": total_written,
        "valid_fixture_rejects": total_rejected,
        "dlq_reasons_observed": dlq_reasons,
        "duration_ms": duration_ms,
    }


def _check_tcp(host: str, port: int, label: str, timeout_seconds: float = 2.0) -> None:
    try:
        with socket.create_connection((host, port), timeout=timeout_seconds):
            return
    except OSError as exc:
        raise StreamingValidationError(
            f"Service {label} endpoint {host}:{port} is unreachable: {exc}"
        ) from exc


def validate_partial_service_probes(
    *,
    database_url: str | None = None,
    redis_url: str | None = None,
    kafka_bootstrap_servers: str | None = None,
    cassandra_host: str | None = None,
    postgres_dir: Path = DEFAULT_POSTGRES_DIR,
) -> dict[str, Any]:
    """Run TCP probes plus direct PostgreSQL/Redis checks with a no-op Cassandra adapter.

    This probe does not send or consume Kafka messages, does not execute Spark
    streaming, and does not write to Cassandra. Complete live services are never
    claimed as verified by this mode.
    """
    t0 = time.perf_counter()
    db_url = (database_url or os.getenv("DATABASE_URL") or "").strip()
    rd_url = (redis_url or os.getenv("REDIS_URL") or "").strip()
    kf_servers = (kafka_bootstrap_servers or os.getenv("KAFKA_BOOTSTRAP_SERVERS") or "").strip()
    if not db_url or not rd_url or not kf_servers:
        raise StreamingValidationError(
            "Partial service probes require DATABASE_URL, REDIS_URL, and KAFKA_BOOTSTRAP_SERVERS."
        )

    parsed_pg = urlparse(db_url)
    parsed_rd = urlparse(rd_url)
    if not parsed_pg.hostname or not parsed_pg.port:
        raise StreamingValidationError("DATABASE_URL must specify host and port")
    if not parsed_rd.hostname or not parsed_rd.port:
        raise StreamingValidationError("REDIS_URL must specify host and port")
    kf_first = kf_servers.split(",")[0].strip()
    if ":" not in kf_first:
        raise StreamingValidationError("KAFKA_BOOTSTRAP_SERVERS must include host:port")
    kf_host, kf_port_str = kf_first.rsplit(":", 1)
    try:
        kf_port = int(kf_port_str)
    except ValueError as exc:
        raise StreamingValidationError("KAFKA_BOOTSTRAP_SERVERS port must be an integer") from exc

    tcp_probed = ["postgresql", "redis", "kafka"]
    _check_tcp(parsed_pg.hostname, parsed_pg.port, "PostgreSQL")
    _check_tcp(parsed_rd.hostname, parsed_rd.port, "Redis")
    _check_tcp(kf_host, kf_port, "Kafka")
    if cassandra_host:
        _check_tcp(cassandra_host, 9042, "Cassandra")
        tcp_probed.append("cassandra")

    try:
        import psycopg
        import redis as redis_lib
        from psycopg import sql
    except ImportError as exc:
        raise StreamingValidationError(
            f"Required service client driver is missing: {exc}"
        ) from exc

    run_schema = f"stream_val_{uuid4().hex[:12]}"
    scd2_sql = (postgres_dir / "001_scd2_schema.sql").read_text(encoding="utf-8")
    obs_sql = (postgres_dir / "003_stream_observations.sql").read_text(encoding="utf-8")

    # Intentional no-op adapter: Cassandra writes are not exercised in partial probe mode.
    class _NoopCassandraAdapter:
        def prepare(self, query: str) -> str:
            return query

        def execute(self, statement: str, parameters: tuple[Any, ...]) -> None:
            del statement, parameters

    dlq_records: list[tuple[KafkaRecord, str]] = []

    class _RecordingDlq:
        def write(self, record: KafkaRecord, reason: str) -> None:
            dlq_records.append((record, reason))

    redis_client = redis_lib.Redis.from_url(rd_url, decode_responses=True)
    redis_client.ping()

    now_iso = datetime(2026, 12, 13, 12, 0, tzinfo=UTC).isoformat()
    sample = KafkaRecord(
        raw=json.dumps(
            {
                "retailer": "synthetic",
                "external_sku": f"stack-check-{run_schema}",
                "name": "Fictional Stack Check Product",
                "brand": "Fictional Pantry",
                "category": "snacks",
                "weight_raw": "16 oz",
                "shelf_price": 4.5,
                "promo_price": None,
                "observed_at": now_iso,
                "source_sha256": "a" * 64,
                "region": "synthetic",
                "is_synthetic": True,
            }
        ),
        topic="groceries",
        partition=0,
        offset=1,
    )

    created_product_ids: list[int] = []
    redis_readback_verified = False
    with psycopg.connect(db_url, autocommit=True) as conn:
        try:
            with conn.transaction():
                conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(run_schema)))
                conn.execute(
                    sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(run_schema))
                )
                conn.execute(scd2_sql)
                conn.execute(obs_sql)
                try:
                    written, rejected = process_batch(
                        [sample],
                        conn,
                        CassandraSink(_NoopCassandraAdapter()),
                        RedisFeatureSink(redis_client),
                        _RecordingDlq(),
                        allow_synthetic=True,
                    )
                finally:
                    product_rows = conn.execute("SELECT product_id FROM products").fetchall()
                    created_product_ids = [int(row[0]) for row in product_rows]
                if created_product_ids:
                    redis_state = redis_client.hgetall(f"sd:feat:v1:{created_product_ids[0]}")
                    redis_readback_verified = (
                        isinstance(redis_state, dict) and "as_of_utc" in redis_state
                    )
                raise psycopg.Rollback()
        finally:
            conn.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(run_schema))
            )
            if created_product_ids:
                redis_client.delete(*(f"sd:feat:v1:{pid}" for pid in created_product_ids))

    not_tested = ["kafka_round_trip", "spark_streaming"]
    not_tested.append("cassandra_operations" if cassandra_host else "cassandra")

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "schema_version": 2,
        "mode": "partial_service_probes",
        "full_stack_verified": False,
        "complete_live_services_verified": False,
        "live_services_verified": False,
        "summary": (
            "Partial service probes only: complete live services were not verified. "
            "PostgreSQL and Redis operations were exercised via direct process_batch calls "
            "with a no-op Cassandra adapter; Kafka received a TCP probe only, and no Kafka "
            "message round trip, Spark job, or Cassandra write/read ran."
        ),
        "services_tcp_probed": tcp_probed,
        "services_operations_exercised": ["postgresql", "redis"],
        "services_not_tested": not_tested,
        "noop_adapters_used": ["cassandra"],
        "kafka_round_trip_verified": False,
        "spark_streaming_verified": False,
        "cassandra_operations_verified": False,
        "redis_readback_verified": redis_readback_verified,
        "written": written,
        "rejected": rejected,
        "dlq_count": len(dlq_records),
        "duration_ms": duration_ms,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("contracts", "service-probes", "live"),
        default="contracts",
        help=(
            "contracts: deterministic offline processor checks with fakes; "
            "service-probes: TCP probes plus direct PostgreSQL/Redis checks with a no-op "
            "Cassandra adapter (does not verify complete live services)"
        ),
    )
    parser.add_argument("--fixtures-dir", type=Path, default=DEFAULT_FIXTURES_DIR)
    parser.add_argument("--cassandra-host", default=None)
    parser.add_argument("--output-dir", type=Path, default=Path("data/streaming-validation"))
    args = parser.parse_args(argv)

    if args.mode == "live":
        from services.streaming.live_validation import validate_live_stack, write_live_report

        result = validate_live_stack(args.fixtures_dir, DEFAULT_POSTGRES_DIR)
        write_live_report(result, args.output_dir)
        print(json.dumps(result, indent=2))
        return 0 if result["complete_live_services_verified"] else 1

    try:
        result = (
            validate_offline_contracts(args.fixtures_dir)
            if args.mode == "contracts"
            else validate_partial_service_probes(cassandra_host=args.cassandra_host)
        )
    except StreamingValidationError as exc:
        print(f"Streaming validation error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
