"""Finite-sample rank coverage uses synthetic exchangeable scores only."""

import math

import pytest

from services.ml.cqr import calibrate_cqr


def test_finite_sample_rank_uses_ceiling_without_interpolation():
    assert calibrate_cqr([0, 1, 2, 3], [0] * 4, [0] * 4, alpha=0.2) == 3
    assert calibrate_cqr(list(range(9)), [0] * 9, [0] * 9, alpha=0.7) == 2


def test_exchangeable_rank_population_has_exact_eighty_percent_marginal_coverage():
    population = [0.0, 1.0, 2.0, 3.0, 4.0]
    covered = 0
    for held_out in range(len(population)):
        calibration = population[:held_out] + population[held_out + 1:]
        adjustment = calibrate_cqr(calibration, [0.0] * 4, [0.0] * 4)
        covered += -adjustment <= population[held_out] <= adjustment
    assert covered / len(population) == 0.8


def test_signed_scores_can_tighten_intervals():
    assert calibrate_cqr([2, 2, 2, 2], [0] * 4, [4] * 4) == -2


def test_too_few_calibration_rows_returns_unbounded_correction():
    assert calibrate_cqr([1], [0], [2]) == math.inf


@pytest.mark.parametrize("ys,lower,upper,alpha", [
    ([], [], [], 0.2), ([1], [], [2], 0.2), ([1], [2], [0], 0.2),
    ([float("nan")], [0], [2], 0.2), ([1], [0], [float("inf")], 0.2),
    ([1], [0], [2], 0), ([1], [0], [2], 1), ([1], [0], [2], float("nan")),
])
def test_invalid_calibration_inputs_fail(ys, lower, upper, alpha):
    with pytest.raises(ValueError):
        calibrate_cqr(ys, lower, upper, alpha)
