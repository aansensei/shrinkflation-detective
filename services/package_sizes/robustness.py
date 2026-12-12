"""Post hoc headline stress checks with brand-owner cluster uncertainty."""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from statistics import mean
from typing import Any

from services.package_sizes.events import PackageSizeEvent
from services.package_sizes.parser import parse_size_candidates
from services.package_sizes.rates import (
    DEFAULT_BOOTSTRAP_REPLICATES,
    DEFAULT_BOOTSTRAP_SEED,
    _percentile,
    brand_cluster_bootstrap_ci,
    brand_cluster_bootstrap_difference_ci,
    normalize_brand_cluster_key,
)


def looks_like_unit_relabel(event: PackageSizeEvent) -> bool:
    """Flag single imperial to metric declarations in the same dimension within 3 percent."""
    before = parse_size_candidates(event.package_weight_before)
    after = parse_size_candidates(event.package_weight_after)
    if len(before) != 1 or len(after) != 1:
        return False
    a, b = before[0], after[0]
    return (
        a.base_unit == b.base_unit
        and a.base_unit in ("g", "ml")
        and a.is_metric != b.is_metric
        and abs(b.value / a.value - 1) <= 0.03
    )


def _share(events: list[PackageSizeEvent], equal: bool = False) -> float | None:
    if not events:
        return None
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for event in events:
        row = counts[normalize_brand_cluster_key(event)]
        row[0] += event.direction == "reduction"
        row[1] += 1
    value = (
        mean(r / n for r, n in counts.values())
        if equal
        else (sum(r for r, _ in counts.values()) / len(events))
    )
    return 100 * value


def _equal_intervals(
    events: list[PackageSizeEvent],
    *,
    replicates: int,
    seed: int,
) -> tuple[list[float], list[float]]:
    # The empirical cluster universe includes all owners; each draw retains both LI periods.
    counts: dict[str, list[list[int]]] = defaultdict(lambda: [[0, 0] for _ in range(3)])
    for event in events:
        indices = [0]
        if event.data_source == "LI":
            if event.modified_year == 2021:
                indices.append(1)
            elif event.modified_year in (2022, 2023):
                indices.append(2)
        for index in indices:
            row = counts[normalize_brand_cluster_key(event)][index]
            row[0] += event.direction == "reduction"
            row[1] += 1
    clusters = list(counts.values())
    if len(clusters) < 2:
        return [], []
    rng = random.Random(seed)
    shares: list[float] = []
    differences: list[float] = []
    for _ in range(replicates):
        sample = rng.choices(clusters, k=len(clusters))
        means = [
            mean(row[i][0] / row[i][1] for row in sample if row[i][1])
            if any(row[i][1] for row in sample)
            else None
            for i in range(3)
        ]
        assert means[0] is not None
        shares.append(100 * means[0])
        if means[1] is not None and means[2] is not None:
            differences.append(100 * (means[2] - means[1]))
    return shares, differences


