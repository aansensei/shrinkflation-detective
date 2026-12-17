"""Synthetic primary events test bin boundaries and direction counts."""

from dataclasses import replace

import pytest

from services.package_sizes.events import FdcRecord, analyze_records
from services.package_sizes.study import build_change_distribution


def test_change_distribution_counts_all_events_and_boundary_values() -> None:
    records = [
        FdcRecord(1, "1", "Fictional", "", "Snack", "100 g", "2020-01-01", ""),
        FdcRecord(2, "1", "Fictional", "", "Snack", "95 g", "2022-01-01", ""),
    ]
    base = analyze_records(records).primary_events[0]
    changes = [-0.25, -0.20, -0.05, -0.02, 0.02, 0.05, 0.20, 0.25]
    events = [replace(base, pct_change=value,
                      direction="reduction" if value < 0 else "enlargement") for value in changes]
    result = build_change_distribution(events)
    assert result["bin_edges"] == list(range(-25, 26, 5))
    assert result["counts"] == [1, 1, 0, 0, 2, 1, 1, 0, 0, 2]
    assert sum(result["counts"]) == len(events)
    with pytest.raises(ValueError, match="outside the retained"):
        build_change_distribution([replace(base, pct_change=0.30)])
