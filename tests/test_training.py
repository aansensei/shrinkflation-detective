"""Temporal folds purge labels unavailable when validation forecasts are issued."""

import sys
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from services.ml.train import (
    FEATURE_NAMES,
    TrainingClock,
    TrainingObservation,
    cross_validate_quantiles,
    expanding_window_splits,
    pinball_loss,
    reserve_evaluation_windows,
    train_quantile_lightgbm,
)

START = datetime(2026, 1, 1, tzinfo=UTC)


def clocks(days=100):
    return [TrainingClock(START + timedelta(days=day), START + timedelta(days=day + 14),
                          START + timedelta(days=day + 15)) for day in range(days)]


def test_expanding_windows_keep_grouped_origins_and_purge_target_availability():
    rows = [row for row in clocks() for _ in range(2)]
    folds = expanding_window_splits(rows, min_train_periods=20, validation_periods=14, n_splits=3)
    assert len(folds) == 3
    previous_train = set()
    for fold in folds:
        validation_start = rows[fold.validation_indices[0]].origin
        assert set(fold.train_indices) > previous_train
        assert all(rows[i].target_available_at < validation_start for i in fold.train_indices)
        assert all(rows[i].target_at < validation_start for i in fold.train_indices)
        assert all(i ^ 1 in fold.validation_indices for i in fold.validation_indices)
        previous_train = set(fold.train_indices)


def test_pinball_loss_has_quantile_specific_asymmetry():
    assert pinball_loss([2.0, 0.0], [1.0, 1.0], 0.1) == pytest.approx(0.5)
    assert pinball_loss([2.0], [1.0], 0.9) == pytest.approx(0.9)
    assert pinball_loss([0.0], [1.0], 0.9) == pytest.approx(0.1)


def test_injected_fitter_receives_only_training_rows_and_weighted_losses():
    rows = clocks()
    x = [[float(i)] for i in range(100)]
    y = [float(i) for i in range(100)]
    calls = []

    def fit_predict(quantile, train_x, train_y, validation_x):
        calls.append((quantile, train_x, train_y, validation_x))
        assert max(row[0] for row in train_x) + 15 < min(row[0] for row in validation_x)
        return [row[0] for row in validation_x]

    result = cross_validate_quantiles(x, y, rows, fit_predict,
                                     min_train_periods=20, validation_periods=14, n_splits=3)
    assert len(calls) == 9
    assert result == {0.1: 0.0, 0.5: 0.0, 0.9: 0.0}


def test_insufficient_temporal_data_and_unsorted_origins_fail():
    with pytest.raises(ValueError, match="training"):
        expanding_window_splits(clocks(20), min_train_periods=10,
                                validation_periods=5, n_splits=2)
    with pytest.raises(ValueError, match="sorted"):
        expanding_window_splits(list(reversed(clocks())))


@pytest.mark.parametrize("ys,predictions,q", [([], [], 0.5), ([1], [], 0.5),
    ([float("nan")], [0], 0.5), ([1], [0], 0), ([1], [0], 1)])
def test_invalid_loss_inputs_fail(ys, predictions, q):
    with pytest.raises(ValueError):
        pinball_loss(ys, predictions, q)


def test_training_table_requires_labeled_synthetic_rows_and_exact_horizon():
    data = dict(product_id="fixture", as_of_utc=START, target_at=START + timedelta(days=14),
                target_available_at=START + timedelta(days=15), target=2,
                currency="USD", base_unit="g", is_synthetic=True,
                **dict.fromkeys(FEATURE_NAMES, 1))
    assert TrainingObservation.model_validate(data).target == 2
    with pytest.raises(ValueError, match="is_synthetic"):
        TrainingObservation.model_validate({**data, "is_synthetic": False})
    with pytest.raises(ValueError, match="14 days"):
        TrainingObservation.model_validate({**data, "target_at": START + timedelta(days=13)})


