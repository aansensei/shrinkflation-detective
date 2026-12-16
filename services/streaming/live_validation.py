"""Measured validation of an isolated Kafka, Spark and polyglot Compose stack."""

from __future__ import annotations

import copy
import json
import math
import os
import subprocess
import threading
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

COMPOSE = [
    "docker", "compose", "-f", "docker-compose.yml",
    "-f", "docker-compose.streaming.override.yml", "--profile", "streaming",
]
STAGES = (
    "kafka_round_trip", "spark_streaming", "replay_idempotency", "late_events",
    "batch_equivalence", "cassandra_operations", "redis_readback", "query_latency",
    "backlog_drain", "resources",
)
CHECKPOINT_READER = """
import json
from pathlib import Path
p = Path('/opt/checkpoints/polyglot')
commits = [int(f.name) for f in (p / 'commits').glob('*') if f.name.isdigit()]
result = {}
if commits:
    for line in (p / 'offsets' / str(max(commits))).read_text().splitlines()[2:]:
        source = json.loads(line)
        if source is not None:
            result.update(source)
print(json.dumps(result))
"""


def new_live_report() -> dict[str, Any]:
    return {
        "schema_version": 3, "mode": "live", "full_stack_verified": False,
        "complete_live_services_verified": False, "live_services_verified": False,
        "stages": {name: {"status": "not_run"} for name in STAGES},
        **{name + "_verified": False for name in STAGES},
        "services_not_tested": list(STAGES), "query_latency_ms": {},
        "backlog_drain_seconds": {}, "resources": None, "runner_minutes": None,
        "row_counts": {}, "dead_letter_reasons": {},
        "fixture_kind": "fictional USD test events, not public price evidence",
    }


def finish_report(report: dict[str, Any], duration: float) -> dict[str, Any]:
    missing = [name for name in STAGES if report["stages"][name]["status"] != "passed"]
    report["services_not_tested"] = missing
    report["complete_live_services_verified"] = not missing
    report["full_stack_verified"] = not missing
    report["live_services_verified"] = not missing
    for name in STAGES:
        report[name + "_verified"] = report["stages"][name]["status"] == "passed"
    report["duration_seconds"] = round(duration, 3)
    report["runner_minutes"] = round(duration / 60, 3)
    report["cost_scope"] = "validator wall time and sampled container resources; no price estimate"
    return report


def latency_percentiles(samples: list[float]) -> dict[str, float | int]:
    if not samples or any(not math.isfinite(x) or x < 0 for x in samples):
        raise ValueError("Latency samples must be nonempty, finite and nonnegative")
    ordered = sorted(samples)
    return {
        "samples": len(samples),
        **{f"p{p}": round(ordered[math.ceil(len(ordered) * p / 100) - 1], 3)
           for p in (50, 95, 99)},
    }


def offsets_drained(current: dict[str, Any], target: dict[str, dict[str, int]]) -> bool:
    return bool(target) and all(
        int(current.get(topic, {}).get(partition, -1)) >= offset
        for topic, partitions in target.items() for partition, offset in partitions.items()
    )


def parse_stats(output: str) -> dict[str, dict[str, float]]:
    units = {"B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3,
             "kB": 1000, "MB": 1000**2, "GB": 1000**3}
    result = {}
    for line in output.splitlines():
        row = json.loads(line)
        memory = row["MemUsage"].split("/")[0].strip()
        unit = next((u for u in units if memory.endswith(u) and memory[:-len(u)]
                     .replace(".", "", 1).isdigit()), None)
        if unit is None:
            raise ValueError("Unknown docker stats memory unit")
        result[row["Name"]] = {
            "cpu_percent": float(row["CPUPerc"].rstrip("%")),
            "memory_bytes": float(memory[:-len(unit)]) * units[unit],
        }
    return result


