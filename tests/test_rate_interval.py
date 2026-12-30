"""Synthetic tests for the paired brand owner rate bootstrap."""

from dataclasses import replace

import pytest

from services.package_sizes.events import FdcRecord, analyze_records
from services.package_sizes.rate_interval import (
    ClusterCounts,
    aggregate_rate_clusters,
    bootstrap_rate_contrast,
    largest_owners,
)


def test_denominators_include_nonchanges_revisions_and_owner_fallback() -> None:
    def rec(i: int, gtin: str, owner: str, year: int, weight: str) -> FdcRecord:
        return FdcRecord(i, gtin, owner, "", "", weight, f"{year}-01-01", "")

    records = [
        rec(1, "1", " A ", 2020, "100 g"),
        rec(2, "1", "", 2021, "90 g"),
        replace(rec(2, "1", "", 2021, "90 g"), fdc_id=3),
        rec(4, "1", "B", 2023, "80 g"),
        rec(5, "2", "B", 2020, "100 g"),
        rec(6, "2", "B", 2021, "100 g"),
        rec(7, "2", "B", 2023, "100 g"),
        rec(8, "3", "", 2020, "100 g"),
        rec(9, "3", "", 2021, "200 ml"),
        rec(10, "3", "", 2023, "200 ml"),
    ]
    result = analyze_records(records)
    assert aggregate_rate_clusters(records, result.primary_events) == {
        "A": ClusterCounts(1, 1, 0, 0),
        "B": ClusterCounts(0, 1, 1, 2),
        "__missing__:3": ClusterCounts(0, 0, 0, 1),
    }
    assert largest_owners(result.primary_events) == ["A", "B"]


def test_joint_bootstrap_resamples_denominators_and_preserves_zero_difference() -> None:
    clusters = [ClusterCounts(1, 10, 2, 20), ClusterCounts(3, 50, 6, 100)]
    result = bootstrap_rate_contrast(clusters, replicates=100, seed=42)
    assert result.counts == ClusterCounts(4, 60, 8, 120)
    assert result.difference == pytest.approx(0)
    assert result.ratio == pytest.approx(1)
    assert result.difference_ci == pytest.approx((0, 0))
    assert result.ratio_ci == pytest.approx((1, 1))
    assert result.zero_baseline_draws == result.missing_denominator_draws == 0


def test_zero_baseline_keeps_difference_but_omits_undefined_ratio() -> None:
    result = bootstrap_rate_contrast(
        [ClusterCounts(0, 10, 1, 10), ClusterCounts(1, 10, 1, 10)],
        replicates=100,
        seed=42,
    )
    assert result.difference == pytest.approx(50)
    assert result.ratio == pytest.approx(2)
    assert 0 < result.zero_baseline_draws < 100
    assert result.missing_denominator_draws == 0
    assert result.difference_ci == pytest.approx((0, 100))
    assert result.ratio_ci == pytest.approx((1, 2))


def test_missing_year_denominator_omits_both_statistics() -> None:
    result = bootstrap_rate_contrast(
        [ClusterCounts(1, 10, 0, 0), ClusterCounts(0, 0, 2, 10)],
        replicates=100,
        seed=42,
    )
    assert 0 < result.missing_denominator_draws < 100
    assert result.zero_baseline_draws == 0
    assert result.difference_ci == pytest.approx((100, 100))
    assert result.ratio_ci == pytest.approx((2, 2))
