"""Reproduce the post hoc comparison of dated revisions and all saved rows."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.package_sizes import events  # noqa: E402
from services.package_sizes.events import FdcExtractionResult, FdcRecord  # noqa: E402
from services.package_sizes.parser import compare_package_sizes  # noqa: E402
from services.package_sizes.rates import brand_cluster_bootstrap_ci  # noqa: E402

DEFAULT_ZIP = ROOT / "data/fdc/FoodData_Central_branded_food_csv_2026-10-29.zip"
OUTPUT = ROOT / "docs/evidence/republished_rows_2026-10-29.json"
PUBLISHED = ROOT / "apps/web/public/data/package-size-study.json"


def keep_every_row(records: list[FdcRecord]) -> list[FdcRecord]:
    """Order all copies as in the historical post hoc comparison."""
    return sorted(
        records, key=lambda r: (r.modified_date, r.available_date, r.publication_date, r.fdc_id)
    )


def load_records(zip_path: Path) -> tuple[FdcExtractionResult, list[FdcRecord]]:
    """Capture enriched readable records while running the unchanged published extraction."""
    captured: list[FdcRecord] = []
    analyze = events.analyze_records

    def capture(records: Iterable[FdcRecord], **kwargs: Any) -> FdcExtractionResult:
        captured.extend(records)
        return analyze(captured, **kwargs)

    with patch.object(events, "analyze_records", capture):
        result = events.extract_events_from_zip(zip_path)
    return result, captured


def summarize(result: FdcExtractionResult) -> dict[str, Any]:
    """Aggregate the primary events and comparable pair denominators."""
    cov, found = result.coverage, result.primary_events
    years = {}
    for year in (2021, 2022, 2023):
        pairs = cov.updated_pairs_by_year.get(year, 0)
        reductions = sum(e.direction == "reduction" and e.modified_year == year for e in found)
        enlargements = sum(e.direction == "enlargement" and e.modified_year == year for e in found)
        years[str(year)] = {
            "pairs": pairs,
            "reductions": reductions,
            "enlargements": enlargements,
            "per_1000": round(1000 * reductions / pairs, 2) if pairs else None,
        }
    reductions = sum(e.direction == "reduction" for e in found)
    low, high = brand_cluster_bootstrap_ci(found)
    return {
        "pairs_total": cov.updated_pairs_total,
        "reductions": reductions,
        "enlargements": len(found) - reductions,
        "share_pct": round(100 * reductions / len(found), 2) if found else None,
        "share_ci": [low, high],
        "reversions_removed": result.primary_reversions_removed,
        "rows_collapsed": cov.republished_rows_collapsed,
        "years": years,
    }


def describe_copies(by_gtin: dict[str, list[FdcRecord]]) -> dict[str, int]:
    """Count groups of records that share a barcode and modified date."""
    totals: Counter[str] = Counter({
        "groups": 0, "extra_rows": 0, "groups_same_weight": 0, "groups_same_listed_fields": 0,
    })
    for records in by_gtin.values():
        groups: dict[str, list[FdcRecord]] = defaultdict(list)
        for record in records:
            groups[record.modified_date].append(record)
        for group in groups.values():
            if len(group) < 2:
                continue
            totals["groups"] += 1
            totals["extra_rows"] += len(group) - 1
            totals["groups_same_weight"] += len({r.package_weight for r in group}) == 1
            totals["groups_same_listed_fields"] += len({
                (r.package_weight, r.description, r.brand_owner, r.brand_name,
                 r.branded_food_category, r.data_source) for r in group
            }) == 1
    return dict(totals)


def describe_dropped(by_gtin: dict[str, list[FdcRecord]]) -> dict[str, int]:
    """Compare each collapsed row's declared weight with the retained revision."""
    kinds: Counter[str] = Counter({
        "same_text": 0, "same_size_other_text": 0, "different_size": 0, "not_comparable": 0,
    })
    for records in by_gtin.values():
        kept = {r.modified_date: r for r in events.latest_revision_per_date(records)}
        for record in records:
            keep = kept[record.modified_date]
            if record is keep:
                continue
            if record.package_weight == keep.package_weight:
                kinds["same_text"] += 1
                continue
            comparison = compare_package_sizes(
                record.package_weight, keep.package_weight,
                min_change_pct=0.02, max_change_pct=None,
            )
            if not comparison.comparable:
                kinds["not_comparable"] += 1
            else:
                kinds["different_size" if comparison.changed else "same_size_other_text"] += 1
    return dict(kinds)


