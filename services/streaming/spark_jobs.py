"""Kafka micro-batches, deterministic entity candidates and repricing sketches."""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from services.streaming.processor import repricing_counts


@dataclass(frozen=True)
class EntityResolutionMatch:
    source_sku: str
    matched_sku: str
    jaccard_estimate: float
    cluster_id: str


@dataclass(frozen=True)
class RepricingFrequencyRecord:
    product_id: str
    window_days: int
    estimated_reprices: int
    as_of_utc: datetime


def title_shingles(title: str) -> set[str]:
    """Remove size and pack expressions before building word unigrams and bigrams."""
    text = title.casefold()
    text = re.sub(r"\b(?:pack|pk)\s+of\s+\d+\b", " ", text)
    text = re.sub(r"\b\d+(?:\.\d+)?\s*[x×]\s*", " ", text)
    text = re.sub(
        r"\b\d+(?:\.\d+)?(?:\s*/\s*\d+)?\s*[- ]?\s*(?:fl\.?\s*oz\.?|fluid\s+ounces?|oz|ounces?|"
        r"lbs?|pounds?|kg|kilograms?|g|grams?|ml|milliliters?|l|liters?|gal|gallons?|"
        r"qt|quarts?|pt|pints?|ct|count|pk|packs?)\b",
        " ",
        text,
    )
    words = re.findall(r"[a-z0-9]+", text)
    return set(words) | {f"{a} {b}" for a, b in zip(words, words[1:], strict=False)}


