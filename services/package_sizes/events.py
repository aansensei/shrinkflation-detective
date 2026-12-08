"""Stream USDA FDC branded food records and extract package size change events."""

from __future__ import annotations

import csv
import hashlib
import io
import posixpath
import sys
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path

from services.package_sizes.parser import (
    Direction,
    SizeComparison,
    compare_package_sizes,
    parse_size_candidates,
)
from services.streaming.unit_normalizer import BaseUnit

DEFAULT_RELEASE_DATE = "2026-10-29"


@dataclass(frozen=True, slots=True)
class FdcRecord:
    """Single USDA FoodData Central branded food record."""

    fdc_id: int
    gtin_normalized: str
    brand_owner: str
    brand_name: str
    branded_food_category: str
    package_weight: str
    modified_date: str
    available_date: str
    publication_date: str = ""
    description: str = ""
    data_source: str = ""


@dataclass(frozen=True, slots=True)
class PackageSizeEvent:
    """Surviving package size transition along a single normalized barcode."""

    event_id: str
    gtin_normalized: str
    brand_owner: str
    brand_name: str
    category: str
    description_before: str
    description_after: str
    fdc_id_before: int
    fdc_id_after: int
    modified_date_before: str
    modified_date_after: str
    modified_year: int | None
    package_weight_before: str
    package_weight_after: str
    before_value: float
    after_value: float
    base_unit: BaseUnit
    pct_change: float
    abs_change_pct: float
    direction: Direction
    data_source_before: str = ""
    data_source: str = ""


@dataclass(frozen=True)
class DatasetCoverage:
    """Row, barcode, parser, and updated-pair denominator counts."""

    zip_filename: str
    zip_sha256: str
    release_date: str
    us_rows: int
    us_rows_with_barcode: int
    empty_package_weight_rows: int
    readable_package_weight_rows: int
    unparseable_package_weight_rows: int
    unique_barcodes: int
    barcodes_with_2plus_readable: int
    updated_pairs_total: int
    incompatible_unit_pairs: int
    undated_pairs: int
    updated_pairs_by_year: dict[int, int]
    updated_pairs_by_category: dict[str, int]
    barcodes_with_2plus_revisions: int = 0
    republished_rows_collapsed: int = 0
    updated_pairs_by_source_year: dict[tuple[str, int], int] = field(default_factory=dict)


@dataclass(frozen=True)
class SensitivityBand:
    """Events extracted under one `(min_change_pct, max_change_pct)` band."""

    name: str
    min_change_pct: float
    max_change_pct: float | None
    events: list[PackageSizeEvent]
    reversions_removed: int


@dataclass(frozen=True)
class FdcExtractionResult:
    """Complete extraction output for primary and sensitivity specifications."""

    coverage: DatasetCoverage
    primary_events: list[PackageSizeEvent]
    primary_reversions_removed: int
    sensitivities: dict[str, SensitivityBand]


@dataclass(frozen=True, slots=True)
class _RawTransition:
    before_rec: FdcRecord
    after_rec: FdcRecord
    comparison: SizeComparison


def normalize_gtin(gtin_upc: str | None) -> str:
    """Strip whitespace and leading zeros from a GTIN/UPC barcode."""
    if not gtin_upc:
        return ""
    return gtin_upc.strip().lstrip("0")


def extract_iso_year(date_str: str | None) -> int | None:
    """Extract integer calendar year from an ISO `YYYY-MM-DD` date string."""
    if not date_str:
        return None
    cleaned = date_str.strip()
    if len(cleaned) >= 10 and cleaned[4] == "-" and cleaned[7] == "-" and cleaned[:4].isdigit():
        return int(cleaned[:4])
    return None


def compute_file_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a file in streaming 1 MiB chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _find_zip_member(zf: zipfile.ZipFile, basename: str) -> str:
    matches = [name for name in zf.namelist() if posixpath.basename(name) == basename]
    if not matches:
        raise FileNotFoundError(f"{basename} not found inside {zf.filename}")
    return matches[0]


def latest_revision_per_date(records: list[FdcRecord]) -> list[FdcRecord]:
    """Keep the newest publication of each `modified_date`.

    FDC republishes a record without changing it. Those copies are not updates, so
    only one record per dated revision takes part in pairing.
    """
    newest: dict[str, FdcRecord] = {}
    for rec in sorted(records, key=lambda r: (r.modified_date, r.publication_date, r.fdc_id)):
        newest[rec.modified_date] = rec
    return [newest[date] for date in sorted(newest)]


def _pair_category(before_rec: FdcRecord, after_rec: FdcRecord) -> str:
    return (
        after_rec.branded_food_category
        or before_rec.branded_food_category
        or "Uncategorized"
    )


