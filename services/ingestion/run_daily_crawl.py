"""Daily local and Postgres landing, with optional Kafka publication."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from services.ingestion.bronze_sink import BronzeSink, Connection, connect_database
from services.ingestion.kafka_producer import RetailEventPublisher
from services.ingestion.kroger_client import KrogerClient, KrogerCredentials


def parse_publish_to_kafka(value: str | None) -> bool:
    """Only an explicit true enables a broker connection."""
    normalized = (value or "false").strip().lower()
    if normalized not in {"true", "false"}:
        raise ValueError("PUBLISH_TO_KAFKA must be true or false")
    return normalized == "true"


def run_daily_crawl(
    client: KrogerClient,
    sink: BronzeSink,
    raw_dir: Path,
    publisher: RetailEventPublisher | None = None,
) -> int:
    run_id = sink.start_run()
    products_fetched = inserted = skipped = succeeded = failed = published = 0
    fatal = False
    try:
        for category, products, landing in client.iter_crawl_and_land(raw_dir):
            products_fetched += len(products)
            try:
                counts = sink.write_batch(run_id, landing, raw_dir, len(products))
            except Exception:
                failed += 1
                continue
            inserted += counts.inserted
            skipped += counts.skipped
            succeeded += 1
            if publisher is not None:
                try:
                    published += publisher.publish_batch(
                        category,
                        products,
                        landing.sha256,
                        observed_at=datetime.fromisoformat(landing.fetched_at_utc),
                        region=str(landing.meta.get("region", "unknown")),
                    )
                except Exception:
                    # Bronze remains committed and can be replayed after a broker failure.
                    failed += 1
    except Exception:
        failed += 1
        fatal = True
    failed += client.failed_batches
    status = (
        "failed"
        if fatal or products_fetched == 0 or succeeded == 0
        else ("partial" if failed else "success")
    )
    sink.finish_run(run_id, status, failed, published)
    print(
        f"products={products_fetched} batches={succeeded} failed={failed} "
        f"inserted={inserted} skipped={skipped} published={published}"
    )
    return 1 if status == "failed" else 0


def main() -> int:
    connection: Connection | None = None
    client: KrogerClient | None = None
    try:
        publish = parse_publish_to_kafka(os.getenv("PUBLISH_TO_KAFKA"))
        credentials = KrogerCredentials.from_env()
        connection = connect_database()
        client = KrogerClient(credentials)
        publisher = RetailEventPublisher() if publish else None
        return run_daily_crawl(
            client, BronzeSink(connection), Path(os.getenv("RAW_DATA_DIR", "raw_data")), publisher
        )
    except Exception:
        # Database and HTTP exceptions can embed credentials, URLs or bearer tokens.
        print("Daily crawl failed. Check configuration, connectivity and migrations.")
        return 1
    finally:
        if client is not None:
            client.close()
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