def live_fixture_batches(fixtures_dir: Path) -> tuple[list[list[dict[str, Any]]], dict[str, Any]]:
    payload = json.loads((fixtures_dir / "valid_units_and_multipacks.json").read_text("utf-8"))
    batches = [[copy.deepcopy(row) for row in batch] for batch in payload["batches"]]
    for batch in batches:
        for row in batch:
            row["event"]["is_synthetic"] = True
            row["event"]["retailer"] = "synthetic"
            row["event"]["region"] = "synthetic"
    late = copy.deepcopy(batches[0][0])
    first_time = datetime.fromisoformat(late["event"]["observed_at"].replace("Z", "+00:00"))
    late["event"]["observed_at"] = (first_time + timedelta(hours=1)).isoformat()
    late["event"]["source_sha256"] = "9" * 64
    return batches, late


SAFE_REASONS = frozenset({
    "invalid_contract", "synthetic_disabled", "synthetic_provenance_mismatch",
    "synthetic_label_missing", "unparseable_size", "conflicting_observation_identity",
    "conflicting_package_time",
})


def dead_letter_counts(values: list[bytes]) -> dict[str, int]:
    """Count fixed reason codes only, excluding payloads and arbitrary error text."""
    counts: Counter[str] = Counter()
    for value in values:
        try:
            reason = json.loads(value).get("reason")
            code = reason if isinstance(reason, str) and reason in SAFE_REASONS else "unknown"
        except (ValueError, AttributeError):
            code = "unknown"
        counts[code] += 1
    return dict(sorted(counts.items()))


def record_row_counts(
    report: dict[str, Any], phase: str, expected: int, actual: int,
) -> None:
    report["row_counts"][phase] = {"expected": expected, "actual": actual}


def _compose(*args: str) -> str:
    result = subprocess.run(
        [*COMPOSE, *args], capture_output=True, text=True, timeout=30, check=False,
    )
    if result.returncode:
        # Service diagnostics can contain connection strings, so keep them out of reports.
        raise RuntimeError("Compose validation command failed")
    return result.stdout


def spark_process_state() -> dict[str, Any]:
    container = _compose("ps", "-a", "-q", "spark").strip()
    if not container:
        raise RuntimeError("Spark container is unavailable")
    result = subprocess.run(
        ["docker", "inspect", "--format", "{{json .State}}", container],
        capture_output=True, text=True, timeout=15, check=True,
    )
    state = json.loads(result.stdout)
    return {key: state[key] for key in ("OOMKilled", "ExitCode", "Running")}


class ResourceSampler:
    def __init__(self) -> None:
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._sample, daemon=True)
        self.peaks: dict[str, dict[str, float]] = {}
        self.count = 0
        self.failed = False
        self.aggregate_cpu = 0.0
        self.aggregate_memory = 0.0

    def _sample(self) -> None:
        while not self.stop_event.is_set():
            try:
                ids = _compose("ps", "-q").split()
                if not ids:
                    raise RuntimeError("No running containers")
                result = subprocess.run(
                    ["docker", "stats", "--no-stream", "--format", "{{json .}}", *ids],
                    capture_output=True, text=True, timeout=20, check=True,
                )
                sample = parse_stats(result.stdout)
                if not sample:
                    raise RuntimeError("No resource samples")
                self.aggregate_cpu = max(self.aggregate_cpu, sum(
                    value["cpu_percent"] for value in sample.values()))
                self.aggregate_memory = max(self.aggregate_memory, sum(
                    value["memory_bytes"] for value in sample.values()))
                for name, values in sample.items():
                    peak = self.peaks.setdefault(name, dict.fromkeys(values, 0.0))
                    for key, value in values.items():
                        peak[key] = max(peak[key], value)
                self.count += 1
            except Exception:
                self.failed = True
            self.stop_event.wait(1)

    def finish(self) -> dict[str, Any]:
        self.stop_event.set()
        self.thread.join(timeout=55)
        return {
            "samples": self.count, "sampling_failed": self.failed or self.thread.is_alive(),
            "sampled_container_peaks": self.peaks,
            "sampled_aggregate_peak_cpu_percent": self.aggregate_cpu if self.count else None,
            "sampled_aggregate_peak_memory_bytes": self.aggregate_memory if self.count else None,
            "scope": "validation phases only; startup excluded; sampled peaks are lower bounds",
        }


