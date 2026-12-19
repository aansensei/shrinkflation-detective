"""Bounded new-barcode replacement candidate scanner reusing matching similarity."""

from __future__ import annotations

import csv
import io
import posixpath
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from services.ml.matching.baseline import generate_baseline_candidates, token_jaccard
from services.ml.matching.schema import CohortProduct
from services.package_sizes.events import (
    FdcRecord,
    compute_file_sha256,
    extract_iso_year,
    normalize_gtin,
)
from services.package_sizes.parser import (
    SizeComparison,
    compare_package_sizes,
    parse_size_candidates,
)
from services.package_sizes.study import format_parsed_size
from services.package_sizes.verification import FDC_NUTRIENT_URL_TEMPLATE


def candidate_blocks(
    records: list[FdcRecord], target_categories: set[str] | None
) -> dict[tuple[str, str], list[FdcRecord]]:
    """Select the latest readable record per barcode and group by owner and category."""
    latest_by_gtin: dict[str, FdcRecord] = {}
    for rec in records:
        if not rec.gtin_normalized or not rec.brand_owner or not rec.description:
            continue
        if target_categories is not None and rec.branded_food_category not in target_categories:
            continue
        if not parse_size_candidates(rec.package_weight):
            continue
        prev = latest_by_gtin.get(rec.gtin_normalized)
        sort_key = (rec.modified_date, rec.available_date, rec.publication_date, rec.fdc_id)
        if prev is None or sort_key > (
            prev.modified_date,
            prev.available_date,
            prev.publication_date,
            prev.fdc_id,
        ):
            latest_by_gtin[rec.gtin_normalized] = rec

    blocks: dict[tuple[str, str], list[FdcRecord]] = defaultdict(list)
    for rec in latest_by_gtin.values():
        norm_brand = " ".join(rec.brand_owner.split()).upper()
        if not norm_brand:
            continue
        blocks[(norm_brand, rec.branded_food_category)].append(rec)

    return dict(blocks)


def ordered_reduction_pair(
    left: FdcRecord, right: FdcRecord
) -> tuple[FdcRecord, FdcRecord, SizeComparison] | None:
    """Apply the appendix chronology and size rule without filtering title similarity."""
    if left.gtin_normalized == right.gtin_normalized:
        return None
    if (
        not left.modified_date
        or not right.modified_date
        or left.modified_date == right.modified_date
    ):
        return None
    older, newer = (left, right) if left.modified_date < right.modified_date else (right, left)
    if (extract_iso_year(older.modified_date) or 0) < 2019:
        return None
    comp = compare_package_sizes(
        older.package_weight,
        newer.package_weight,
        min_change_pct=0.02,
        max_change_pct=0.25,
    )
    if not comp.changed or comp.direction != "reduction":
        return None
    if comp.before_value is None or comp.after_value is None or comp.base_unit is None:
        return None
    if comp.pct_change is None:
        return None
    return older, newer, comp


def scan_new_barcode_candidates(
    records: list[FdcRecord],
    *,
    zip_sha256: str,
    target_categories: set[str] | None = None,
    min_jaccard: float = 0.75,
    max_per_block: int = 40,
    max_candidates: int = 30,
) -> dict[str, Any]:
    """Scan a bounded set of brand-category blocks for possible replaced-barcode shrinks.

    All returned pairs remain strictly unconfirmed candidates because distinct
    barcodes can represent coexisting package sizes rather than replacements.
    """
    blocks = candidate_blocks(records, target_categories)

    cohort_products: list[CohortProduct] = []
    rec_by_fdc_id: dict[int, FdcRecord] = {}
    sha_token = zip_sha256 if len(zip_sha256) == 64 else "0" * 64

    for (norm_brand, cat), group in sorted(blocks.items()):
        if not 2 <= len(group) <= max_per_block:
            continue
        years = {extract_iso_year(r.modified_date) for r in group}
        years.discard(None)
        if len(years) < 2:
            continue
        block_key = f"{norm_brand}::{cat}"
        for rec in group:
            rec_by_fdc_id[rec.fdc_id] = rec
            cohort_products.append(
                CohortProduct(
                    product_id=rec.fdc_id,
                    code=rec.gtin_normalized,
                    product_name=rec.description,
                    brands=rec.brand_owner,
                    normalized_brand=block_key,
                    family_id=block_key,
                    quantity_raw=rec.package_weight,
                    us_price_count=1,
                    first_observed_date=rec.modified_date or None,
                    last_observed_date=rec.modified_date or None,
                    source="usda_fdc",
                    snapshot_sha256=sha_token,
                )
            )

    baseline_pairs, summary = generate_baseline_candidates(
        cohort_products,
        min_score=min_jaccard,
        max_pairs_per_block=50,
        include_outside_probes=False,
    )

    candidates: list[dict[str, Any]] = []
    for pair in baseline_pairs:
        left = rec_by_fdc_id[pair.left_product_id]
        right = rec_by_fdc_id[pair.right_product_id]
        ordered = ordered_reduction_pair(left, right)
        if ordered is None:
            continue
        older, newer, comp = ordered
        assert comp.before_value is not None and comp.after_value is not None
        assert comp.base_unit is not None and comp.pct_change is not None
        score, shared = token_jaccard(older.description, newer.description)
        if score < min_jaccard:
            continue
        candidates.append(
            {
                "status": "unconfirmed_candidate",
                "brand_owner": older.brand_owner,
                "category": older.branded_food_category,
                "gtin_older": older.gtin_normalized,
                "gtin_newer": newer.gtin_normalized,
                "description_older": older.description,
                "description_newer": newer.description,
                "modified_date_older": older.modified_date,
                "modified_date_newer": newer.modified_date,
                "raw_older": older.package_weight,
                "raw_newer": newer.package_weight,
                "parsed_older_display": format_parsed_size(comp.before_value, comp.base_unit),
                "parsed_newer_display": format_parsed_size(comp.after_value, comp.base_unit),
                "change_pct": round(comp.pct_change * 100.0, 2),
                "title_jaccard": round(score, 4),
                "shared_shingles": list(shared),
                "fdc_url_older": FDC_NUTRIENT_URL_TEMPLATE.format(fdc_id=older.fdc_id),
                "fdc_url_newer": FDC_NUTRIENT_URL_TEMPLATE.format(fdc_id=newer.fdc_id),
            }
        )

    candidates.sort(key=lambda c: (-c["title_jaccard"], c["change_pct"], c["gtin_older"]))
    return {
        "status": "unconfirmed_candidate_appendix",
        "note": (
            "Bounded candidate scan across top reduction categories using "
            "services.ml.matching.baseline. Distinct barcodes may be coexisting sizes "
            "rather than confirmed replacements."
        ),
        "target_categories": sorted(target_categories) if target_categories else [],
        "scanned_products": summary.product_count,
        "scanned_brand_blocks": summary.brand_blocks_non_empty,
        "matching_runtime_seconds": summary.runtime_seconds,
        "total_filtered_candidates": len(candidates),
        "candidates": candidates[:max_candidates],
    }


