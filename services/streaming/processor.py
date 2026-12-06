"""Replay-safe batches with PostgreSQL observation accounting."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Protocol

from services.ingestion.kafka_producer import ProducerTransport
from services.streaming.events import prepare_event
from services.streaming.scd2 import Connection, Scd2Writer
from services.streaming.sinks import CassandraSink, RedisFeatureSink
from services.streaming.sketches import WindowedCounter, utc_day


@dataclass(frozen=True)
class KafkaRecord:
    raw: str
    topic: str
    partition: int
    offset: int


class DeadLetterSink(Protocol):
    def write(self, record: KafkaRecord, reason: str) -> None: ...


class KafkaDeadLetterSink:
    def __init__(self, transport: ProducerTransport, topic: str = "retail-events-dlq") -> None:
        self.transport, self.topic = transport, topic

    def write(self, record: KafkaRecord, reason: str) -> None:
        key = f"{record.topic}:{record.partition}:{record.offset}"
        body = json.dumps(
            {
                "reason": reason,
                "raw_value": record.raw,
                "source_topic": record.topic,
                "source_partition": record.partition,
                "source_offset": record.offset,
            },
            separators=(",", ":"),
        )
        receipt = self.transport.send(self.topic, key=key.encode(), value=body.encode())
        self.transport.flush()
        if receipt is not None:
            receipt.get(timeout=30)


def repricing_counts(
    rows: list[tuple[str, str, float, datetime]],
    as_of: datetime,
    width: int = 2048,
    depth: int = 5,
    window_days: int = 30,
) -> dict[str, int]:
    """Compare within each store, then aggregate SKU counts across stores."""
    counter = WindowedCounter(window_days, width, depth)
    counter.advance(as_of)
    previous: dict[tuple[str, str], tuple[datetime, Decimal]] = {}
    skus = set()
    for sku, region, price, when in sorted(rows, key=lambda row: (row[3], row[0], row[1])):
        utc_day(when)
        if when > as_of:
            raise ValueError("Rows cannot lie after the as-of event time")
        value = Decimal(str(price))
        if not value.is_finite() or value < 0:
            raise ValueError("Shelf prices must be finite and nonnegative")
        skus.add(sku)
        key = (sku, region)
        if key in previous:
            prior_time, prior_price = previous[key]
            if prior_time == when:
                if prior_price != value:
                    raise ValueError("Conflicting prices at one event identity")
                continue
            if abs(value - prior_price) > Decimal("0.005"):
                counter.add(sku, when)
        previous[key] = (when, value)
    return {sku: counter.estimate(sku) for sku in sorted(skus)}


def refresh_features(connection: Connection, sink: RedisFeatureSink) -> None:
    row = connection.execute("SELECT MAX(observed_at) FROM stream_price_observations").fetchone()
    if row is None or row[0] is None:
        return
    as_of = row[0]
    start = datetime.combine(utc_day(as_of) - timedelta(days=29), datetime.min.time(), UTC)
    # One earlier anchor catches a reprice at the first in-window observation.
    rows = connection.execute(
        "SELECT product_id, region, shelf_price, observed_at FROM stream_price_observations "
        "WHERE observed_at >= %s AND shelf_price IS NOT NULL UNION ALL "
        "(SELECT DISTINCT ON (product_id, region) product_id, region, shelf_price, observed_at "
        "FROM stream_price_observations WHERE observed_at < %s AND shelf_price IS NOT NULL "
        "ORDER BY product_id, region, observed_at DESC)",
        (start, start),
    ).fetchall()
    counts = repricing_counts(
        [(str(p), r, float(price), when) for p, r, price, when in rows], as_of
    )
    packages = connection.execute(
        "WITH history AS (SELECT product_id, weight_normalized, base_unit, is_current, "
        "LAG(weight_normalized) OVER (PARTITION BY product_id ORDER BY valid_from) AS prev_weight, "
        "LAG(base_unit) OVER (PARTITION BY product_id ORDER BY valid_from) AS prev_unit "
        "FROM product_package_scd2) SELECT product_id, CASE "
        "WHEN base_unit = prev_unit THEN (weight_normalized / prev_weight - 1) * 100 "
        "ELSE NULL END FROM history WHERE is_current = TRUE"
    ).fetchall()
    for product_id, delta in packages:
        sink.write(
            int(product_id),
            as_of,
            float(delta) if delta is not None else None,
            counts.get(str(product_id)),
        )


class ObservationConflict(ValueError):
    pass


def process_batch(
    records: Iterable[KafkaRecord],
    connection: Connection,
    cassandra: CassandraSink,
    redis: RedisFeatureSink,
    dlq: DeadLetterSink,
    allow_synthetic: bool = False,
) -> tuple[int, int]:
    valid = []
    rejected = 0
    for record in records:
        prepared, reason = prepare_event(record.raw, allow_synthetic)
        if prepared is None:
            dlq.write(record, reason or "invalid_contract")
            rejected += 1
        else:
            valid.append((prepared, record))
    writer = Scd2Writer(connection)
    written = 0
    for prepared, record in sorted(
        valid,
        key=lambda item: (
            item[0].event.observed_at,
            item[0].event.external_sku,
            item[0].event.region,
            item[1].topic,
            item[1].partition,
            item[1].offset,
        ),
    ):
        event = prepared.event
        try:
            with connection.transaction():
                product_id = writer.resolve_product_id(prepared)
                existing = connection.execute(
                    "SELECT event_fingerprint FROM stream_price_observations "
                    "WHERE product_id = %s AND region = %s AND observed_at = %s",
                    (product_id, event.region, event.observed_at),
                ).fetchone()
                if existing is not None:
                    if existing[0] != prepared.fingerprint():
                        raise ObservationConflict("conflicting_observation_identity")
                else:
                    result = writer.write(prepared, product_id=product_id)
                    if result.transition.reason == "conflicting_event_time":
                        raise ObservationConflict("conflicting_package_time")
                connection.execute(
                    "INSERT INTO stream_price_observations (product_id, region, observed_at, "
                    "shelf_price, event_fingerprint, is_synthetic) VALUES (%s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (product_id, region, observed_at) DO NOTHING",
                    (
                        product_id,
                        event.region,
                        event.observed_at,
                        event.shelf_price,
                        prepared.fingerprint(),
                        event.is_synthetic,
                    ),
                )
                row = connection.execute(
                    "SELECT event_fingerprint FROM stream_price_observations "
                    "WHERE product_id = %s AND region = %s AND observed_at = %s",
                    (product_id, event.region, event.observed_at),
                ).fetchone()
                assert row is not None
                if row[0] != prepared.fingerprint():
                    raise ObservationConflict("conflicting_observation_identity")
        except ObservationConflict as exc:
            dlq.write(record, str(exc))
            rejected += 1
            continue
        # Repeating this write repairs a failure after the Postgres commit.
        cassandra.write(product_id, prepared)
        written += 1
    refresh_features(connection, redis)
    return written, rejected
