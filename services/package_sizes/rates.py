"""Yearly and category package size change rates, bootstrap CIs, and deduplication."""

from __future__ import annotations

import math
import random
import statistics
from collections import defaultdict
from dataclasses import dataclass

from services.package_sizes.events import (
    DatasetCoverage,
    FdcExtractionResult,
    PackageSizeEvent,
)

MIN_TOTAL_CHANGES = 15
MIN_UPDATED_PAIRS = 500
THIN_YEAR_START = 2024
DEFAULT_BOOTSTRAP_REPLICATES = 10_000
DEFAULT_BOOTSTRAP_SEED = 42
PERIODS: tuple[tuple[str, tuple[int, ...]], ...] = (
    ("2021", (2021,)),
    ("2022-2023", (2022, 2023)),
    ("2024-2025", (2024, 2025)),
)
# FDC `data_source` codes: Label Insight and the Global Data Synchronisation Network.
PROVIDERS = ("LI", "GDSN")


@dataclass(frozen=True)
class YearlyRateRow:
    """Package size change counts, rates, and bootstrap CIs for one calendar year."""

    year: int
    updated_pairs: int
    reductions: int
    enlargements: int
    total_changes: int
    reductions_per_1000_pairs: float | None
    reduction_share_pct: float | None
    ci_low: float | None
    ci_high: float | None
    median_reduction_pct: float | None
    median_enlargement_pct: float | None
    is_suppressed: bool
    is_thin: bool


@dataclass(frozen=True)
class PooledPeriodRow:
    """Pooled multi-year reduction share and brand-clustered 95% CI."""

    label: str
    years: tuple[int, ...]
    updated_pairs: int
    reductions: int
    enlargements: int
    reduction_share_pct: float | None
    ci_low: float | None
    ci_high: float | None
    median_reduction_pct: float | None


@dataclass(frozen=True)
class CategoryRateRow:
    """Package size change counts, rates, and bootstrap CIs for one food category."""

    category: str
    updated_pairs: int
    reductions: int
    enlargements: int
    total_changes: int
    reductions_per_1000_pairs: float | None
    reduction_share_pct: float | None
    ci_low: float | None
    ci_high: float | None
    median_reduction_pct: float | None
    median_enlargement_pct: float | None


@dataclass(frozen=True)
class SensitivitySummary:
    """Aggregate metrics for one sensitivity band or deduplication variant."""

    name: str
    total_events: int
    reductions: int
    enlargements: int
    reduction_share_pct: float | None
    ci_low: float | None
    ci_high: float | None
    median_reduction_pct: float | None
    median_enlargement_pct: float | None
    reversions_removed: int
    share_2022_2023_pct: float | None


@dataclass(frozen=True)
class ProviderPeriodRow:
    """One data provider's changes in one period, so providers are never pooled unseen."""

    source: str
    label: str
    updated_pairs: int
    reductions: int
    enlargements: int
    reductions_per_1000_pairs: float | None
    reduction_share_pct: float | None
    ci_low: float | None
    ci_high: float | None
    is_suppressed: bool


@dataclass(frozen=True)
class ProviderRise:
    """Change in reduction share between two periods inside a single provider."""

    source: str
    from_label: str
    to_label: str
    points: float
    ci_low: float
    ci_high: float


@dataclass(frozen=True)
class StudyRateSummary:
    """Complete aggregated rates, CIs, suppressed counts, and sensitivities."""

    total_reductions: int
    total_enlargements: int
    overall_reduction_share_pct: float | None
    overall_ci_low: float | None
    overall_ci_high: float | None
    overall_median_reduction_pct: float | None
    overall_median_enlargement_pct: float | None
    yearly: list[YearlyRateRow]
    pooled_periods: list[PooledPeriodRow]
    categories: list[CategoryRateRow]
    suppressed_category_count: int
    deduplicated_events: list[PackageSizeEvent]
    deduplicated_summary: SensitivitySummary
    sensitivities: list[SensitivitySummary]
    providers: list[ProviderPeriodRow]
    provider_rise: ProviderRise | None
    cross_source_events: int


def normalize_brand_cluster_key(event: PackageSizeEvent) -> str:
    """Canonicalize `brand_owner` into a cluster key for bootstrap resampling."""
    cleaned = " ".join(event.brand_owner.split()).upper()
    if cleaned:
        return cleaned
    return f"__missing__:{event.gtin_normalized}"


