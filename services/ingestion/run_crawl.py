"""CLI entry point for Kroger raw landing and Kafka event publishing."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from services.ingestion.kafka_producer import RetailEventPublisher
from services.ingestion.kroger_client import KrogerClient, KrogerCredentials


def main() -> None:
    raw_dir = Path(os.getenv("RAW_DATA_DIR", "raw_data"))
    client = KrogerClient(KrogerCredentials.from_env())
    publisher = RetailEventPublisher()

    batches = client.crawl_and_land(raw_dir=raw_dir)
    total_events = 0
    for category, products, landing in batches:
        published = publisher.publish_batch(
            category,
            products,
            landing.sha256,
            region=str(landing.meta.get("region", "unknown")),
            observed_at=datetime.fromisoformat(landing.fetched_at_utc),
        )
        total_events += published
        print(f"[{category}] landed {landing.relative_path} and published {published} events")

    if total_events == 0:
        raise RuntimeError("Kroger collection produced no publishable events")

    print(f"Ingestion complete. Total published events: {total_events}")


if __name__ == "__main__":
    main()
