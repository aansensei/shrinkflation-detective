"""Tests for raw landing, Kroger 401 refresh, Kafka event building, and stub contracts."""

from __future__ import annotations

import gzip
import tempfile
from pathlib import Path
from typing import Any

from services.ingestion.kafka_producer import build_product_events, resolve_topic
from services.ingestion.raw_landing import redact_params, save_raw_payload
from services.ml.cqr import calibrate_cqr
from services.ml.train import train_quantile_lightgbm
from services.streaming.spark_jobs import run_kafka_to_polyglot_stream


def test_raw_landing_is_content_addressed_and_redacts_secrets() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        raw_dir = Path(tmp)
        body = b'[{"productId":"001","description":"Test Item"}]'
        rec1 = save_raw_payload(
            raw_dir=raw_dir,
            source="kroger",
            url="https://api.kroger.com/v1/products",
            params={"filter.term": "snacks", "api_key": "secret_value_should_not_persist"},
            body=body,
        )
        rec2 = save_raw_payload(
            raw_dir=raw_dir,
            source="kroger",
            url="https://api.kroger.com/v1/products",
            params={"filter.term": "snacks"},
            body=body,
        )
        assert rec1.sha256 == rec2.sha256
        assert rec1.params["api_key"] == "***"
        assert redact_params({"token": "abc", "limit": 50}) == {"token": "***", "limit": 50}

        gz_file = raw_dir / rec1.relative_path
        assert gz_file.exists()
        assert gzip.decompress(gz_file.read_bytes()) == body


def test_kafka_topic_routing_and_event_builder() -> None:
    assert resolve_topic("snacks", prefix="") == "groceries"
    assert resolve_topic("household", prefix="retail.") == "retail.household"
    assert resolve_topic("personal care", prefix="") == "personal-care"

    sample_products: list[dict[str, Any]] = [
        {
            "productId": "000123",
            "description": "Northvale Oats",
            "brand": "Northvale Pantry",
            "items": [{"size": "18 oz", "price": {"regular": 4.49, "promo": 3.99}}],
        }
    ]
    events = build_product_events("snacks", sample_products, source_sha256="a" * 64)
    assert len(events) == 1
    assert events[0]["external_sku"] == "000123"
    assert events[0]["shelf_price"] == 4.49
    assert events[0]["weight_raw"] == "18 oz"


def test_unimplemented_phase_stubs_raise_not_implemented() -> None:
    for fn, args in [
        (run_kafka_to_polyglot_stream, ("localhost:9092", ["groceries"], "/tmp/ckpt")),
        (train_quantile_lightgbm, ("data/features.parquet",)),
        (calibrate_cqr, ([1.0], [0.9], [1.1])),
    ]:
        try:
            fn(*args)
        except NotImplementedError as exc:
            assert "phase" in str(exc).lower()
        else:
            raise AssertionError(f"Expected NotImplementedError from {fn.__name__}")
