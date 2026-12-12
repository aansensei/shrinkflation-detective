"""Stratified owner verification sheet generator for USDA FDC package size events."""

from __future__ import annotations

import csv
import random
from collections import Counter, defaultdict
from pathlib import Path

from services.package_sizes.events import PackageSizeEvent

FDC_NUTRIENT_URL_TEMPLATE = "https://fdc.nal.usda.gov/fdc-app.html#/food-details/{fdc_id}/nutrients"

VERIFICATION_COLUMNS: tuple[str, ...] = (
    "stratum",
    "event_id",
    "gtin_normalized",
    "brand_owner",
    "brand_name",
    "description_before",
    "description_after",
    "category",
    "fdc_id_before",
    "fdc_url_before",
    "fdc_id_after",
    "fdc_url_after",
    "modified_date_before",
    "modified_date_after",
    "package_weight_before",
    "package_weight_after",
    "parsed_before",
    "parsed_after",
    "unit",
    "change_pct",
    "direction",
    "data_source",
    "owner_verdict",
    "owner_notes",
)


def _period_bucket(year: int | None) -> str:
    if year is None:
        return "undated"
    if year <= 2021:
        return "2021_or_earlier"
    if year <= 2023:
        return "2022_2023"
    return "2024_plus"


def verification_strata(events: list[PackageSizeEvent]) -> dict[str, list[PackageSizeEvent]]:
    """Use the original top-five category and period definition for sampling and scoring."""
    cat_counts = Counter(ev.category for ev in events)
    top_categories = {cat for cat, _ in cat_counts.most_common(5)}
    strata: dict[str, list[PackageSizeEvent]] = defaultdict(list)
    for ev in sorted(events, key=lambda e: e.event_id):
        period = _period_bucket(ev.modified_year)
        cat_tier = "top5_cat" if ev.category in top_categories else "other_cat"
        strata[f"{period}|{cat_tier}|{ev.direction}"].append(ev)
    return dict(strata)


def build_verification_sample(
    events: list[PackageSizeEvent],
    *,
    sample_size: int = 60,
    seed: int = 42,
) -> list[tuple[str, PackageSizeEvent]]:
    """Draw a deterministic stratified sample across period, category tier, and direction."""
    if not events or sample_size <= 0:
        return []

    strata = verification_strata(events)

    target_n = min(sample_size, len(events))
    rng = random.Random(seed)
    for bucket in strata.values():
        rng.shuffle(bucket)

    # Guarantee at least 1 event from each populated stratum when target_n allows,
    # then allocate remaining slots evenly across non-exhausted strata.
    selected: list[tuple[str, PackageSizeEvent]] = []
    cursors: dict[str, int] = {k: 0 for k in sorted(strata)}
    stratum_keys = sorted(strata)

    # First pass: prioritize covering every stratum with 1 item (rare strata first).
    for key in sorted(stratum_keys, key=lambda k: (len(strata[k]), k)):
        if len(selected) >= target_n:
            break
        selected.append((key, strata[key][0]))
        cursors[key] = 1

    # Round-robin across strata balanced by proportional weights until target_n reached.
    while len(selected) < target_n:
        progressed = False
        # Order strata by largest remaining ratio of available vs already picked.
        candidates = [k for k in stratum_keys if cursors[k] < len(strata[k])]
        if not candidates:
            break
        candidates.sort(key=lambda k: (cursors[k] / len(strata[k]), k))
        for key in candidates:
            if len(selected) >= target_n:
                break
            idx = cursors[key]
            if idx < len(strata[key]):
                selected.append((key, strata[key][idx]))
                cursors[key] = idx + 1
                progressed = True
        if not progressed:
            break

    selected.sort(key=lambda pair: (pair[0], pair[1].modified_date_after, pair[1].event_id))
    return selected


def write_verification_csv(
    events: list[PackageSizeEvent],
    output_path: Path,
    *,
    sample_size: int = 60,
    seed: int = 42,
) -> list[tuple[str, PackageSizeEvent]]:
    """Write stratified verification sample CSV with strictly empty owner verdict columns.

    A sheet that already holds owner verdicts or notes is never overwritten.
    """
    if output_path.exists():
        with output_path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if (row.get("owner_verdict") or "").strip() or (
                    row.get("owner_notes") or ""
                ).strip():
                    raise FileExistsError(
                        f"{output_path} holds owner verdicts; move it before regenerating"
                    )
    sampled = build_verification_sample(events, sample_size=sample_size, seed=seed)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(VERIFICATION_COLUMNS))
        writer.writeheader()
        for stratum, ev in sampled:
            writer.writerow(
                {
                    "stratum": stratum,
                    "event_id": ev.event_id,
                    "gtin_normalized": ev.gtin_normalized,
                    "brand_owner": ev.brand_owner,
                    "brand_name": ev.brand_name,
                    "description_before": ev.description_before,
                    "description_after": ev.description_after,
                    "category": ev.category,
                    "fdc_id_before": ev.fdc_id_before,
                    "fdc_url_before": FDC_NUTRIENT_URL_TEMPLATE.format(fdc_id=ev.fdc_id_before),
                    "fdc_id_after": ev.fdc_id_after,
                    "fdc_url_after": FDC_NUTRIENT_URL_TEMPLATE.format(fdc_id=ev.fdc_id_after),
                    "modified_date_before": ev.modified_date_before,
                    "modified_date_after": ev.modified_date_after,
                    "package_weight_before": ev.package_weight_before,
                    "package_weight_after": ev.package_weight_after,
                    "parsed_before": f"{ev.before_value:.4f}",
                    "parsed_after": f"{ev.after_value:.4f}",
                    "unit": ev.base_unit,
                    "change_pct": f"{ev.pct_change * 100.0:.2f}",
                    "direction": ev.direction,
                    "data_source": ev.data_source,
                    "owner_verdict": "",
                    "owner_notes": "",
                }
            )
    return sampled
