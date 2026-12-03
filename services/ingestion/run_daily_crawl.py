"""Daily local and Postgres landing, with optional Kafka publication."""

from __future__ import annotations

import json
import math
import os
from datetime import UTC, datetime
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
    sink: BronzeSink | None,
    raw_dir: Path,
    publisher: RetailEventPublisher | None = None,
) -> int:
    try:
        run_id = sink.start_run() if sink is not None else None
    except Exception:
        if os.getenv("ALLOW_RAW_FALLBACK", "false").lower() != "true":
            raise
        print("Database run initialization failed. Keeping raw observations for recovery.")
        sink, run_id = None, None
    products_fetched = inserted = skipped = succeeded = failed = published = 0
    priced = landed = 0
    distinct: set[tuple[str, str]] = set()
    stores: set[str] = set()
    fatal = False
    try:
        for category, products, landing in client.iter_crawl_and_land(raw_dir):
            products_fetched += len(products)
            landed += 1
            region = str(landing.meta.get("region", "unknown"))
            stores.add(region)
            for product in products:
                distinct.add((region, str(product.get("productId", ""))))
                prices = [
                    item.get("price", {}).get(kind)
                    for item in product.get("items", [])
                    if isinstance(item, dict) and isinstance(item.get("price"), dict)
                    for kind in ("regular", "promo")
                ]
                priced += int(
                    any(
                        isinstance(value, (int, float))
                        and not isinstance(value, bool)
                        and math.isfinite(value)
                        and value > 0
                        for value in prices
                    )
                )
            if sink is None or run_id is None:
                continue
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
        if fatal or products_fetched == 0 or priced == 0 or succeeded == 0
        else ("partial" if failed else "success")
    )
    if sink is not None and run_id is not None:
        sink.finish_run(run_id, status, failed, published)
    raw_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "schema_version": 1,
        "collected_at": datetime.now(UTC).isoformat(),
        "status": "raw_only" if sink is None and landed else status,
        "source": "kroger",
        "currency": "USD",
        "is_synthetic": False,
        "products_fetched": products_fetched,
        "priced_products": priced,
        "unique_store_products": len(distinct),
        "stores": sorted(stores),
        "raw_batches": landed,
        "database_batches": succeeded,
        "batches_failed": failed,
        "bronze_payloads_inserted": inserted,
    }
    (raw_dir / "run_summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"products={products_fetched} batches={succeeded} failed={failed} "
        f"inserted={inserted} skipped={skipped} published={published} priced={priced} raw={landed}"
    )
    return 1 if status == "failed" else 0


def main() -> int:
    connection: Connection | None = None
    client: KrogerClient | None = None
    try:
        publish = parse_publish_to_kafka(os.getenv("PUBLISH_TO_KAFKA"))
        credentials = KrogerCredentials.from_env()
        client = KrogerClient(credentials)
        try:
            connection = connect_database()
        except Exception:
            if os.getenv("ALLOW_RAW_FALLBACK", "false").lower() != "true":
                raise
            print("Database unavailable. Collecting raw observations for artifact recovery.")
        publisher = RetailEventPublisher() if publish else None
        return run_daily_crawl(
            client,
            BronzeSink(connection) if connection is not None else None,
            Path(os.getenv("RAW_DATA_DIR", "raw_data")),
            publisher,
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
