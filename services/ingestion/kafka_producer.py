"""Kafka producer that emits landed Kroger product snapshots to category topics."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from typing import Any, Protocol

CATEGORY_TOPIC_MAP: dict[str, str] = {
    "snacks": "groceries",
    "dairy": "groceries",
    "beverages": "groceries",
    "household": "household",
    "personal care": "personal-care",
}


class ProducerTransport(Protocol):
    def send(self, topic: str, key: bytes, value: bytes) -> Any: ...
    def flush(self) -> None: ...


def resolve_topic(category: str, prefix: str | None = None) -> str:
    """Map a retail category name to its Kafka topic name."""
    base_topic = CATEGORY_TOPIC_MAP.get(category.lower().strip(), "groceries")
    topic_prefix = (prefix if prefix is not None else os.getenv("KAFKA_TOPIC_PREFIX", "")).strip()
    return f"{topic_prefix}{base_topic}"


def build_product_events(
    category: str,
    products: list[dict[str, Any]],
    source_sha256: str,
    observed_at: datetime | None = None,
    *,
    region: str = "unknown",
    is_synthetic: bool = False,
) -> list[dict[str, Any]]:
    """Flatten raw Kroger product records into normalized Kafka event payloads."""
    ts = (observed_at or datetime.now(UTC)).isoformat()
    events: list[dict[str, Any]] = []

    for product in products:
        sku = product.get("productId")
        name = str(product.get("description", "")).strip()
        brand = str(product.get("brand", "")).strip()
        if not sku or not name:
            continue

        for item in product.get("items", []):
            price_obj = item.get("price") or {}
            events.append(
                {
                    "retailer": "kroger",
                    "external_sku": str(sku),
                    "name": name,
                    "brand": brand,
                    "category": category,
                    "shelf_price": price_obj.get("regular"),
                    "promo_price": price_obj.get("promo"),
                    "weight_raw": item.get("size"),
                    "observed_at": ts,
                    "source_sha256": source_sha256,
                    "region": region,
                    "is_synthetic": is_synthetic,
                }
            )
    return events


class RetailEventPublisher:
    """Publishes flattened retail price events to Kafka."""

    def __init__(self, transport: ProducerTransport | None = None) -> None:
        if transport is not None:
            self._transport = transport
        else:
            from kafka import KafkaProducer

            bootstrap = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
            self._transport = KafkaProducer(bootstrap_servers=bootstrap)

    def publish_batch(
        self,
        category: str,
        products: list[dict[str, Any]],
        source_sha256: str,
        *,
        observed_at: datetime | None = None,
        region: str = "unknown",
        is_synthetic: bool = False,
    ) -> int:
        """Emit one Kafka message per SKU size variant and flush the producer."""
        topic = resolve_topic(category)
        events = build_product_events(
            category,
            products,
            source_sha256,
            observed_at,
            region=region,
            is_synthetic=is_synthetic,
        )
        receipts = []
        for event in events:
            key = event["external_sku"].encode("utf-8")
            value = json.dumps(event, separators=(",", ":")).encode("utf-8")
            receipts.append(self._transport.send(topic, key=key, value=value))
        self._transport.flush()
        # Flush completes failed sends too, so inspect each acknowledgement.
        for receipt in receipts:
            if receipt is not None:
                receipt.get(timeout=30)
        return len(events)