def resolve_sku_entities_minhash_lsh(
    sku_titles: dict[str, str],
    num_perm: int = 128,
    threshold: float = 0.75,
) -> list[EntityResolutionMatch]:
    """Return seeded LSH candidates above the estimated Jaccard threshold.

    Stable SKU ordering and minimum-SKU union roots define deterministic cluster
    IDs. LSH is approximate and can miss qualifying pairs. Empty titles are skipped.
    """
    from datasketch import MinHash, MinHashLSH

    if num_perm < 16 or not 0 < threshold <= 1:
        raise ValueError("Use at least 16 permutations and a threshold in (0, 1]")
    signatures: dict[str, Any] = {}
    lsh = MinHashLSH(
        threshold=threshold,
        num_perm=num_perm,
        **({"params": (2, num_perm // 2)} if threshold >= 0.95 else {}),
    )
    parent: dict[str, str] = {}
    pairs = []

    def root(sku: str) -> str:
        while parent[sku] != sku:
            parent[sku] = parent[parent[sku]]
            sku = parent[sku]
        return sku

    for sku, title in sorted(sku_titles.items()):
        shingles = title_shingles(title)
        if not shingles:
            continue
        signature = MinHash(num_perm=num_perm, seed=42)
        for shingle in sorted(shingles):
            signature.update(shingle.encode("utf-8"))
        parent[sku] = sku
        for other in sorted(lsh.query(signature)):
            estimate = float(signature.jaccard(signatures[other]))
            if estimate >= threshold:
                pairs.append((other, sku, estimate))
                a, b = sorted((root(other), root(sku)))
                parent[b] = a
        lsh.insert(sku, signature)
        signatures[sku] = signature
    return [EntityResolutionMatch(a, b, score, root(a)) for a, b, score in sorted(pairs)]


def update_count_min_sketch_repricing(
    price_events: list[tuple[str, float, datetime]],
    width: int = 2048,
    depth: int = 5,
    window_days: int = 30,
) -> list[RepricingFrequencyRecord]:
    """Count consecutive shelf-price changes strictly greater than half a cent.

    The window includes the latest event's UTC date and preceding window_days
    minus one dates. as_of_utc is the latest input event time. Exact replays at
    one SKU/time are ignored; conflicting prices raise.
    """
    if not price_events:
        return []
    for _, price, when in price_events:
        if not math.isfinite(price):
            raise ValueError("Prices must be finite")
        if when.tzinfo is None:
            raise ValueError("Event times must be timezone-aware")
    as_of = max(when for _, _, when in price_events).astimezone(UTC)
    counts = repricing_counts(
        [(sku, "unknown", price, when) for sku, price, when in price_events],
        as_of,
        width,
        depth,
        window_days,
    )
    return [
        RepricingFrequencyRecord(sku, window_days, count, as_of) for sku, count in counts.items()
    ]


def run_kafka_to_polyglot_stream(
    kafka_bootstrap: str,
    topics: list[str],
    checkpoint_dir: str,
) -> None:
    """Consume explicit-schema JSON and normalize sizes with a Spark UDF.

    foreachBatch writes locked Postgres SCD2 and its observation ledger,
    idempotent Cassandra observations, and known Redis features with 24-hour
    TTL. Invalid records go to retail-events-dlq. No leaderboard or unavailable
    ML features are fabricated. Checkpoint delivery is at least once.
    """
    if not kafka_bootstrap or not topics or not checkpoint_dir:
        raise ValueError("Kafka, topics and checkpoint directory are required")
    if not os.getenv("DATABASE_URL") or not os.getenv("REDIS_URL"):
        raise RuntimeError("DATABASE_URL and REDIS_URL must be set")
    from contextlib import ExitStack

    import psycopg
    from cassandra.cluster import Cluster
    from kafka import KafkaProducer
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F
    from pyspark.sql import types as T
    from redis import Redis

    from services.streaming.events import normalize_fields
    from services.streaming.processor import KafkaDeadLetterSink, KafkaRecord, process_batch
    from services.streaming.sinks import CassandraSink, RedisFeatureSink

    spark = (
        SparkSession.builder.appName("shrinkflation-polyglot")
        .config("spark.redaction.regex", "(?i)secret|password|token|access.key|database_url")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    if spark.version != "3.5.3":
        raise RuntimeError("The local connector requires Spark 3.5.3")
    scala = str(spark.sparkContext._jvm.scala.util.Properties.versionNumberString())
    if not scala.startswith("2.12."):
        raise RuntimeError("The Kafka connector requires Scala 2.12")
    schema = T.StructType(
        [
            T.StructField(name, kind, True)
            for name, kind in [
                ("retailer", T.StringType()),
                ("external_sku", T.StringType()),
                ("name", T.StringType()),
                ("brand", T.StringType()),
                ("category", T.StringType()),
                ("shelf_price", T.DoubleType()),
                ("promo_price", T.DoubleType()),
                ("weight_raw", T.StringType()),
                ("observed_at", T.StringType()),
                ("source_sha256", T.StringType()),
                ("region", T.StringType()),
                ("is_synthetic", T.BooleanType()),
            ]
        ]
    )
    normalizer = F.udf(
        normalize_fields,
        T.StructType(
            [
                T.StructField("weight", T.DoubleType()),
                T.StructField("base_unit", T.StringType()),
            ]
        ),
    )
    source = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", kafka_bootstrap)
        .option("subscribe", ",".join(topics))
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "true")
        .option("maxOffsetsPerTrigger", 500)
        .load()
    )
    parsed = (
        source.selectExpr("CAST(value AS STRING) AS raw", "topic", "partition", "offset")
        .withColumn("event", F.from_json(F.col("raw"), schema))
        .withColumn("normalized", normalizer(F.col("event.weight_raw"), F.col("event.shelf_price")))
    )

    def write_batch(batch: Any, batch_id: int) -> None:
        with ExitStack() as stack:
            db = stack.enter_context(psycopg.connect(os.environ["DATABASE_URL"], autocommit=True))
            cluster = Cluster(os.getenv("CASSANDRA_HOSTS", "cassandra").split(","))
            stack.callback(cluster.shutdown)
            cassandra = CassandraSink(cluster.connect())
            redis = Redis.from_url(os.environ["REDIS_URL"])
            stack.callback(redis.close)
            transport = KafkaProducer(bootstrap_servers=kafka_bootstrap)
            stack.callback(transport.close)
            dlq = KafkaDeadLetterSink(
                transport, os.getenv("KAFKA_TOPIC_PREFIX", "") + "retail-events-dlq"
            )
            rows = batch.select(
                "raw", "topic", "partition", "offset", "normalized"
            ).toLocalIterator()
            records = (
                KafkaRecord(row.raw or "", row.topic, row.partition, row.offset) for row in rows
            )
            written, rejected = process_batch(
                records,
                db,
                cassandra,
                RedisFeatureSink(redis),
                dlq,
                os.getenv("ALLOW_SYNTHETIC", "false").lower() == "true",
            )
            print(f"written={written} rejected={rejected}")

    def foreach_batch(batch: Any, batch_id: int) -> None:
        try:
            write_batch(batch, batch_id)
        except Exception:
            raise RuntimeError("Storage batch failed. Retry using the same checkpoint.") from None

    query = (
        parsed.writeStream.option("checkpointLocation", checkpoint_dir)
        .foreachBatch(foreach_batch)
        .trigger(processingTime="5 seconds")
        .start()
    )
    query.awaitTermination()