def postgres_snapshot(connection: Any) -> dict[str, Any]:
    observations = connection.execute(
        "SELECT p.retailer, p.external_sku, o.region, o.observed_at, o.shelf_price, "
        "o.event_fingerprint, o.is_synthetic FROM stream_price_observations o "
        "JOIN products p USING (product_id) ORDER BY 1, 2, 3, 4"
    ).fetchall()
    packages = connection.execute(
        "SELECT p.retailer, p.external_sku, s.weight_raw, s.weight_normalized, s.base_unit, "
        "s.valid_from, s.valid_to, s.is_current, s.source_sha256 "
        "FROM product_package_scd2 s JOIN products p USING (product_id) ORDER BY 1, 2, 6"
    ).fetchall()
    return {"observations": observations, "packages": packages}


def batch_reference(connection: Any, rows: list[dict[str, Any]], postgres_dir: Path) -> Any:
    from psycopg import sql

    from services.streaming.processor import KafkaRecord, process_batch
    from services.streaming.sinks import CassandraSink, RedisFeatureSink
    from services.streaming.validate_stack import (
        _MemoryCassandra,
        _MemoryDeadLetters,
        _MemoryRedis,
    )

    schema = "validation_batch_reference"
    connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    try:
        connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
        for filename in ("001_scd2_schema.sql", "003_stream_observations.sql"):
            connection.execute((postgres_dir / filename).read_text("utf-8"))
        records = [KafkaRecord(json.dumps(row["event"]), row["topic"], 0, i)
                   for i, row in enumerate(rows)]
        written, rejected = process_batch(
            records, connection, CassandraSink(_MemoryCassandra()),
            RedisFeatureSink(_MemoryRedis()), _MemoryDeadLetters(), allow_synthetic=True,
        )
        if written != len(rows) or rejected:
            raise AssertionError("Batch reference rejected valid fixture events")
        return postgres_snapshot(connection)
    finally:
        connection.execute("SET search_path TO public")
        connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def validate_live_stack(fixtures_dir: Path, postgres_dir: Path) -> dict[str, Any]:
    report = new_live_report()
    start = time.perf_counter()
    sampler = ResourceSampler()
    active_stage = "kafka_round_trip"

    def passed(name: str) -> None:
        report["stages"][name] = {"status": "passed"}

    try:
        from contextlib import ExitStack

        import psycopg
        from cassandra.cluster import Cluster
        from kafka import KafkaConsumer, KafkaProducer, TopicPartition
        from redis import Redis

        if os.getenv("STREAM_VALIDATION_ISOLATED") != "true":
            raise RuntimeError("Requires an explicitly isolated disposable stack")
        batches, late = live_fixture_batches(fixtures_dir)
        prefix = os.environ["KAFKA_TOPIC_PREFIX"]
        if not prefix.startswith("validation-"):
            raise RuntimeError("Requires isolated validation topics")
        sampler.thread.start()
        with ExitStack() as stack:
            pg = stack.enter_context(psycopg.connect(os.environ["DATABASE_URL"], autocommit=True))
            cluster = Cluster([os.getenv("CASSANDRA_HOSTS", "127.0.0.1")])
            stack.callback(cluster.shutdown)
            cassandra = cluster.connect()
            redis = Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
            stack.callback(redis.close)
            producer = KafkaProducer(bootstrap_servers=os.environ["KAFKA_BOOTSTRAP_SERVERS"])
            stack.callback(producer.close)
            consumer = KafkaConsumer(
                bootstrap_servers=os.environ["KAFKA_BOOTSTRAP_SERVERS"],
                enable_auto_commit=False, consumer_timeout_ms=10000,
            )
            stack.callback(consumer.close)
            dlq_consumer = KafkaConsumer(
                bootstrap_servers=os.environ["KAFKA_BOOTSTRAP_SERVERS"],
                enable_auto_commit=False, consumer_timeout_ms=1000,
            )
            stack.callback(dlq_consumer.close)
            target: dict[str, dict[str, int]] = {}
            cumulative_expected = 0

            def diagnostics(phase: str, expected: int) -> None:
                count_row = pg.execute("SELECT COUNT(*) FROM stream_price_observations").fetchone()
                assert count_row is not None
                actual = count_row[0]
                record_row_counts(report, phase, expected, actual)
                topic = prefix + "retail-events-dlq"
                partitions = dlq_consumer.partitions_for_topic(topic) or set()
                assignments = [TopicPartition(topic, part) for part in sorted(partitions)]
                if assignments:
                    dlq_consumer.assign(assignments)
                    dlq_consumer.seek_to_beginning(*assignments)
                    ends = dlq_consumer.end_offsets(assignments)
                    values = []
                    for item in dlq_consumer:
                        if item.offset < ends[TopicPartition(item.topic, item.partition)]:
                            values.append(item.value)
                        if all(dlq_consumer.position(tp) >= end for tp, end in ends.items()):
                            break
                    report["dead_letter_reasons"][phase] = dead_letter_counts(values)
                else:
                    report["dead_letter_reasons"][phase] = {}


            def deliver(rows: list[dict[str, Any]], phase: str) -> None:
                nonlocal active_stage, cumulative_expected
                began = time.perf_counter()
                report["active_phase"] = phase
                if phase != "replay":
                    cumulative_expected += len(rows)
                for row in rows:
                    topic = prefix + row["topic"]
                    raw = json.dumps(row["event"]).encode()
                    receipt = producer.send(topic, value=raw, partition=0).get(timeout=30)
                    tp = TopicPartition(topic, receipt.partition)
                    consumer.assign([tp])
                    consumer.seek(tp, receipt.offset)
                    found = next(iter(consumer), None)
                    if found is None or found.offset != receipt.offset or found.value != raw:
                        raise AssertionError("Kafka round trip payload mismatch")
                    target.setdefault(topic, {})[str(receipt.partition)] = receipt.offset + 1
                passed("kafka_round_trip")
                if phase.startswith("initial_"):
                    active_stage = "spark_streaming"
                deadline = time.monotonic() + 240
                while time.monotonic() < deadline:
                    offsets = json.loads(_compose(
                        "exec", "-T", "spark", "python", "-c", CHECKPOINT_READER,
                    ))
                    if offsets_drained(offsets, target):
                        report["backlog_drain_seconds"][phase] = round(
                            time.perf_counter() - began, 3)
                        report["spark_committed_offsets"] = offsets
                        diagnostics(phase, cumulative_expected)
                        return
                    time.sleep(2)
                diagnostics(phase, cumulative_expected)
                raise TimeoutError("Spark committed offsets did not drain within 240 seconds")

            all_rows = [row for batch in batches for row in batch]
            # Separate committed microbatches preserve the fixture's time ordering.
            for i, batch in enumerate(batches):
                deliver(batch, f"initial_{i}")
            initial = postgres_snapshot(pg)
            if len(initial["observations"]) != len(all_rows):
                raise AssertionError("Pipeline did not persist all fixture observations")
            passed("kafka_round_trip")
            passed("spark_streaming")
            active_stage = "replay_idempotency"
            deliver(all_rows, "replay")
            if postgres_snapshot(pg) != initial:
                raise AssertionError("Replay changed PostgreSQL business rows")
            passed(active_stage)
            active_stage = "late_events"
            deliver([late], "late")
            final = postgres_snapshot(pg)
            if (len(final["observations"]) != len(all_rows) + 1
                    or final["packages"] != initial["packages"]):
                raise AssertionError("Late observation lost or current package rewound")
            passed(active_stage)
            passed("backlog_drain")
            active_stage = "batch_equivalence"
            expected = batch_reference(pg, [*all_rows, late], postgres_dir)
            record_row_counts(report, "batch_reference", len(all_rows) + 1,
                              len(expected["observations"]))
            if final != expected:
                raise AssertionError("PostgreSQL streaming rows differ from single batch")
            passed(active_stage)
            active_stage = "cassandra_operations"
            products = pg.execute("SELECT product_id FROM products ORDER BY product_id").fetchall()
            cassandra_rows = []
            for (pid,) in products:
                regions = pg.execute(
                    "SELECT DISTINCT region FROM stream_price_observations WHERE product_id=%s",
                    (pid,),
                ).fetchall()
                for (region,) in regions:
                    observed = list(cassandra.execute(
                        "SELECT observed_at, shelf_price, source_sha256 FROM "
                        "shrinkflation.price_observations WHERE product_id=%s AND region=%s",
                        (pid, region),
                    ))
                    pg_rows = pg.execute(
                        "SELECT observed_at, shelf_price FROM stream_price_observations "
                        "WHERE product_id=%s AND region=%s ORDER BY observed_at", (pid, region),
                    ).fetchall()
                    actual = sorted((r.observed_at.isoformat(), r.shelf_price) for r in observed)
                    wanted = sorted((r[0].replace(tzinfo=None).isoformat(), r[1]) for r in pg_rows)
                    if actual != wanted:
                        raise AssertionError("Cassandra readback differs from PostgreSQL")
                    cassandra_rows.extend(observed)
            record_row_counts(report, "cassandra", len(all_rows) + 1, len(cassandra_rows))
            if len(cassandra_rows) != len(all_rows) + 1:
                raise AssertionError("Cassandra observation count mismatch")
            passed(active_stage)
            active_stage = "redis_readback"
            feature_keys = 0
            for (pid,) in products:
                features: dict[str, str] = redis.hgetall(f"sd:feat:v1:{pid}")  # type: ignore[assignment]
                if not features or "as_of_utc" not in features:
                    record_row_counts(report, "redis", len(products), feature_keys)
                    raise AssertionError("Redis feature readback is missing")
                feature_keys += 1
            record_row_counts(report, "redis", len(products), feature_keys)
            passed(active_stage)
            active_stage = "query_latency"
            sample_key = pg.execute(
                "SELECT product_id, region FROM stream_price_observations "
                "ORDER BY product_id, region LIMIT 1"
            ).fetchone()
            if sample_key is None:
                raise AssertionError("No fixture rows available for latency queries")
            pid, region = sample_key
            queries: dict[str, Callable[[], Any]] = {
                "postgresql": lambda: pg.execute(
                    "SELECT * FROM stream_price_observations WHERE product_id=%s", (pid,),
                ).fetchall(),
                "redis": lambda: redis.hgetall(f"sd:feat:v1:{pid}"),
                "cassandra": lambda: list(cassandra.execute(
                    "SELECT * FROM shrinkflation.price_observations "
                    "WHERE product_id=%s AND region=%s", (pid, region),
                )),
            }
            for service, query in queries.items():
                samples = []
                for _ in range(25):
                    began = time.perf_counter()
                    if not query():
                        raise AssertionError("Latency query returned no fixture rows")
                    samples.append((time.perf_counter() - began) * 1000)
                report["query_latency_ms"][service] = latency_percentiles(samples)
            passed(active_stage)
    except Exception as exc:
        report["stages"][active_stage] = {"status": "failed", "error_type": type(exc).__name__}
        report["failure_note"] = (
            "Validation stopped at the named stage. Unreached stages remain not_run. "
            "Connection diagnostics are excluded to protect credentials."
        )
        if sampler.thread.ident is not None:
            try:
                report["spark_process"] = spark_process_state()
                if report["spark_process"]["OOMKilled"]:
                    report["failure_note"] = (
                        "Docker reports Spark was OOM-killed. The runner/container memory "
                        "budget did not support this run. Complete verification remains false."
                    )
            except Exception:
                report["spark_process"] = None
    finally:
        if sampler.thread.ident is not None:
            report["resources"] = sampler.finish()
            if report["resources"]["samples"] and not report["resources"]["sampling_failed"]:
                passed("resources")
    return finish_report(report, time.perf_counter() - start)


def write_live_report(report: dict[str, Any], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "result.json").write_text(json.dumps(report, indent=2, default=str) + "\n", "utf-8")
    lines = ["# Isolated streaming validation", "",
             f"Complete live services verified: {report['complete_live_services_verified']}", "",
             "| Stage | Measured status |", "| --- | --- |"]
    lines.extend(f"| {name} | {stage['status']} |" for name, stage in report["stages"].items())
    lines.extend(["", "See result.json for query percentiles, committed offsets, drain times,",
                  "validator runner minutes and sampled container resource peaks.",
                  "Synthetic fixtures establish integration correctness only."])
    (output / "summary.md").write_text("\n".join(lines) + "\n", "utf-8")
