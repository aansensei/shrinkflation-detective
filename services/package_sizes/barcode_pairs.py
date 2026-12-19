"""Enumerate bounded size-change candidates across distinct barcodes."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass
from itertools import combinations
from pathlib import Path
from typing import Any

from services.package_sizes.candidates import (
    candidate_blocks,
    load_candidate_records,
    ordered_reduction_pair,
)
from services.package_sizes.events import FdcRecord, compute_file_sha256, extract_iso_year
from services.package_sizes.verification import FDC_NUTRIENT_URL_TEMPLATE

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "apps/web/public/data/package-size-study.json"
PAIR_TABLE = ROOT / "data/package_sizes/barcode_pairs.json"
BLOCK_LIMIT = 40


@dataclass(frozen=True)
class BarcodePair:
    """Two dated FDC records with comparable declared quantities."""

    pair_id: str
    owner_key: str
    category: str
    gtin_older: str
    gtin_newer: str
    fdc_id_older: int
    fdc_id_newer: int
    description_older: str
    description_newer: str
    raw_older: str
    raw_newer: str
    modified_date_older: str
    modified_date_newer: str
    fdc_url_older: str
    fdc_url_newer: str
    change_pct: float
    unit: str


def count_date_pairs(group: list[FdcRecord]) -> int:
    """Count possible distinct-date comparisons without enumerating an oversized block."""
    dates = Counter(rec.modified_date for rec in group if rec.modified_date)
    count = 0
    older = 0
    for date, n in sorted(dates.items()):
        count += older * n
        if (extract_iso_year(date) or 0) >= 2019:
            older += n
    return count


def enumerate_pairs(
    records: list[FdcRecord], categories: set[str], *, block_limit: int = BLOCK_LIMIT
) -> tuple[list[BarcodePair], dict[str, int]]:
    """Keep every size-eligible comparison in each bounded, multi-year owner block."""
    if block_limit < 2:
        raise ValueError("Block limit must be at least two")
    counts = {
        "blocks_examined": 0,
        "blocks_dropped": 0,
        "date_pairs_examined": 0,
        "date_pairs_dropped": 0,
        "eligible_pairs": 0,
    }
    pairs: list[BarcodePair] = []
    for (owner, category), group in sorted(candidate_blocks(records, categories).items()):
        years = {extract_iso_year(rec.modified_date) for rec in group} - {None}
        if len(group) < 2 or len(years) < 2:
            continue
        if len(group) > block_limit:
            counts["blocks_dropped"] += 1
            counts["date_pairs_dropped"] += count_date_pairs(group)
            continue
        counts["blocks_examined"] += 1
        counts["date_pairs_examined"] += count_date_pairs(group)
        for left, right in combinations(group, 2):
            result = ordered_reduction_pair(left, right)
            if result is None:
                continue
            older, newer, comp = result
            assert comp.pct_change is not None and comp.base_unit is not None
            ident = hashlib.sha256(
                f"{older.gtin_normalized}:{older.fdc_id}:{newer.gtin_normalized}:{newer.fdc_id}"
                .encode()
            ).hexdigest()
            pairs.append(BarcodePair(
                ident, owner, category, older.gtin_normalized, newer.gtin_normalized,
                older.fdc_id, newer.fdc_id, older.description, newer.description,
                older.package_weight, newer.package_weight, older.modified_date,
                newer.modified_date,
                FDC_NUTRIENT_URL_TEMPLATE.format(fdc_id=older.fdc_id),
                FDC_NUTRIENT_URL_TEMPLATE.format(fdc_id=newer.fdc_id),
                comp.pct_change * 100, comp.base_unit,
            ))
    pairs.sort(key=lambda pair: pair.pair_id)
    counts["eligible_pairs"] = len(pairs)
    return pairs, counts


def build_pair_table(archive: Path, study_path: Path = STUDY) -> dict[str, Any]:
    """Verify the archive hash before loading the study's five frozen categories."""
    study = json.loads(study_path.read_text("utf-8"))
    expected = study["provenance"]["zip_sha256"]
    if compute_file_sha256(archive) != expected:
        raise ValueError("Archive SHA-256 differs from the published study")
    categories = set(study["unconfirmed_new_barcode_candidates"]["target_categories"])
    if len(categories) != 5:
        raise ValueError("Expected the five study categories")
    pairs, counts = enumerate_pairs(load_candidate_records(archive, categories), categories)
    return {
        "schema_version": 1,
        "zip_sha256": expected,
        "categories": sorted(categories),
        "block_limit": BLOCK_LIMIT,
        "counts": counts,
        "pairs": [asdict(pair) for pair in pairs],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--study", type=Path, default=STUDY)
    parser.add_argument("--output", type=Path, default=PAIR_TABLE)
    args = parser.parse_args(argv)
    try:
        table = build_pair_table(args.archive, args.study)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(json.dumps(table["counts"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
