"""Price change rows, splits and scores on fictional series."""

import pytest

from services.ml.price_change import (
    HORIZON,
    Row,
    average_precision,
    baselines,
    brier,
    build_rows,
    evaluate,
    skill_interval,
    split_by_week,
)
from services.package_sizes.dominicks import WeekPrice


def point(price):
    return WeekPrice(price, price, 0.0, 10)


def make_row(week, changed, discounted=False, rate=0.0):
    return Row("u", week, (0.0,) * 12, discounted, rate, changed)


def test_features_ignore_later_weeks_and_label_looks_two_weeks_ahead():
    weeks = {w: point(2.0) for w in range(1, 31)}
    altered = {**weeks, **{w: point(5.0) for w in range(21, 31)}}
    before = {r.week: r for r in build_rows({"u": weeks}, {"u": 10.0}, 0)}
    after = {r.week: r for r in build_rows({"u": altered}, {"u": 10.0}, 0)}
    for week in range(14, 21):
        assert before[week].features == after[week].features
    assert (before[19].changed, after[19].changed) == (0, 1)


def test_rows_need_the_exact_future_week():
    weeks = {w: point(2.0) for w in range(1, 31) if w != 22}
    built = {r.week for r in build_rows({"u": weeks}, {"u": 10.0}, 0)}
    assert 20 not in built and 19 in built


def test_split_drops_rows_whose_label_crosses_a_boundary():
    rows = [make_row(week, 0) for week in range(1, 41)]
    train, validation, test = split_by_week(rows, 20, 30)
    assert max(r.week for r in train) + HORIZON < 20
    assert (min(r.week for r in validation), max(r.week for r in validation)) == (20, 27)
    assert min(r.week for r in test) == 30


def test_baselines_use_history_only():
    history = [make_row(1, 1, discounted=True), make_row(1, 0), make_row(2, 0)]
    result = baselines(history, [make_row(9, 0, discounted=True, rate=0.4)])
    assert result["base_rate"] == [pytest.approx(1 / 3)]
    assert result["discount_rule"] == [1.0]
    assert result["own_history"] == [0.4]


def test_scores():
    assert brier([1, 0], [1.0, 0.0]) == 0.0
    assert average_precision([1, 0, 1], [0.9, 0.5, 0.1]) == pytest.approx((1 + 2 / 3) / 2)
    assert average_precision([1, 0], [0.5, 0.5]) == 0.5


def test_skill_interval_is_one_point_when_every_week_agrees():
    rows = [make_row(week, 1) for week in range(10)]
    low, high = skill_interval(rows, [0.9] * 10, [0.5] * 10, replicates=50)
    assert low == pytest.approx(0.96) and high == pytest.approx(0.96)


def test_model_learns_a_cycle_that_the_baselines_cannot():
    pytest.importorskip("lightgbm")
    pytest.importorskip("numpy")
    prices = {
        f"u{i}": {w: point(1.0 if (w + i) % 4 == 0 else 2.0) for w in range(1, 201)}
        for i in range(20)
    }
    result = evaluate(build_rows(prices, {u: 10.0 for u in prices}, 0), 120, 160)
    assert result["useful"]
    assert result["scores"]["lightgbm"]["brier"] < result["scores"]["base_rate"]["brier"]