def extract_events_for_band(
    readable_by_gtin: dict[str, list[FdcRecord]],
    *,
    min_change_pct: float = 0.02,
    max_change_pct: float | None = 0.25,
    comparison_cache: dict[tuple[str, str, float], SizeComparison] | None = None,
) -> tuple[list[PackageSizeEvent], int]:
    """Detect package size changes per barcode and cancel `A -> B -> A` reversions.

    Reversion cancellation runs on all `>= min_change_pct` transitions prior to
    applying `max_change_pct`, preventing asymmetric >20% reductions whose return
    enlargement exceeds 25% from surviving as false reductions.
    """
    cache = comparison_cache if comparison_cache is not None else {}

    def _compare(before_pw: str, after_pw: str) -> SizeComparison:
        key = (before_pw, after_pw, min_change_pct)
        cached = cache.get(key)
        if cached is None:
            cached = compare_package_sizes(
                before_pw,
                after_pw,
                min_change_pct=min_change_pct,
                max_change_pct=None,
            )
            cache[key] = cached
        return cached

    events: list[PackageSizeEvent] = []
    reversions_removed = 0

    for gtin in sorted(readable_by_gtin):
        records = readable_by_gtin[gtin]
        if len(records) < 2:
            continue

        stack: list[_RawTransition] = []
        for idx in range(1, len(records)):
            before_rec = records[idx - 1]
            after_rec = records[idx]
            comp = _compare(before_rec.package_weight, after_rec.package_weight)
            if not comp.comparable or not comp.changed:
                continue

            current = _RawTransition(before_rec=before_rec, after_rec=after_rec, comparison=comp)
            if stack:
                back_comp = _compare(
                    stack[-1].before_rec.package_weight,
                    after_rec.package_weight,
                )
                if back_comp.comparable and not back_comp.changed:
                    stack.pop()
                    reversions_removed += 2
                    continue
            stack.append(current)

        for trans in stack:
            comp = trans.comparison
            if comp.pct_change is None or comp.before_value is None or comp.after_value is None:
                continue
            if comp.base_unit is None or comp.direction is None:
                continue
            abs_pct = abs(comp.pct_change)
            if max_change_pct is not None and abs_pct > max_change_pct:
                continue

            before_rec = trans.before_rec
            after_rec = trans.after_rec
            mod_year = extract_iso_year(after_rec.modified_date)
            events.append(
                PackageSizeEvent(
                    event_id=f"{gtin}:{before_rec.fdc_id}:{after_rec.fdc_id}",
                    gtin_normalized=gtin,
                    brand_owner=after_rec.brand_owner or before_rec.brand_owner,
                    brand_name=after_rec.brand_name or before_rec.brand_name,
                    category=_pair_category(before_rec, after_rec),
                    description_before=before_rec.description,
                    description_after=after_rec.description,
                    fdc_id_before=before_rec.fdc_id,
                    fdc_id_after=after_rec.fdc_id,
                    modified_date_before=before_rec.modified_date,
                    modified_date_after=after_rec.modified_date,
                    modified_year=mod_year,
                    package_weight_before=before_rec.package_weight,
                    package_weight_after=after_rec.package_weight,
                    before_value=comp.before_value,
                    after_value=comp.after_value,
                    base_unit=comp.base_unit,
                    pct_change=comp.pct_change,
                    abs_change_pct=abs_pct,
                    direction=comp.direction,
                    data_source_before=before_rec.data_source,
                    data_source=after_rec.data_source,
                )
            )

    return events, reversions_removed


