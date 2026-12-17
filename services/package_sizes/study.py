"""End-to-end study builder for USDA FDC package size outputs and JSON artifact."""

from __future__ import annotations

import argparse
import json
import random
from bisect import bisect_right
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any

from services.package_sizes.events import (
    DEFAULT_RELEASE_DATE,
    FdcExtractionResult,
    PackageSizeEvent,
    extract_events_from_zip,
)
from services.package_sizes.rates import (
    MIN_TOTAL_CHANGES,
    MIN_UPDATED_PAIRS,
    StudyRateSummary,
    compute_study_rates,
)
from services.package_sizes.robustness import compute_robustness
from services.package_sizes.storage import load_events_to_postgres, save_events_to_sqlite
from services.package_sizes.verification import FDC_NUTRIENT_URL_TEMPLATE, write_verification_csv
from services.streaming.unit_normalizer import BaseUnit


def format_parsed_size(value: float, unit: BaseUnit) -> str:
    """Format canonical base-unit quantity cleanly for display."""
    if abs(value - round(value)) < 1e-4:
        return f"{int(round(value))} {unit}"
    return f"{value:.2f} {unit}"


def select_browser_cases(
    events: list[PackageSizeEvent],
    *,
    limit: int = 120,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Select a deterministic, bounded sample of real US events across categories and years."""
    if not events or limit <= 0:
        return []

    by_stratum: dict[tuple[int | None, str, str], list[PackageSizeEvent]] = defaultdict(list)
    for ev in sorted(events, key=lambda e: e.event_id):
        by_stratum[(ev.modified_year, ev.category, ev.direction)].append(ev)

    rng = random.Random(seed)
    keys = sorted(by_stratum, key=lambda k: (k[0] or 0, k[1], k[2]))
    for key in keys:
        rng.shuffle(by_stratum[key])

    picked: list[PackageSizeEvent] = []
    cursors = {key: 0 for key in keys}
    target = min(limit, len(events))
    while len(picked) < target:
        progressed = False
        for key in keys:
            if len(picked) >= target:
                break
            idx = cursors[key]
            bucket = by_stratum[key]
            if idx < len(bucket):
                picked.append(bucket[idx])
                cursors[key] = idx + 1
                progressed = True
        if not progressed:
            break

    picked.sort(key=lambda e: (-(e.modified_year or 0), e.category, e.event_id))
    return [
        {
            "id": ev.event_id,
            "description": ev.description_after or ev.description_before or ev.brand_name,
            "brand_owner": ev.brand_owner,
            "category": ev.category,
            "gtin": ev.gtin_normalized,
            "modified_date_before": ev.modified_date_before,
            "modified_date_after": ev.modified_date_after,
            "raw_before": ev.package_weight_before,
            "raw_after": ev.package_weight_after,
            "parsed_before_display": format_parsed_size(ev.before_value, ev.base_unit),
            "parsed_after_display": format_parsed_size(ev.after_value, ev.base_unit),
            "change_pct": round(ev.pct_change * 100.0, 2),
            "direction": ev.direction,
            "fdc_id_before": ev.fdc_id_before,
            "fdc_id_after": ev.fdc_id_after,
            "fdc_url_after": FDC_NUTRIENT_URL_TEMPLATE.format(fdc_id=ev.fdc_id_after),
        }
        for ev in picked
    ]



def build_change_distribution(events: list[PackageSizeEvent]) -> dict[str, list[int]]:
    """Count all retained signed changes in fixed 5 percentage point bins."""
    edges = list(range(-25, 26, 5))
    counts = [0] * (len(edges) - 1)
    for event in events:
        pct = event.pct_change * 100
        if not edges[0] <= pct <= edges[-1] or pct == 0:
            raise ValueError("Change is outside the retained primary band")
        index = min(bisect_right(edges, pct) - 1, len(counts) - 1)
        counts[index] += 1
    return {"bin_edges": edges, "counts": counts}

def build_study_payload(
    result: FdcExtractionResult,
    rates: StudyRateSummary,
    *,
    verification_sample_size: int = 60,
    cases_limit: int = 120,
) -> dict[str, Any]:
    """Build schema_version 1 JSON payload for `package-size-study.json`."""
    cov = result.coverage
    us_total = max(cov.us_rows, 1)
    pooled_map = {row.label: row for row in rates.pooled_periods}
    p22_23 = pooled_map.get("2022-2023")
    dedup = rates.deduplicated_summary

    return {
        "schema_version": 1,
        "provenance": {
            "zip_filename": cov.zip_filename,
            "zip_sha256": cov.zip_sha256,
            "release_date": cov.release_date,
            "us_rows": cov.us_rows,
            "us_rows_with_barcode": cov.us_rows_with_barcode,
            "unique_barcodes": cov.unique_barcodes,
            "barcodes_with_2plus_readable": cov.barcodes_with_2plus_readable,
            "empty_package_weight_rows": cov.empty_package_weight_rows,
            "empty_package_weight_share_pct": round(
                100.0 * cov.empty_package_weight_rows / us_total, 4
            ),
            "readable_package_weight_rows": cov.readable_package_weight_rows,
            "readable_package_weight_share_pct": round(
                100.0 * cov.readable_package_weight_rows / us_total, 4
            ),
            "unparseable_package_weight_rows": cov.unparseable_package_weight_rows,
            "unparseable_package_weight_share_pct": round(
                100.0 * cov.unparseable_package_weight_rows / us_total, 4
            ),
            "updated_pairs_total": cov.updated_pairs_total,
            "barcodes_with_2plus_revisions": cov.barcodes_with_2plus_revisions,
            "republished_rows_collapsed": cov.republished_rows_collapsed,
            "cross_source_events": rates.cross_source_events,
            "incompatible_unit_pairs": cov.incompatible_unit_pairs,
            "undated_pairs": cov.undated_pairs,
            "reversions_removed_primary": result.primary_reversions_removed,
            "precision_status": "owner_graded_sample",
            "verification_sample_size": verification_sample_size,
        },
        "headline": {
            "total_reductions": rates.total_reductions,
            "total_enlargements": rates.total_enlargements,
            "overall_reduction_share_pct": rates.overall_reduction_share_pct,
            "overall_ci_low": rates.overall_ci_low,
            "overall_ci_high": rates.overall_ci_high,
            "share_2022_2023_pct": p22_23.reduction_share_pct if p22_23 else None,
            "ci_2022_2023_low": p22_23.ci_low if p22_23 else None,
            "ci_2022_2023_high": p22_23.ci_high if p22_23 else None,
            "median_reduction_pct": rates.overall_median_reduction_pct,
            "median_enlargement_pct": rates.overall_median_enlargement_pct,
            "brand_size_deduplicated": {
                "total_events": dedup.total_events,
                "reductions": dedup.reductions,
                "enlargements": dedup.enlargements,
                "reduction_share_pct": dedup.reduction_share_pct,
                "ci_low": dedup.ci_low,
                "ci_high": dedup.ci_high,
                "share_2022_2023_pct": dedup.share_2022_2023_pct,
                "median_reduction_pct": dedup.median_reduction_pct,
            },
        },
        "yearly": [
            {
                "year": row.year,
                "reductions": row.reductions,
                "enlargements": row.enlargements,
                "updated_pairs": row.updated_pairs,
                "reductions_per_1000": row.reductions_per_1000_pairs,
                "reduction_share_pct": row.reduction_share_pct,
                "ci_low": row.ci_low,
                "ci_high": row.ci_high,
                "median_reduction_pct": row.median_reduction_pct,
                "median_enlargement_pct": row.median_enlargement_pct,
                "is_suppressed": row.is_suppressed,
                "is_thin": row.is_thin,
            }
            for row in rates.yearly
        ],
        "pooled_periods": [
            {
                "label": row.label,
                "years": list(row.years),
                "updated_pairs": row.updated_pairs,
                "reductions": row.reductions,
                "enlargements": row.enlargements,
                "reduction_share_pct": row.reduction_share_pct,
                "ci_low": row.ci_low,
                "ci_high": row.ci_high,
                "median_reduction_pct": row.median_reduction_pct,
            }
            for row in rates.pooled_periods
        ],
        "by_source": [asdict(row) for row in rates.providers],
        "source_rise": asdict(rates.provider_rise) if rates.provider_rise else None,
        "category_suppression": {
            "min_total_changes": MIN_TOTAL_CHANGES,
            "min_updated_pairs": MIN_UPDATED_PAIRS,
            "eligible_count": len(rates.categories),
            "suppressed_count": rates.suppressed_category_count,
        },
        "categories": [
            {
                "category": row.category,
                "reductions": row.reductions,
                "enlargements": row.enlargements,
                "updated_pairs": row.updated_pairs,
                "reductions_per_1000": row.reductions_per_1000_pairs,
                "reduction_share_pct": row.reduction_share_pct,
                "ci_low": row.ci_low,
                "ci_high": row.ci_high,
                "median_reduction_pct": row.median_reduction_pct,
            }
            for row in rates.categories
        ],
        "sensitivities": [
            {
                "name": s.name,
                "total_events": s.total_events,
                "reductions": s.reductions,
                "enlargements": s.enlargements,
                "reduction_share_pct": s.reduction_share_pct,
                "ci_low": s.ci_low,
                "ci_high": s.ci_high,
                "median_reduction_pct": s.median_reduction_pct,
                "median_enlargement_pct": s.median_enlargement_pct,
                "reversions_removed": s.reversions_removed,
                "share_2022_2023_pct": s.share_2022_2023_pct,
            }
            for s in [*rates.sensitivities, rates.deduplicated_summary]
        ],
        "cases": select_browser_cases(result.primary_events, limit=cases_limit),
        "change_distribution": build_change_distribution(result.primary_events),
        "robustness": compute_robustness(result.primary_events),
    }


def run_full_study(
    zip_path: Path,
    *,
    sqlite_path: Path,
    verification_csv_path: Path,
    web_json_path: Path,
    release_date: str = DEFAULT_RELEASE_DATE,
) -> tuple[FdcExtractionResult, StudyRateSummary, dict[str, Any]]:
    """Execute extraction, rate computation, verification sampling, storage, and JSON export."""
    result = extract_events_from_zip(zip_path, release_date=release_date)
    rates = compute_study_rates(result)

    sampled = write_verification_csv(
        result.primary_events,
        verification_csv_path,
        sample_size=60,
        seed=42,
    )
    save_events_to_sqlite(result, sqlite_path)
    load_events_to_postgres(result, dry_run=True)

    payload = build_study_payload(
        result,
        rates,
        verification_sample_size=len(sampled),
        cases_limit=120,
    )
    web_json_path.parent.mkdir(parents=True, exist_ok=True)
    web_json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return result, rates, payload


def main(argv: list[str] | None = None) -> int:
    """Regenerate every study output from the FDC zip, including the candidate appendix."""
    from services.package_sizes.candidates import scan_new_barcode_candidates_from_zip

    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Build the US package size study.")
    parser.add_argument("--zip", type=Path, required=True, help="FDC Branded Foods CSV zip")
    parser.add_argument(
        "--sqlite", type=Path, default=root / "data/package_sizes/fdc_package_sizes.sqlite3"
    )
    parser.add_argument(
        "--verification-csv",
        type=Path,
        default=root / "handoff/focus/owner_verification_60.csv",
    )
    parser.add_argument(
        "--web-json",
        type=Path,
        default=root / "apps/web/public/data/package-size-study.json",
    )
    args = parser.parse_args(argv)

    _, rates, payload = run_full_study(
        args.zip,
        sqlite_path=args.sqlite,
        verification_csv_path=args.verification_csv,
        web_json_path=args.web_json,
    )
    payload["unconfirmed_new_barcode_candidates"] = scan_new_barcode_candidates_from_zip(
        args.zip, target_categories={row.category for row in rates.categories[:5]}
    )
    args.web_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        f"wrote {args.web_json.name}: reductions={rates.total_reductions} "
        f"enlargements={rates.total_enlargements}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