def compare_revisions(
    deduped: FdcExtractionResult, records: list[FdcRecord]
) -> dict[str, Any]:
    """Apply the same parser and event filters with and without revision collapsing."""
    with patch.object(events, "latest_revision_per_date", keep_every_row):
        raw = events.analyze_records(records, zip_filename=deduped.coverage.zip_filename)
    by_gtin: dict[str, list[FdcRecord]] = defaultdict(list)
    for record in records:
        by_gtin[record.gtin_normalized].append(record)
    clean_summary, raw_summary = summarize(deduped), summarize(raw)
    return {
        "zip_sha256": deduped.coverage.zip_sha256,
        "one_row_per_revision": clean_summary,
        "every_row": raw_summary,
        "copies": describe_copies(by_gtin),
        "dropped_rows": describe_dropped(by_gtin),
        "derived": derive_comparison(clean_summary, raw_summary),
    }


def derive_comparison(clean: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
    """Reproduce the letter's ratios of displayed yearly rates and pair counts."""

    def ratio(num: float | None, den: float | None, digits: int = 2) -> float | None:
        return round(num / den, digits) if num is not None and den else None

    clean_years, raw_years = clean["years"], raw["years"]
    share_kept = ratio(clean_years["2021"]["pairs"], raw_years["2021"]["pairs"], 12)
    return {
        "rise_2021_to_2023_every_row": ratio(
            raw_years["2023"]["per_1000"], raw_years["2021"]["per_1000"]
        ),
        "rise_2021_to_2023_one_row": ratio(
            clean_years["2023"]["per_1000"], clean_years["2021"]["per_1000"]
        ),
        "pairs_inflation": {
            year: ratio(raw_years[year]["pairs"], row["pairs"])
            for year, row in clean_years.items()
        },
        "share_of_2021_pairs_removed": round(1 - share_kept, 3) if share_kept is not None else None,
    }


def matches_published(out: dict[str, Any], published: dict[str, Any]) -> bool:
    """Check the reported aggregates against the published one revision study."""
    mine = out["one_row_per_revision"]
    head, provenance = published["headline"], published["provenance"]
    if not (
        out["zip_sha256"] == provenance["zip_sha256"]
        and mine["pairs_total"] == provenance["updated_pairs_total"]
        and mine["rows_collapsed"] == provenance["republished_rows_collapsed"]
        and mine["reversions_removed"] == provenance["reversions_removed_primary"]
        and mine["reductions"] == head["total_reductions"]
        and mine["enlargements"] == head["total_enlargements"]
        and mine["share_pct"] == head["overall_reduction_share_pct"]
        and mine["share_ci"] == [head["overall_ci_low"], head["overall_ci_high"]]
    ):
        return False
    yearly = {str(row["year"]): row for row in published["yearly"]}
    return all(
        row == {
            "pairs": yearly[year]["updated_pairs"],
            "reductions": yearly[year]["reductions"],
            "enlargements": yearly[year]["enlargements"],
            "per_1000": yearly[year]["reductions_per_1000"],
        }
        for year, row in mine["years"].items()
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", nargs="?", type=Path, default=DEFAULT_ZIP)
    args = parser.parse_args()
    result, records = load_records(args.zip)
    out = compare_revisions(result, records)
    published = json.loads(PUBLISHED.read_text("utf-8"))
    if not matches_published(out, published):
        raise SystemExit("Recount differs from the published study; no artifact written.")
    out["matches_published"] = True
    OUTPUT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