def load_candidate_records(zip_path: Path, target_categories: set[str]) -> list[FdcRecord]:
    """Load the US records and description metadata for the specified categories."""
    raw_records: list[FdcRecord] = []
    needed_fdc_ids: set[int] = set()

    with zipfile.ZipFile(zip_path) as zf:
        branded_name = next(
            n for n in zf.namelist() if posixpath.basename(n) == "branded_food.csv"
        )
        food_name = next(n for n in zf.namelist() if posixpath.basename(n) == "food.csv")

        with zf.open(branded_name) as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8", errors="replace"))
            for row in reader:
                if (row.get("market_country") or "").strip() != "United States":
                    continue
                cat = (row.get("branded_food_category") or "").strip()
                if cat not in target_categories:
                    continue
                pw = (row.get("package_weight") or "").strip()
                gtin = normalize_gtin(row.get("gtin_upc"))
                brand = (row.get("brand_owner") or "").strip()
                fdc_raw = (row.get("fdc_id") or "").strip()
                if not pw or not gtin or not brand or not fdc_raw.isdigit():
                    continue
                fdc_id = int(fdc_raw)
                needed_fdc_ids.add(fdc_id)
                raw_records.append(
                    FdcRecord(
                        fdc_id=fdc_id,
                        gtin_normalized=sys.intern(gtin),
                        brand_owner=sys.intern(brand),
                        brand_name=sys.intern((row.get("brand_name") or "").strip()),
                        branded_food_category=sys.intern(cat),
                        package_weight=sys.intern(pw),
                        modified_date=sys.intern((row.get("modified_date") or "").strip()),
                        available_date=sys.intern((row.get("available_date") or "").strip()),
                    )
                )

        food_meta: dict[int, tuple[str, str]] = {}
        with zf.open(food_name) as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8", errors="replace"))
            for row in reader:
                fdc_raw = (row.get("fdc_id") or "").strip()
                if fdc_raw.isdigit():
                    fid = int(fdc_raw)
                    if fid in needed_fdc_ids:
                        food_meta[fid] = (
                            (row.get("description") or "").strip(),
                            sys.intern((row.get("publication_date") or "").strip()),
                        )

    enriched = [
        FdcRecord(
            fdc_id=r.fdc_id,
            gtin_normalized=r.gtin_normalized,
            brand_owner=r.brand_owner,
            brand_name=r.brand_name,
            branded_food_category=r.branded_food_category,
            package_weight=r.package_weight,
            modified_date=r.modified_date,
            available_date=r.available_date,
            publication_date=food_meta.get(r.fdc_id, ("", ""))[1],
            description=food_meta.get(r.fdc_id, ("", ""))[0],
        )
        for r in raw_records
    ]

    return enriched


def scan_new_barcode_candidates_from_zip(
    zip_path: Path,
    *,
    target_categories: set[str],
    max_candidates: int = 30,
) -> dict[str, Any]:
    """Stream top-category US records from the FDC zip for bounded candidate scanning."""
    zip_sha256 = compute_file_sha256(zip_path)
    enriched = load_candidate_records(zip_path, target_categories)

    return scan_new_barcode_candidates(
        enriched,
        zip_sha256=zip_sha256,
        target_categories=target_categories,
        max_candidates=max_candidates,
    )
