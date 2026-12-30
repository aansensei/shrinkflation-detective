"""Post hoc rate contrast with whole brand clusters and their pair denominators."""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from dataclasses import dataclass

from services.package_sizes.events import (
    FdcRecord,
    PackageSizeEvent,
    extract_iso_year,
    latest_revision_per_date,
)
from services.package_sizes.parser import compare_package_sizes
from services.package_sizes.rates import (
    DEFAULT_BOOTSTRAP_REPLICATES,
    DEFAULT_BOOTSTRAP_SEED,
    _percentile,
    normalize_brand_cluster_key,
)


@dataclass(frozen=True)
class ClusterCounts:
    """Reduction and comparable pair counts for 2021 and 2023."""

    base_reductions: int
    base_pairs: int
    later_reductions: int
    later_pairs: int


@dataclass(frozen=True)
class RateContrast:
    """Point estimates, percentile intervals and counts of undefined draws."""

    counts: ClusterCounts
    difference: float
    ratio: float | None
    difference_ci: tuple[float, float] | None
    ratio_ci: tuple[float, float] | None
    missing_denominator_draws: int
    zero_baseline_draws: int


def aggregate_rate_clusters(
    records: list[FdcRecord], primary: list[PackageSizeEvent]
) -> dict[str, ClusterCounts]:
    """Assign each comparable dated pair and surviving reduction to the same owner rule.

    Input records are the readable repeated barcode records from the published extraction.
    Both years retain owners with no reductions, including missing owner barcode clusters.
    """
    by_gtin: dict[str, list[FdcRecord]] = defaultdict(list)
    for record in records:
        by_gtin[record.gtin_normalized].append(record)
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    comparable: dict[tuple[str, str], bool] = {}
    offsets = {2021: 0, 2023: 2}
    for gtin, group in by_gtin.items():
        ordered = latest_revision_per_date(group)
        for before, after in zip(ordered, ordered[1:], strict=False):
            offset = offsets.get(extract_iso_year(after.modified_date) or 0)
            if offset is None:
                continue
            key = (before.package_weight, after.package_weight)
            if key not in comparable:
                comparable[key] = compare_package_sizes(
                    *key, min_change_pct=0.02, max_change_pct=None
                ).comparable
            if not comparable[key]:
                continue
            owner = " ".join((after.brand_owner or before.brand_owner).split()).upper()
            counts[owner or f"__missing__:{gtin}"][offset + 1] += 1
    for event in primary:
        offset = offsets.get(event.modified_year or 0)
        if offset is not None and event.direction == "reduction":
            counts[normalize_brand_cluster_key(event)][offset] += 1
    result = {owner: ClusterCounts(*row) for owner, row in counts.items()}
    if any(
        row.base_reductions > row.base_pairs or row.later_reductions > row.later_pairs
        for row in result.values()
    ):
        raise ValueError("Reduction count exceeds comparable pairs in an owner cluster")
    return result


def largest_owners(primary: list[PackageSizeEvent]) -> list[str]:
    """Use the published robustness ranking by all primary changes, with name ties."""
    counts = Counter(normalize_brand_cluster_key(event) for event in primary)
    return sorted(counts, key=lambda key: (-counts[key], key))


def bootstrap_rate_contrast(
    clusters: list[ClusterCounts],
    *,
    replicates: int = DEFAULT_BOOTSTRAP_REPLICATES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
) -> RateContrast:
    """Resample owners jointly across years; omit undefined ratios, not valid differences."""

    def total(rows: list[ClusterCounts]) -> ClusterCounts:
        return ClusterCounts(
            sum(r.base_reductions for r in rows),
            sum(r.base_pairs for r in rows),
            sum(r.later_reductions for r in rows),
            sum(r.later_pairs for r in rows),
        )

    counts = total(clusters)
    if not counts.base_pairs or not counts.later_pairs:
        raise ValueError("Both years need comparable pairs")
    base = counts.base_reductions / counts.base_pairs
    later = counts.later_reductions / counts.later_pairs
    rng = random.Random(seed)
    differences: list[float] = []
    ratios: list[float] = []
    missing_denominators = zero_baseline = 0
    for _ in range(replicates):
        sample = total(rng.choices(clusters, k=len(clusters)))
        if not sample.base_pairs or not sample.later_pairs:
            missing_denominators += 1
            continue
        base_draw = sample.base_reductions / sample.base_pairs
        later_draw = sample.later_reductions / sample.later_pairs
        differences.append(1000 * (later_draw - base_draw))
        if base_draw:
            ratios.append(later_draw / base_draw)
        else:
            zero_baseline += 1

    def interval(values: list[float]) -> tuple[float, float] | None:
        if len(values) < 2:
            return None
        values.sort()
        return _percentile(values, 0.025), _percentile(values, 0.975)

    return RateContrast(
        counts=counts,
        difference=1000 * (later - base),
        ratio=later / base if base else None,
        difference_ci=interval(differences),
        ratio_ci=interval(ratios),
        missing_denominator_draws=missing_denominators,
        zero_baseline_draws=zero_baseline,
    )
