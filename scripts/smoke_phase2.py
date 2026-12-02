"""Synthetic-only smoke check for an explicitly enabled disposable local stack."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.ingestion.kafka_producer import resolve_topic
from services.ml.synthetic.config import SyntheticConfig
from services.ml.synthetic.emit import canonical_json, write_dataset
from services.ml.synthetic.generator import generate


def main() -> int:
    if os.getenv("ALLOW_SYNTHETIC", "false").lower() != "true":
        print("Smoke check requires ALLOW_SYNTHETIC=true in a disposable stack.")
        return 1
    try:
        import psycopg
        from cassandra.cluster import Cluster
        from kafka import KafkaProducer
        from redis import Redis

        namespace = f"smoke-{uuid4().hex[:12]}-"
        dataset = generate(SyntheticConfig(num_skus=10, days=8, shrinkflation_rate=1))
        dataset.profiles[:] = [
            replace(profile, sku=namespace + profile.sku) for profile in dataset.profiles
        ]
        dataset.truth[:] = [replace(label, sku=namespace + label.sku) for label in dataset.truth]
        for event in dataset.events:
            event["external_sku"] = namespace + event["external_sku"]
            payload = {key: value for key, value in event.items() if key != "source_sha256"}
            event["source_sha256"] = hashlib.sha256(canonical_json(payload).encode()).hexdigest()
        write_dataset(dataset, Path("data/synthetic") / namespace.rstrip("-"))
        skus = [profile.sku for profile in dataset.profiles]
        expected_packages = len(skus) + sum(
            label.kind == "shrinkflation" for label in dataset.truth
        )
        with ExitStack() as stack:
            db = stack.enter_context(psycopg.connect(os.environ["DATABASE_URL"], autocommit=True))
            cluster = Cluster(os.getenv("CASSANDRA_HOSTS", "cassandra").split(","))
            stack.callback(cluster.shutdown)
            session = cluster.connect()
            redis = Redis.from_url(os.environ["REDIS_URL"])
            stack.callback(redis.close)
            producer = KafkaProducer(
                bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
            )
            stack.callback(producer.close)
            receipts = [
                producer.send(
                    resolve_topic(event["category"]),
                    key=event["external_sku"].encode(),
                    value=json.dumps(event).encode(),
                )
                for event in dataset.events
            ]
            producer.flush()
            for receipt in receipts:
                receipt.get(timeout=30)
            query = session.prepare(
                "SELECT count(*) FROM shrinkflation.price_observations "
                "WHERE product_id = ? AND region = ?"
            )
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                ids = [
                    row[0]
                    for row in db.execute(
                        "SELECT product_id FROM products WHERE retailer = 'synthetic' "
                        "AND external_sku = ANY(%s)",
                        (skus,),
                    ).fetchall()
                ]
                if len(ids) == len(skus):
                    packages = db.execute(
                        "SELECT count(*) FROM product_package_scd2 WHERE product_id = ANY(%s)",
                        (ids,),
                    ).fetchone()[0]
                    observations = db.execute(
                        "SELECT count(*) FROM stream_price_observations WHERE product_id = ANY(%s)",
                        (ids,),
                    ).fetchone()[0]
                    cassandra_rows = sum(
                        session.execute(query, (pid, "synthetic")).one()[0] for pid in ids
                    )
                    feature_rows = sum(bool(redis.hgetall(f"sd:feat:v1:{pid}")) for pid in ids)
                    if (
                        packages == expected_packages
                        and observations == len(dataset.events)
                        and cassandra_rows == len(dataset.events)
                        and feature_rows == len(ids)
                    ):
                        print(
                            f"products={len(ids)} packages={packages} observations={observations} "
                            f"cassandra={cassandra_rows} redis={feature_rows}"
                        )
                        return 0
                time.sleep(2)
        print("Smoke check timed out before all sink counts matched.")
        return 1
    except Exception:
        print("Smoke check failed. Check local services, dependencies and migrations.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
