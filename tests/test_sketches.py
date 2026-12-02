"""Property checks for sketch bounds, merges, expiry and repricing semantics."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from services.streaming.processor import repricing_counts
from services.streaming.sketches import CountMinSketch, WindowedCounter
from services.streaming.spark_jobs import update_count_min_sketch_repricing

NOW = datetime(2026, 12, 2, tzinfo=UTC)


@given(st.lists(st.integers(0, 100), max_size=300))
@settings(max_examples=50)
def test_sketch_never_underestimates_and_merges_match(items: list[int]) -> None:
    whole = CountMinSketch(64, 5)
    left, right = CountMinSketch(64, 5), CountMinSketch(64, 5)
    for i, value in enumerate(items):
        whole.add(str(value))
        (left if i % 2 else right).add(str(value))
    left.merge(right)
    assert left.rows == whole.rows
    assert whole.total == len(items)
    for value, count in Counter(items).items():
        assert whole.estimate(str(value)) >= count


@given(st.integers(0, 10000), st.lists(st.integers(0, 200), min_size=100, max_size=500))
@settings(max_examples=30, deadline=None)
def test_sketch_error_bound_holds_with_high_probability(seed: int, items: list[int]) -> None:
    sketch = CountMinSketch.from_error(0.1, 0.99, seed)
    for item in items:
        sketch.add(str(item))
    exact = Counter(items)
    violations = sum(
        sketch.estimate(str(key)) > count + 0.1 * len(items) for key, count in exact.items()
    )
    assert violations / len(exact) <= 0.05


@given(st.integers(1, 60), st.integers(1, 50))
def test_window_expiry_and_merge(window: int, count: int) -> None:
    left = WindowedCounter(window, width=32, depth=3)
    right = WindowedCounter(window, width=32, depth=3)
    left.add("sku", NOW, count)
    right.add("sku", NOW + timedelta(days=window), 2)
    left.merge(right)
    assert left.estimate("sku") == 2
    left.add("sku", NOW, count)
    assert left.estimate("sku") == 2


def test_invalid_sketch_inputs_and_dimensions() -> None:
    for error, confidence in [(0, 0.99), (0.1, 1), (-1, 0.9)]:
        with pytest.raises(ValueError):
            CountMinSketch.from_error(error, confidence)
    with pytest.raises(ValueError):
        CountMinSketch().merge(CountMinSketch(seed=99))
    with pytest.raises(ValueError):
        CountMinSketch().add("sku", -1)
    with pytest.raises(ValueError):
        WindowedCounter().advance(NOW.replace(tzinfo=None))


def test_repricing_threshold_sorting_duplicates_and_latest_time() -> None:
    events = [
        ("a", 4.0, NOW),
        ("a", 4.005, NOW + timedelta(days=1)),
        ("a", 4.02, NOW + timedelta(days=2)),
        ("a", 4.02, NOW + timedelta(days=3)),
    ]
    result = update_count_min_sketch_repricing(list(reversed(events + [events[1]])))
    assert result[0].estimated_reprices == 1
    assert result[0].as_of_utc == NOW + timedelta(days=3)
    assert update_count_min_sketch_repricing([]) == []
    with pytest.raises(ValueError):
        update_count_min_sketch_repricing([("a", 4.0, NOW), ("a", 5.0, NOW)])


def test_store_boundaries_and_expired_reprices() -> None:
    rows = [
        ("a", "store1", 2.0, NOW),
        ("a", "store2", 8.0, NOW),
        ("a", "store1", 3.0, NOW + timedelta(days=1)),
        ("a", "store2", 8.0, NOW + timedelta(days=31)),
    ]
    assert repricing_counts(rows, NOW + timedelta(days=31))["a"] == 0
    assert repricing_counts(rows[:3], NOW + timedelta(days=1))["a"] == 1
