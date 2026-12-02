"""Replay bronze observations over an inclusive-start, exclusive-end UTC range."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from services.ingestion.bronze_sink import Connection, connect_database
from services.ingestion.kafka_producer import RetailEventPublisher


def parse_utc(value: str) -> datetime:
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(UTC)


def replay_bronze(
    connection: Connection,
    publisher: RetailEventPublisher,
    start: datetime,
    end: datetime,
    page_size: int = 100,
) -> int:
    """Use bounded keyset reads and preserve event provenance on every replay."""
    if start.tzinfo is None or end.tzinfo is None or start >= end:
        raise ValueError("Replay requires an increasing timezone-aware range")
    if page_size < 1:
        raise ValueError("Replay page size must be positive")
    last_time, last_sha = start, ""
    published = 0
    while True:
        rows = connection.execute(
            "SELECT sha256, region, category, fetched_at, body_gz "
            "FROM bronze_raw_payloads WHERE fetched_at >= %s AND fetched_at < %s "
            "AND (fetched_at, sha256) > (%s, %s) "
            "ORDER BY fetched_at, sha256 LIMIT %s",
            (start, end, last_time, last_sha, page_size),
        ).fetchall()
        if not rows:
            break
        for sha, region, category, fetched_at, body_gz in rows:
            body = gzip.decompress(bytes(body_gz))
            if hashlib.sha256(body).hexdigest() != sha:
                raise ValueError("Bronze payload digest mismatch")
            payload: Any = json.loads(body)
            products = payload["products"] if isinstance(payload, dict) else payload
            if not isinstance(products, list) or any(not isinstance(p, dict) for p in products):
                raise ValueError("Bronze products must be a list of objects")
            published += publisher.publish_batch(
                category, products, sha, region=region, observed_at=fetched_at
            )
        last_sha, _, _, last_time, _ = rows[-1]
    return published


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, help="UTC date or ISO timestamp, inclusive")
    parser.add_argument("--end", required=True, help="UTC date or ISO timestamp, exclusive")
    args = parser.parse_args()
    connection: Connection | None = None
    try:
        start, end = parse_utc(args.start), parse_utc(args.end)
        connection = connect_database()
        count = replay_bronze(connection, RetailEventPublisher(), start, end)
        print(f"published={count}")
        return 0
    except Exception:
        print("Bronze replay failed. Check the range, payload integrity and connections.")
        return 1
    finally:
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
