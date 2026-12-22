"""Count why graded events were judged false or unsure, without releasing any row.

The per row cause file and both graded sheets stay private. Brand differences come from the
USDA archive, because the grading sheet carries only one record's brand.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from services.package_sizes.precision import read_sheet

CAUSES = (
    "different_product_or_variant",
    "rebrand_continuity",
    "record_conflict",
    "no_content_change",
    "not_recorded",
)
Brand = tuple[str, str]


def count_causes(
    rows: list[dict[str, str]], causes: dict[str, str]
) -> dict[str, dict[str, int]]:
    """Require exactly one known cause per false or unsure row, then count by verdict."""
    errors = {r["event_id"]: r["owner_verdict"] for r in rows if r["owner_verdict"] != "real"}
    if set(causes) != set(errors) or not set(causes.values()) <= set(CAUSES):
        raise ValueError("Causes must cover every false or unsure event, once, with known labels")
    counts = Counter((causes[event], verdict) for event, verdict in errors.items())
    return {
        cause: {verdict: counts[cause, verdict] for verdict in ("false", "unsure")}
        for cause in CAUSES
    }


def brand_differs(before: Brand, after: Brand) -> bool:
    """Compare owner and brand name as recorded, ignoring case, spacing and punctuation."""

    def key(text: str) -> str:
        return "".join(ch for ch in text.lower() if ch.isalnum())

    return any(
        key(a) and key(b) and key(a) != key(b) for a, b in zip(before, after, strict=True)
    )


def count_brand_differences(
    rows: list[dict[str, str]], brands: dict[str, Brand]
) -> dict[str, int]:
    """Count events per verdict whose two records disagree on brand."""
    counts: Counter[str] = Counter()
    for row in rows:
        _, before, after = row["event_id"].split(":")
        if brand_differs(brands[before], brands[after]):
            counts[row["owner_verdict"]] += 1
    return {verdict: counts[verdict] for verdict in ("real", "false", "unsure")}


def read_brands(zip_path: Path, fdc_ids: set[str]) -> dict[str, Brand]:
    """Stream branded_food.csv and keep brand owner and name for the requested records."""
    found: dict[str, Brand] = {}
    with zipfile.ZipFile(zip_path) as archive:
        member = next(n for n in archive.namelist() if n.endswith("branded_food.csv"))
        with archive.open(member) as handle:
            text = io.TextIOWrapper(handle, encoding="utf-8", errors="replace")
            for record in csv.DictReader(text):
                if record["fdc_id"] in fdc_ids:
                    found[record["fdc_id"]] = (record["brand_owner"], record["brand_name"])
    if set(found) != fdc_ids:
        raise ValueError("Archive does not contain every graded record")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wave1-sheet", type=Path, required=True)
    parser.add_argument("--wave2-sheet", type=Path, required=True)
    parser.add_argument("--causes", type=Path, required=True)
    parser.add_argument("--zip", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        waves = [read_sheet(args.wave1_sheet), read_sheet(args.wave2_sheet)]
        with args.causes.open(encoding="utf-8-sig", newline="") as handle:
            cause_rows = list(csv.DictReader(handle))
        causes = {row["event_id"]: row["cause"] for row in cause_rows}
        if len(causes) != len(cause_rows):
            raise ValueError("Duplicate event in the cause file")
        ids = {part for rows in waves for r in rows for part in r["event_id"].split(":")[1:]}
        brands = read_brands(args.zip, ids)
        result: dict[str, Any] = {
            "causes": count_causes(waves[0] + waves[1], causes),
            "brand_differs": {
                name: count_brand_differences(rows, brands)
                for name, rows in zip(("first", "second"), waves, strict=True)
            },
        }
    except (OSError, ValueError, KeyError, StopIteration) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