def analyze_records(
    records: Iterable[FdcRecord],
    *,
    zip_filename: str = "in-memory",
    zip_sha256: str = "",
    release_date: str = DEFAULT_RELEASE_DATE,
    us_rows_override: int | None = None,
    empty_pw_override: int | None = None,
    unparseable_pw_override: int | None = None,
) -> FdcExtractionResult:
    """Run ordering, denominator counting, primary band, and sensitivity extraction."""
    parse_cache: dict[str, bool] = {}
    by_gtin: dict[str, list[FdcRecord]] = defaultdict(list)

    us_rows_seen = 0
    us_rows_with_barcode = 0
    empty_pw = 0
    readable_pw = 0
    unparseable_pw = 0
    all_barcodes: set[str] = set()

    for rec in records:
        us_rows_seen += 1
        pw = rec.package_weight.strip()
        if not pw:
            empty_pw += 1
            is_readable = False
        else:
            cached = parse_cache.get(pw)
            if cached is None:
                cached = len(parse_size_candidates(pw)) > 0
                parse_cache[pw] = cached
            is_readable = cached
            if is_readable:
                readable_pw += 1
            else:
                unparseable_pw += 1

        if not rec.gtin_normalized:
            continue
        us_rows_with_barcode += 1
        all_barcodes.add(rec.gtin_normalized)
        if is_readable:
            by_gtin[rec.gtin_normalized].append(rec)

    readable_by_gtin: dict[str, list[FdcRecord]] = {}
    barcodes_with_2plus_readable = 0
    updated_pairs_total = 0
    incompatible_unit_pairs = 0
    undated_pairs = 0
    updated_pairs_by_year: Counter[int] = Counter()
    updated_pairs_by_category: Counter[str] = Counter()
    updated_pairs_by_source_year: Counter[tuple[str, int]] = Counter()
    republished_rows_collapsed = 0

    comp_cache: dict[tuple[str, str, float], SizeComparison] = {}

    for gtin, recs in by_gtin.items():
        if len(recs) < 2:
            continue
        barcodes_with_2plus_readable += 1
        recs_sorted = latest_revision_per_date(recs)
        republished_rows_collapsed += len(recs) - len(recs_sorted)
        if len(recs_sorted) < 2:
            continue
        readable_by_gtin[gtin] = recs_sorted

        for idx in range(1, len(recs_sorted)):
            b_rec = recs_sorted[idx - 1]
            a_rec = recs_sorted[idx]
            key = (b_rec.package_weight, a_rec.package_weight, 0.02)
            comp = comp_cache.get(key)
            if comp is None:
                comp = compare_package_sizes(
                    b_rec.package_weight,
                    a_rec.package_weight,
                    min_change_pct=0.02,
                    max_change_pct=None,
                )
                comp_cache[key] = comp
            if not comp.comparable:
                incompatible_unit_pairs += 1
                continue
            mod_year = extract_iso_year(a_rec.modified_date)
            if mod_year is None:
                undated_pairs += 1
                continue
            updated_pairs_total += 1
            updated_pairs_by_year[mod_year] += 1
            updated_pairs_by_category[_pair_category(b_rec, a_rec)] += 1
            updated_pairs_by_source_year[(a_rec.data_source, mod_year)] += 1

    unique_barcodes = len(all_barcodes)
    us_rows_total = us_rows_override if us_rows_override is not None else us_rows_seen

    coverage = DatasetCoverage(
        zip_filename=zip_filename,
        zip_sha256=zip_sha256,
        release_date=release_date,
        us_rows=us_rows_total,
        us_rows_with_barcode=us_rows_with_barcode,
        empty_package_weight_rows=empty_pw_override if empty_pw_override is not None else empty_pw,
        readable_package_weight_rows=readable_pw,
        unparseable_package_weight_rows=(
            unparseable_pw_override if unparseable_pw_override is not None else unparseable_pw
        ),
        unique_barcodes=unique_barcodes,
        barcodes_with_2plus_readable=barcodes_with_2plus_readable,
        updated_pairs_total=updated_pairs_total,
        incompatible_unit_pairs=incompatible_unit_pairs,
        undated_pairs=undated_pairs,
        updated_pairs_by_year=dict(sorted(updated_pairs_by_year.items())),
        updated_pairs_by_category=dict(updated_pairs_by_category),
        barcodes_with_2plus_revisions=len(readable_by_gtin),
        republished_rows_collapsed=republished_rows_collapsed,
        updated_pairs_by_source_year=dict(updated_pairs_by_source_year),
    )

    primary_events, primary_rev = extract_events_for_band(
        readable_by_gtin,
        min_change_pct=0.02,
        max_change_pct=0.25,
        comparison_cache=comp_cache,
    )
    band_1, rev_1 = extract_events_for_band(
        readable_by_gtin,
        min_change_pct=0.01,
        max_change_pct=0.25,
        comparison_cache=comp_cache,
    )
    band_5, rev_5 = extract_events_for_band(
        readable_by_gtin,
        min_change_pct=0.05,
        max_change_pct=0.25,
        comparison_cache=comp_cache,
    )
    band_nocap, rev_nocap = extract_events_for_band(
        readable_by_gtin,
        min_change_pct=0.02,
        max_change_pct=None,
        comparison_cache=comp_cache,
    )

    sensitivities = {
        "1_to_25_pct": SensitivityBand("1_to_25_pct", 0.01, 0.25, band_1, rev_1),
        "2_to_25_pct": SensitivityBand("2_to_25_pct", 0.02, 0.25, primary_events, primary_rev),
        "5_to_25_pct": SensitivityBand("5_to_25_pct", 0.05, 0.25, band_5, rev_5),
        "2_pct_no_ceiling": SensitivityBand(
            "2_pct_no_ceiling", 0.02, None, band_nocap, rev_nocap
        ),
    }

    return FdcExtractionResult(
        coverage=coverage,
        primary_events=primary_events,
        primary_reversions_removed=primary_rev,
        sensitivities=sensitivities,
    )


