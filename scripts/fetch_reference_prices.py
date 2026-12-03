"""Download and audit the public UK price-history mirror of a Kaggle dataset."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

DATASET = "Rif-SQL/time-series-uk-retail-supermarket-price-data"
ORIGINAL = "https://www.kaggle.com/datasets/declanmcalinden/time-series-uk-supermarket-data"
FILENAME = "base_retail_gb_snappy.parquet"


def audit(path: Path) -> dict[str, Any]:
    import duckdb

    with duckdb.connect() as connection:
        connection.execute("SET memory_limit='512MB'")
        connection.execute("SET threads=2")
        row = connection.execute(
            "SELECT count(*), min(capture_date), max(capture_date), "
            "count(DISTINCT capture_date), count(DISTINCT supermarket_name), "
            "count(*) FILTER (WHERE try_cast(price_gbp AS DOUBLE)>0), "
            "count(DISTINCT (supermarket_name, product_name)) FROM read_parquet(?)",
            [str(path)],
        ).fetchone()
        assert row is not None
    return dict(
        zip(
            (
                "rows",
                "first_date",
                "last_date",
                "capture_dates",
                "retailers",
                "positive_price_rows",
                "retailer_product_names",
            ),
            [row[0], str(row[1]), str(row[2]), *row[3:]],
            strict=True,
        )
    )


def fetch(output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / FILENAME
    manifest_path = output_dir / "manifest.json"
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        metadata = client.get(f"https://huggingface.co/api/datasets/{DATASET}")
        metadata.raise_for_status()
        description = metadata.json()
        revision = description["sha"]
        license_name = description.get("cardData", {}).get("license")
        if license_name != "apache-2.0":
            raise ValueError("The source license differs from the reviewed Apache 2.0 license")
        url = f"https://huggingface.co/datasets/{DATASET}/resolve/{revision}/{FILENAME}"
        if target.exists() and manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            with target.open("rb") as existing:
                digest = hashlib.file_digest(existing, "sha256").hexdigest()
            if digest != manifest["sha256"]:
                raise ValueError("Existing reference data failed its checksum")
            print("Reusing the verified reference dataset.", flush=True)
            return manifest
        digest = hashlib.sha256()
        size = 0
        with client.stream("GET", url) as response:
            response.raise_for_status()
            with target.open("wb") as output:
                for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                    size += len(chunk)
                    if size > 250 * 1024 * 1024:
                        raise ValueError("Reference download exceeded the reviewed size limit")
                    output.write(chunk)
                    digest.update(chunk)
                    if size % (16 * 1024 * 1024) == 0:
                        print(f"Downloaded {size // (1024 * 1024)} MiB", flush=True)
        manifest = {
            "dataset": DATASET,
            "original_source": ORIGINAL,
            "download_url": url,
            "revision": revision,
            "license": license_name,
            "downloaded_at": datetime.now(UTC).isoformat(),
            "bytes": size,
            "sha256": digest.hexdigest(),
            "region": "UK",
            "currency": "GBP",
            "is_synthetic": False,
            "audit": audit(target),
            "limitations": [
                "UK prices are separate from Madison and USD observations.",
                "The mirror uses product names rather than stable UPC identifiers.",
                "Package quantities are not a separately verified historical field.",
                "Do not treat this dataset as proof of package shrinkage.",
            ],
        }
        for name in ("README.md", "NOTICE.MD"):
            response = client.get(
                f"https://huggingface.co/datasets/{DATASET}/resolve/{revision}/{name}"
            )
            response.raise_for_status()
            (output_dir / name).write_bytes(response.content)
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/reference/uk_supermarkets"))
    args = parser.parse_args()
    try:
        print(json.dumps(fetch(args.output), indent=2))
        return 0
    except Exception as exc:
        print(f"Reference data download or audit failed ({type(exc).__name__}).")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