def summarize_robustness(
    events: list[PackageSizeEvent],
    *,
    equal_weight: bool = False,
    replicates: int = DEFAULT_BOOTSTRAP_REPLICATES,
    seed: int = DEFAULT_BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Estimate the overall share and within-LI difference for one retained set."""
    base = [e for e in events if e.data_source == "LI" and e.modified_year == 2021]
    later = [e for e in events if e.data_source == "LI" and e.modified_year in (2022, 2023)]
    share, base_share, later_share = (
        _share(group, equal_weight) for group in (events, base, later)
    )
    if equal_weight:
        draws, differences = _equal_intervals(events, replicates=replicates, seed=seed)

        def interval(values: list[float]) -> tuple[float | None, float | None]:
            if len(values) < 2:
                return None, None
            values.sort()
            return _percentile(values, 0.025), _percentile(values, 0.975)

        ci = interval(draws)
        diff_ci = interval(differences)
    else:
        ci = brand_cluster_bootstrap_ci(events, replicates=replicates, seed=seed)
        diff_ci = brand_cluster_bootstrap_difference_ci(
            base, later, replicates=replicates, seed=seed
        )

    def rounded(value: float | None) -> float | None:
        return round(value, 2) if value is not None else None

    return {
        "bootstrap_replicates": replicates,
        "seed": seed,
        "events": len(events),
        "brand_clusters": len({normalize_brand_cluster_key(e) for e in events}),
        "reductions": sum(e.direction == "reduction" for e in events),
        "enlargements": sum(e.direction == "enlargement" for e in events),
        "weighting": "equal_brand_owner" if equal_weight else "event",
        "reduction_share_pct": rounded(share),
        "ci_low": rounded(ci[0]),
        "ci_high": rounded(ci[1]),
        "label_insight": {
            "events_2021": len(base),
            "events_2022_2023": len(later),
            "share_2021_pct": rounded(base_share),
            "share_2022_2023_pct": rounded(later_share),
            "difference_points": rounded(later_share - base_share)
            if later_share is not None and base_share is not None
            else None,
            "ci_low": rounded(diff_ci[0]),
            "ci_high": rounded(diff_ci[1]),
        },
    }


def _interval_state(low: float | None, high: float | None, threshold: float) -> str:
    if low is None or high is None:
        return "unavailable"
    if low > threshold:
        return "above"
    if high < threshold:
        return "below"
    return "includes_threshold"


def is_borderline(row: dict[str, Any]) -> bool:
    """Identify interval endpoints close enough to affect a reported conclusion."""
    difference = row["label_insight"]
    return any(
        value is not None and abs(value - threshold) <= 3
        for values, threshold in (
            ([row["ci_low"], row["ci_high"]], 50),
            ([difference["ci_low"], difference["ci_high"]], 0),
        )
        for value in values
    )


def checked_summary(
    events: list[PackageSizeEvent],
    *,
    equal_weight: bool = False,
) -> dict[str, Any]:
    """Retain both seeds, and only label conclusions shared by their intervals."""
    first = summarize_robustness(events, equal_weight=equal_weight)
    second = summarize_robustness(
        events,
        equal_weight=equal_weight,
        seed=DEFAULT_BOOTSTRAP_SEED + 1,
    )
    share_states = [_interval_state(row["ci_low"], row["ci_high"], 50) for row in (first, second)]
    differences = [row["label_insight"] for row in (first, second)]
    difference_states = [_interval_state(row["ci_low"], row["ci_high"], 0) for row in differences]
    first["share_conclusion"] = share_states[0] if len(set(share_states)) == 1 else "seed_sensitive"
    first["label_insight"]["conclusion"] = (
        difference_states[0] if len(set(difference_states)) == 1 else "seed_sensitive"
    )
    first["second_seed"] = {
        "seed": second["seed"],
        "bootstrap_replicates": second["bootstrap_replicates"],
        "ci_low": second["ci_low"],
        "ci_high": second["ci_high"],
        "label_insight_ci_low": differences[1]["ci_low"],
        "label_insight_ci_high": differences[1]["ci_high"],
    }
    return first


def compute_robustness(events: list[PackageSizeEvent]) -> dict[str, Any]:
    """Compute requested post hoc variants without altering the site's sensitivity list."""
    counts = Counter(normalize_brand_cluster_key(e) for e in events)
    ranked = sorted(counts, key=lambda key: (-counts[key], key))
    variants = []
    for number in (1, 5, 10):
        removed = ranked[:number]
        variants.append(
            {
                "name": f"without_largest_{number}",
                "removed_brands": removed,
                **checked_summary(
                    [e for e in events if normalize_brand_cluster_key(e) not in removed]
                ),
            }
        )
    variants.append(
        {
            "name": "equal_brand_owner",
            **checked_summary(
                events,
                equal_weight=True,
            ),
        }
    )
    exclusions = {
        "without_unit_relabels": [e for e in events if looks_like_unit_relabel(e)],
        "without_cross_provider": [e for e in events if e.data_source_before != e.data_source],
    }
    for name, excluded in exclusions.items():
        ids = {e.event_id for e in excluded}
        variants.append(
            {
                "name": name,
                "excluded_event_ids": sorted(ids),
                **checked_summary([e for e in events if e.event_id not in ids]),
            }
        )
    leave_one_out = []
    for brand in ranked:
        retained = [e for e in events if normalize_brand_cluster_key(e) != brand]
        summary = summarize_robustness(retained, replicates=400)
        if is_borderline(summary):
            summary = checked_summary(retained)
        leave_one_out.append({"removed_brand": brand, **summary})
    # The two extrema are quoted in the findings, so they also use full published intervals.
    if leave_one_out:
        extremes = {
            function(leave_one_out, key=lambda row: row["reduction_share_pct"])["removed_brand"]
            for function in (min, max)
        }
        for i, row in enumerate(leave_one_out):
            if row["removed_brand"] in extremes and "second_seed" not in row:
                retained = [
                    e for e in events if normalize_brand_cluster_key(e) != row["removed_brand"]
                ]
                leave_one_out[i] = {
                    "removed_brand": row["removed_brand"],
                    **checked_summary(retained),
                }
    return {
        "status": "post_hoc",
        "bootstrap_replicates": DEFAULT_BOOTSTRAP_REPLICATES,
        "leave_one_out_initial_replicates": 400,
        "seed": DEFAULT_BOOTSTRAP_SEED,
        "baseline": checked_summary(events),
        "largest_brands": [{"brand": b, "events": counts[b]} for b in ranked[:10]],
        "variants": variants,
        "leave_one_out": leave_one_out,
        "leave_one_out_min": min(leave_one_out, key=lambda row: row["reduction_share_pct"])
        if leave_one_out
        else None,
        "leave_one_out_max": max(leave_one_out, key=lambda row: row["reduction_share_pct"])
        if leave_one_out
        else None,
    }