def _percentile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        raise ValueError("Cannot take percentile of empty list")
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = q * (len(sorted_values) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_values[lo]
    weight = pos - lo
    return sorted_values[lo] * (1.0 - weight) + sorted_values[hi] * weight


def brand_cluster_bootstrap_ci(
    events: list[PackageSizeEvent],
    *,
    replicates: int = DEFAULT_BOOTSTRAP_REPLICATES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
) -> tuple[float | None, float | None]:
    """Compute 95% percentile bootstrap CI for `reduction_share_pct` by `brand_owner`."""
    if not events:
        return None, None

    cluster_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for ev in events:
        key = normalize_brand_cluster_key(ev)
        if ev.direction == "reduction":
            cluster_counts[key][0] += 1
        else:
            cluster_counts[key][1] += 1

    clusters = list(cluster_counts.values())
    n_clusters = len(clusters)
    if n_clusters < 2:
        return None, None

    rng = random.Random(seed)
    shares: list[float] = []
    for _ in range(replicates):
        sampled = rng.choices(clusters, k=n_clusters)
        red = sum(pair[0] for pair in sampled)
        enl = sum(pair[1] for pair in sampled)
        total = red + enl
        if total > 0:
            shares.append(100.0 * red / total)

    if len(shares) < 2:
        return None, None
    shares.sort()
    return round(_percentile(shares, 0.025), 2), round(_percentile(shares, 0.975), 2)


def brand_cluster_bootstrap_difference_ci(
    base: list[PackageSizeEvent],
    later: list[PackageSizeEvent],
    *,
    replicates: int = DEFAULT_BOOTSTRAP_REPLICATES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
) -> tuple[float | None, float | None]:
    """95% interval for the later share minus the base share, resampling whole brands.

    A brand keeps its events from both periods in every draw.
    """
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for offset, events in ((0, base), (2, later)):
        for ev in events:
            row = counts[normalize_brand_cluster_key(ev)]
            row[offset] += ev.direction == "reduction"
            row[offset + 1] += 1
    clusters = list(counts.values())
    if len(clusters) < 2:
        return None, None
    rng = random.Random(seed)
    differences: list[float] = []
    for _ in range(replicates):
        sampled = rng.choices(clusters, k=len(clusters))
        base_red, base_total, later_red, later_total = map(sum, zip(*sampled, strict=True))
        if base_total and later_total:
            differences.append(100.0 * (later_red / later_total - base_red / base_total))
    if len(differences) < 2:
        return None, None
    differences.sort()
    return (
        round(_percentile(differences, 0.025), 2),
        round(_percentile(differences, 0.975), 2),
    )


def _provider_rows(
    events: list[PackageSizeEvent],
    pairs_by_source_year: dict[tuple[str, int], int],
    *,
    min_total_changes: int,
    replicates: int,
    seed: int,
) -> list[ProviderPeriodRow]:
    rows: list[ProviderPeriodRow] = []
    for source in PROVIDERS:
        for label, years in PERIODS:
            chosen = [
                ev for ev in events if ev.data_source == source and ev.modified_year in years
            ]
            pairs = sum(pairs_by_source_year.get((source, year), 0) for year in years)
            if not pairs and not chosen:
                continue
            red, enl, per_1000, share, ci_low, ci_high, _, _ = _compute_group_metrics(
                chosen, pairs, replicates=replicates, seed=seed
            )
            rows.append(
                ProviderPeriodRow(
                    source=source,
                    label=label,
                    updated_pairs=pairs,
                    reductions=red,
                    enlargements=enl,
                    reductions_per_1000_pairs=per_1000,
                    reduction_share_pct=share,
                    ci_low=ci_low,
                    ci_high=ci_high,
                    is_suppressed=red + enl < min_total_changes,
                )
            )
    return rows


def _provider_rise(
    events: list[PackageSizeEvent],
    rows: list[ProviderPeriodRow],
    *,
    replicates: int,
    seed: int,
) -> ProviderRise | None:
    """The rise is reported only for the provider that covers both periods with enough changes."""
    usable = {(row.source, row.label): row for row in rows if not row.is_suppressed}
    base_label, base_years = PERIODS[0]
    later_label, later_years = PERIODS[1]
    for source in PROVIDERS:
        base_row = usable.get((source, base_label))
        later_row = usable.get((source, later_label))
        if base_row is None or later_row is None:
            continue
        low, high = brand_cluster_bootstrap_difference_ci(
            [e for e in events if e.data_source == source and e.modified_year in base_years],
            [e for e in events if e.data_source == source and e.modified_year in later_years],
            replicates=replicates,
            seed=seed,
        )
        if low is None or high is None:
            continue
        assert base_row.reduction_share_pct is not None
        assert later_row.reduction_share_pct is not None
        return ProviderRise(
            source=source,
            from_label=base_label,
            to_label=later_label,
            points=round(later_row.reduction_share_pct - base_row.reduction_share_pct, 2),
            ci_low=low,
            ci_high=high,
        )
    return None


def deduplicate_brand_size_events(events: list[PackageSizeEvent]) -> list[PackageSizeEvent]:
    """Collapse flavor/pack variants sharing `(brand_owner, before, after, unit, direction)`."""
    seen: set[tuple[str, float, float, str, str]] = set()
    kept: list[PackageSizeEvent] = []
    for ev in sorted(events, key=lambda e: (e.modified_date_after, e.event_id)):
        brand_key = normalize_brand_cluster_key(ev)
        dedup_key = (
            brand_key,
            round(ev.before_value, 2),
            round(ev.after_value, 2),
            ev.base_unit,
            ev.direction,
        )
        if dedup_key not in seen:
            seen.add(dedup_key)
            kept.append(ev)
    return kept


def _compute_group_metrics(
    events: list[PackageSizeEvent],
    updated_pairs: int,
    *,
    replicates: int,
    seed: int,
) -> tuple[
    int,
    int,
    float | None,
    float | None,
    float | None,
    float | None,
    float | None,
    float | None,
]:
    red_pcts = [ev.abs_change_pct * 100.0 for ev in events if ev.direction == "reduction"]
    enl_pcts = [ev.abs_change_pct * 100.0 for ev in events if ev.direction == "enlargement"]
    reductions = len(red_pcts)
    enlargements = len(enl_pcts)
    total = reductions + enlargements

    per_1000 = round(1000.0 * reductions / updated_pairs, 2) if updated_pairs > 0 else None
    share = round(100.0 * reductions / total, 2) if total > 0 else None
    ci_low, ci_high = brand_cluster_bootstrap_ci(events, replicates=replicates, seed=seed)
    med_red = round(statistics.median(red_pcts), 2) if red_pcts else None
    med_enl = round(statistics.median(enl_pcts), 2) if enl_pcts else None
    return reductions, enlargements, per_1000, share, ci_low, ci_high, med_red, med_enl


def _summarize_sensitivity(
    name: str,
    events: list[PackageSizeEvent],
    reversions_removed: int,
    *,
    replicates: int,
    seed: int,
) -> SensitivitySummary:
    red_pcts = [ev.abs_change_pct * 100.0 for ev in events if ev.direction == "reduction"]
    enl_pcts = [ev.abs_change_pct * 100.0 for ev in events if ev.direction == "enlargement"]
    reductions = len(red_pcts)
    enlargements = len(enl_pcts)
    total = reductions + enlargements
    share = round(100.0 * reductions / total, 2) if total > 0 else None
    ci_low, ci_high = brand_cluster_bootstrap_ci(events, replicates=replicates, seed=seed)
    med_red = round(statistics.median(red_pcts), 2) if red_pcts else None
    med_enl = round(statistics.median(enl_pcts), 2) if enl_pcts else None

    ev_22_23 = [ev for ev in events if ev.modified_year in (2022, 2023)]
    r_22_23 = sum(1 for ev in ev_22_23 if ev.direction == "reduction")
    share_22_23 = round(100.0 * r_22_23 / len(ev_22_23), 2) if ev_22_23 else None

    return SensitivitySummary(
        name=name,
        total_events=total,
        reductions=reductions,
        enlargements=enlargements,
        reduction_share_pct=share,
        ci_low=ci_low,
        ci_high=ci_high,
        median_reduction_pct=med_red,
        median_enlargement_pct=med_enl,
        reversions_removed=reversions_removed,
        share_2022_2023_pct=share_22_23,
    )


def compute_study_rates(
    result: FdcExtractionResult,
    *,
    min_total_changes: int = MIN_TOTAL_CHANGES,
    min_updated_pairs: int = MIN_UPDATED_PAIRS,
    thin_year_start: int = THIN_YEAR_START,
    replicates: int = DEFAULT_BOOTSTRAP_REPLICATES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
) -> StudyRateSummary:
    """Compute yearly, pooled-period, category, and sensitivity rate tables."""
    cov: DatasetCoverage = result.coverage
    primary = result.primary_events

    events_by_year: dict[int, list[PackageSizeEvent]] = defaultdict(list)
    events_by_cat: dict[str, list[PackageSizeEvent]] = defaultdict(list)
    for ev in primary:
        if ev.modified_year is not None:
            events_by_year[ev.modified_year].append(ev)
        events_by_cat[ev.category].append(ev)

    all_years = sorted(set(cov.updated_pairs_by_year) | set(events_by_year))
    yearly_rows: list[YearlyRateRow] = []
    for yr in all_years:
        pairs = cov.updated_pairs_by_year.get(yr, 0)
        yr_events = events_by_year.get(yr, [])
        red, enl, per_1000, share, ci_low, ci_high, med_red, med_enl = _compute_group_metrics(
            yr_events, pairs, replicates=replicates, seed=seed
        )
        total_ch = red + enl
        is_suppressed = (total_ch < min_total_changes) or (pairs < min_updated_pairs)
        is_thin = (yr >= thin_year_start) or is_suppressed
        yearly_rows.append(
            YearlyRateRow(
                year=yr,
                updated_pairs=pairs,
                reductions=red,
                enlargements=enl,
                total_changes=total_ch,
                reductions_per_1000_pairs=per_1000,
                reduction_share_pct=share,
                ci_low=ci_low,
                ci_high=ci_high,
                median_reduction_pct=med_red,
                median_enlargement_pct=med_enl,
                is_suppressed=is_suppressed,
                is_thin=is_thin,
            )
        )

    pooled_rows: list[PooledPeriodRow] = []
    for label, years_tuple in PERIODS:
        p_events = [ev for ev in primary if ev.modified_year in years_tuple]
        p_pairs = sum(cov.updated_pairs_by_year.get(y, 0) for y in years_tuple)
        red, enl, _, share, ci_low, ci_high, med_red, _ = _compute_group_metrics(
            p_events, p_pairs, replicates=replicates, seed=seed
        )
        pooled_rows.append(
            PooledPeriodRow(
                label=label,
                years=years_tuple,
                updated_pairs=p_pairs,
                reductions=red,
                enlargements=enl,
                reduction_share_pct=share,
                ci_low=ci_low,
                ci_high=ci_high,
                median_reduction_pct=med_red,
            )
        )

    all_cats = set(cov.updated_pairs_by_category) | set(events_by_cat)
    eligible_cats: list[CategoryRateRow] = []
    suppressed_cat_count = 0
    for cat in sorted(all_cats):
        pairs = cov.updated_pairs_by_category.get(cat, 0)
        cat_events = events_by_cat.get(cat, [])
        total_ch = len(cat_events)
        if total_ch < min_total_changes or pairs < min_updated_pairs:
            suppressed_cat_count += 1
            continue
        red, enl, per_1000, share, ci_low, ci_high, med_red, med_enl = _compute_group_metrics(
            cat_events, pairs, replicates=replicates, seed=seed
        )
        eligible_cats.append(
            CategoryRateRow(
                category=cat,
                updated_pairs=pairs,
                reductions=red,
                enlargements=enl,
                total_changes=total_ch,
                reductions_per_1000_pairs=per_1000,
                reduction_share_pct=share,
                ci_low=ci_low,
                ci_high=ci_high,
                median_reduction_pct=med_red,
                median_enlargement_pct=med_enl,
            )
        )
    eligible_cats.sort(
        key=lambda r: (
            -(r.reductions_per_1000_pairs or 0.0),
            -r.reductions,
            r.category,
        )
    )

    (
        overall_red,
        overall_enl,
        _,
        overall_share,
        overall_ci_lo,
        overall_ci_hi,
        overall_med_red,
        overall_med_enl,
    ) = _compute_group_metrics(
        primary,
        cov.updated_pairs_total,
        replicates=replicates,
        seed=seed,
    )

    dedup_events = deduplicate_brand_size_events(primary)
    dedup_summary = _summarize_sensitivity(
        "brand_size_deduplicated",
        dedup_events,
        result.primary_reversions_removed,
        replicates=replicates,
        seed=seed,
    )

    sens_list = [
        _summarize_sensitivity(
            band.name,
            band.events,
            band.reversions_removed,
            replicates=replicates,
            seed=seed,
        )
        for band in result.sensitivities.values()
    ]

    providers = _provider_rows(
        primary,
        cov.updated_pairs_by_source_year,
        min_total_changes=min_total_changes,
        replicates=replicates,
        seed=seed,
    )

    return StudyRateSummary(
        providers=providers,
        provider_rise=_provider_rise(primary, providers, replicates=replicates, seed=seed),
        cross_source_events=sum(
            1 for ev in primary if ev.data_source_before != ev.data_source
        ),
        total_reductions=overall_red,
        total_enlargements=overall_enl,
        overall_reduction_share_pct=overall_share,
        overall_ci_low=overall_ci_lo,
        overall_ci_high=overall_ci_hi,
        overall_median_reduction_pct=overall_med_red,
        overall_median_enlargement_pct=overall_med_enl,
        yearly=yearly_rows,
        pooled_periods=pooled_rows,
        categories=eligible_cats,
        suppressed_category_count=suppressed_cat_count,
        deduplicated_events=dedup_events,
        deduplicated_summary=dedup_summary,
        sensitivities=sens_list,
    )