def extract_events_from_zip(
    zip_path: Path,
    *,
    release_date: str = DEFAULT_RELEASE_DATE,
) -> FdcExtractionResult:
    """Stream `branded_food.csv` and `food.csv` directly from the FDC zip archive."""
    zip_sha256 = compute_file_sha256(zip_path)
    parse_cache: dict[str, bool] = {}

    us_rows = 0
    us_rows_with_barcode = 0
    empty_pw = 0
    readable_pw = 0
    unparseable_pw = 0
    all_barcodes: set[str] = set()
    readable_by_gtin: dict[str, list[FdcRecord]] = defaultdict(list)

    with zipfile.ZipFile(zip_path) as zf:
        branded_member = _find_zip_member(zf, "branded_food.csv")
        food_member = _find_zip_member(zf, "food.csv")

        with zf.open(branded_member) as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8", errors="replace"))
            for row in reader:
                if (row.get("market_country") or "").strip() != "United States":
                    continue
                us_rows += 1

                pw = (row.get("package_weight") or "").strip()
                if not pw:
                    empty_pw += 1
                    is_readable = False
                else:
                    cached = parse_cache.get(pw)
                    if cached is None:
                        cached = len(parse_size_candidates(pw)) > 0
                        parse_cache[pw] = cached
                    is_readable = cached
                    if is_readable:
                        readable_pw += 1
                    else:
                        unparseable_pw += 1

                gtin = normalize_gtin(row.get("gtin_upc"))
                if not gtin:
                    continue
                us_rows_with_barcode += 1
                all_barcodes.add(gtin)
                if not is_readable:
                    continue

                fdc_raw = (row.get("fdc_id") or "").strip()
                if not fdc_raw.isdigit():
                    continue
                readable_by_gtin[gtin].append(
                    FdcRecord(
                        fdc_id=int(fdc_raw),
                        gtin_normalized=sys.intern(gtin),
                        brand_owner=sys.intern((row.get("brand_owner") or "").strip()),
                        brand_name=sys.intern((row.get("brand_name") or "").strip()),
                        branded_food_category=sys.intern(
                            (row.get("branded_food_category") or "").strip()
                        ),
                        package_weight=sys.intern(pw),
                        modified_date=sys.intern((row.get("modified_date") or "").strip()),
                        available_date=sys.intern((row.get("available_date") or "").strip()),
                        data_source=sys.intern((row.get("data_source") or "").strip()),
                    )
                )

        # Retain only barcodes with >= 2 readable records and fetch their food.csv metadata.
        multi_gtins: dict[str, list[FdcRecord]] = {
            gtin: recs for gtin, recs in readable_by_gtin.items() if len(recs) >= 2
        }
        readable_by_gtin.clear()

        needed_fdc_ids: set[int] = {
            rec.fdc_id for recs in multi_gtins.values() for rec in recs
        }
        food_meta: dict[int, tuple[str, str]] = {}

        with zf.open(food_member) as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8", errors="replace"))
            for row in reader:
                fdc_raw = (row.get("fdc_id") or "").strip()
                if not fdc_raw.isdigit():
                    continue
                fdc_id = int(fdc_raw)
                if fdc_id in needed_fdc_ids:
                    food_meta[fdc_id] = (
                        (row.get("description") or "").strip(),
                        sys.intern((row.get("publication_date") or "").strip()),
                    )

    enriched_records: list[FdcRecord] = []
    for recs in multi_gtins.values():
        for rec in recs:
            desc, pub_date = food_meta.get(rec.fdc_id, ("", ""))
            enriched_records.append(
                replace(rec, publication_date=pub_date, description=desc)
            )
    multi_gtins.clear()
    food_meta.clear()

    result = analyze_records(
        enriched_records,
        zip_filename=zip_path.name,
        zip_sha256=zip_sha256,
        release_date=release_date,
        us_rows_override=us_rows,
        empty_pw_override=empty_pw,
        unparseable_pw_override=unparseable_pw,
    )

    # Row and barcode counts describe the whole archive, not only the repeated barcodes.
    fixed_coverage = replace(
        result.coverage,
        us_rows=us_rows,
        us_rows_with_barcode=us_rows_with_barcode,
        empty_package_weight_rows=empty_pw,
        readable_package_weight_rows=readable_pw,
        unparseable_package_weight_rows=unparseable_pw,
        unique_barcodes=len(all_barcodes),
    )
    return FdcExtractionResult(
        coverage=fixed_coverage,
        primary_events=result.primary_events,
        primary_reversions_removed=result.primary_reversions_removed,
        sensitivities=result.sensitivities,
    )
