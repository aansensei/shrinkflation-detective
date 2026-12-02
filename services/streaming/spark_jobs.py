"""Typed stubs for Phase 2 Spark Structured Streaming and CS 541 sketch jobs.

Reference repos to read before implementation (via shrinkflation-references):
- DataTalksClub/data-engineering-zoomcamp: 06-streaming/
- ekzhu/datasketch: datasketch/minhash.py, datasketch/lsh.py
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class EntityResolutionMatch:
    """Candidate link between two retail SKUs suspected of silent rebranding."""

    source_sku: str
    matched_sku: str
    jaccard_estimate: float
    cluster_id: str


@dataclass(frozen=True)
class RepricingFrequencyRecord:
    """Approximate repricing event count maintained by a Count-Min Sketch."""

    product_id: str
    window_days: int
    estimated_reprices: int
    as_of_utc: datetime


def run_kafka_to_polyglot_stream(
    kafka_bootstrap: str,
    topics: list[str],
    checkpoint_dir: str,
) -> None:
    """Consume retail price events from Kafka, normalize units, and sink to storage.

    Contract:
    - Reads JSON payloads from `topics` using Spark Structured Streaming.
    - Applies `services.streaming.unit_normalizer.normalize` as a Spark UDF.
    - Upserts package version changes into PostgreSQL SCD Type 2 (`product_package_scd2`).
    - Appends raw time-series observations to Cassandra (`price_observations`).
    - Updates online features and 24-hour leaderboard keys in Redis.
    """
    raise NotImplementedError("phase 2: Spark Structured Streaming Kafka-to-polyglot job")


def resolve_sku_entities_minhash_lsh(
    sku_titles: dict[str, str],
    num_perm: int = 128,
    threshold: float = 0.75,
) -> list[EntityResolutionMatch]:
    """Cluster SKUs whose titles shifted slightly to conceal package shrinkage.

    Contract:
    - Tokenizes normalized product titles into character/word shingles.
    - Builds MinHash signatures (`num_perm`) and indexes them in `MinHashLSH`.
    - Returns deduplicated candidate matches above `threshold`.
    """
    raise NotImplementedError("phase 2: MinHash and LSH entity resolution using datasketch")


def update_count_min_sketch_repricing(
    price_events: list[tuple[str, float, datetime]],
    width: int = 2048,
    depth: int = 5,
    window_days: int = 30,
) -> list[RepricingFrequencyRecord]:
    """Track high-frequency repricing counts per SKU in sub-linear memory.

    Contract:
    - Increments sketch counters whenever consecutive shelf prices for a SKU differ.
    - Emits `RepricingFrequencyRecord` estimates written to Redis (`cms_reprice_30d`)
      and consumed by LightGBM feature generation.
    """
    raise NotImplementedError("phase 2: Count-Min Sketch repricing frequency tracker")
