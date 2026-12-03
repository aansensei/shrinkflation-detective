"""Export collected Kroger observations with store, time and source provenance."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any

from services.streaming.unit_normalizer import normalize

COLUMNS = (
    "source",
    "currency",
    "region",
    "observed_at",
    "product_id",
    "item_id",
    "name",
    "brand",
    "category",
    "shelf_price",
    "promo_price",
    "weight_raw",
    "weight_normalized",
    "base_unit",
    "shelf_unit_price_base",
    "source_sha256",
)


def positive_price(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) and value > 0 else None


def envelope_rows(body: bytes, source_sha256: str) -> list[dict[str, Any]]:
    if hashlib.sha256(body).hexdigest() != source_sha256:
        raise ValueError("Raw observation digest mismatch")
    envelope = json.loads(body)
    if not isinstance(envelope, dict) or envelope.get("source") != "kroger":
        raise ValueError("Expected a collected Kroger observation envelope")
    if not envelope.get("fetched_at") or not envelope.get("region", "").startswith("kroger:"):
        raise ValueError("Export requires a collected timestamp and store")
    rows = []
    for product in envelope["products"]:
        for item in product.get("items", []):
            prices = item.get("price") or {}
            shelf = positive_price(prices.get("regular"))
            promo = positive_price(prices.get("promo"))
            weight_raw = item.get("size")
            weight = unit = unit_price = None
            try:
                measurement = normalize(weight_raw, shelf)
                weight, unit = measurement.weight_normalized, measurement.base_unit
                if shelf is not None and weight is not None and weight > 0:
                    unit_price = shelf / weight
            except (ValueError, TypeError, OverflowError):
                pass
            rows.append(
                dict(
                    zip(
                        COLUMNS,
                        (
                            "kroger",
                            "USD",
                            envelope["region"],
                            envelope["fetched_at"],
                            product.get("productId"),
                            item.get("itemId"),
                            product.get("description"),
                            product.get("brand"),
                            envelope.get("category"),
                            shelf,
                            promo,
                            weight_raw,
                            weight,
                            unit,
                            unit_price,
                            source_sha256,
                        ),
                        strict=True,
                    )
                )
            )
    return rows


def export_prices(raw_dir: Path, output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    total = priced = sized = batches = 0
    products: set[tuple[str, str]] = set()
    with gzip.open(output_dir / "prices.csv.gz", "wt", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=COLUMNS)
        writer.writeheader()
        for path in sorted((raw_dir / "kroger").glob("*/*.json.gz")):
            digest = path.name.removesuffix(".json.gz")
            rows = envelope_rows(gzip.decompress(path.read_bytes()), digest)
            batches += 1
            for row in rows:
                writer.writerow(row)
                total += 1
                priced += int(row["shelf_price"] is not None or row["promo_price"] is not None)
                sized += int(row["weight_normalized"] is not None)
                products.add((row["region"], str(row["product_id"])))
    summary = {
        "source": "kroger",
        "currency": "USD",
        "is_synthetic": False,
        "raw_batches": batches,
        "exported_item_rows": total,
        "priced_item_rows": priced,
        "sized_item_rows": sized,
        "unique_store_products": len(products),
    }
    (output_dir / "export_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as output:
            output.write("## Collected price data\n\n")
            for key, value in summary.items():
                output.write(f"* {key}: {value}\n")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path("raw_data"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/exports/kroger"))
    args = parser.parse_args()
    try:
        print(json.dumps(export_prices(args.raw_dir, args.output_dir)))
        return 0
    except Exception:
        print("Export failed. Check collected payload integrity and store metadata.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