def test_calibration_and_holdout_windows_are_purged_at_both_cutoffs():
    rows = clocks(160)
    tuning, calibration, holdout = reserve_evaluation_windows(rows)
    assert len(holdout) == 14 and len(calibration) == 14
    assert all(rows[i].target_available_at < rows[calibration[0]].origin for i in tuning)
    assert all(rows[i].target_available_at < rows[holdout[0]].origin for i in calibration)
    assert set(tuning).isdisjoint(calibration + holdout)


def test_training_entry_logs_synthetic_holdout_and_models_locally(tmp_path, monkeypatch):
    path = tmp_path / "synthetic.parquet"
    path.touch()
    tracking = tmp_path / "tracking"
    rows = [dict(
        product_id="fixture", as_of_utc=clock.origin, target_at=clock.target_at,
        target_available_at=clock.target_available_at, target=10, currency="USD",
        base_unit="g", is_synthetic=True, **dict.fromkeys(FEATURE_NAMES, 1),
    ) for clock in clocks(160)]
    parquet = SimpleNamespace(read_table=lambda _: SimpleNamespace(to_pylist=lambda: rows))
    seen = {}

    class Booster:
        def __init__(self, *, alpha, objective, **kwargs):
            assert objective == "quantile"
            self.alpha = alpha
            self.booster_ = self

        def fit(self, features, targets, *, feature_name):
            assert len(features) == len(targets) and feature_name == list(FEATURE_NAMES)

        def predict(self, features):
            return SimpleNamespace(tolist=lambda: [9 + 2 * self.alpha] * len(features))

    params = {"learning_rate": 0.05, "num_leaves": 8, "n_estimators": 40}
    trial = SimpleNamespace(suggest_float=lambda name, *a, **k: params[name],
                            suggest_int=lambda name, *a, **k: params[name])
    study = SimpleNamespace(best_params=params)

    def optimize(objective, n_trials):
        assert n_trials == 1
        study.best_value = objective(trial)

    study.optimize = optimize
    optuna = SimpleNamespace(create_study=lambda **kwargs: study,
                             samplers=SimpleNamespace(TPESampler=lambda **kwargs: None))
    flavor = SimpleNamespace(log_model=lambda model, **kwargs: seen.update(
        {kwargs["artifact_path"]: (model.alpha, kwargs["registered_model_name"]) }
    ))
    mlflow = SimpleNamespace(
        lightgbm=flavor, active_run=lambda: None,
        get_tracking_uri=lambda: "fixture:tracking", get_registry_uri=lambda: "fixture:registry",
        set_tracking_uri=lambda value: seen.setdefault("tracking", []).append(value),
        set_registry_uri=lambda value: seen.setdefault("registry", []).append(value),
        set_experiment=lambda name: SimpleNamespace(
            experiment_id="1", artifact_location=tracking.as_uri(),
        ),
        start_run=lambda **kwargs: nullcontext(SimpleNamespace(info=SimpleNamespace(run_id="abc"))),
        set_tag=lambda key, value: seen.update({key: value}), log_params=lambda params: None,
        log_metrics=lambda metrics: seen.update(metrics),
        get_artifact_uri=lambda name: tracking.as_uri() + "/" + name,
    )
    for name, module in {
        "pyarrow": SimpleNamespace(parquet=parquet), "pyarrow.parquet": parquet,
        "lightgbm": SimpleNamespace(LGBMRegressor=Booster), "optuna": optuna,
        "mlflow": mlflow, "mlflow.lightgbm": flavor,
        "numpy": SimpleNamespace(asarray=lambda values, **kwargs: values),
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    result = train_quantile_lightgbm(str(path), n_trials=1, n_splits=1, tracking_dir=tracking)
    assert result.holdout_count == 14 and result.holdout_coverage == 1
    assert seen["p50"] == (0.5, None) and seen["is_synthetic"] == "true"
    assert seen["tracking"] == [tracking.as_uri(), "fixture:tracking"]
    assert seen["registry"] == [tracking.as_uri(), "fixture:registry"]
