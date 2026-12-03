"""Purged temporal evaluation and local synthetic LightGBM training.

Implementation references:
- microsoft/LightGBM: examples/python-guide/simple_example.py
- optuna/optuna: examples/lightgbm/lightgbm_simple.py
- mlflow/mlflow: examples/lightgbm/
- aansensei/macro-event-lab: pipeline/src/macro_event_lab/arena/boosting.py, selection.py
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path
from typing import Literal, Protocol
from urllib.parse import urlsplit
from urllib.request import url2pathname

from pydantic import BaseModel, ConfigDict, Field, model_validator

from services.ml.cqr import calibrate_cqr
from services.ml.features import ProductFeatureVector
from services.ml.macro_bridge.interface import ensure_utc

QUANTILES: tuple[float, float, float] = (0.10, 0.50, 0.90)
FEATURE_NAMES = tuple(
    field.name for field in fields(ProductFeatureVector)
    if field.name not in {"product_id", "as_of_utc"}
)


@dataclass(frozen=True)
class TrainingClock:
    """Origin, target date and actual target availability for a historical training row."""

    origin: datetime
    target_at: datetime
    target_available_at: datetime


class TrainingObservation(BaseModel):
    """One synthetic feature row and its independently dated positive target."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    product_id: str = Field(min_length=1)
    as_of_utc: datetime
    target_at: datetime
    target_available_at: datetime
    target: float = Field(gt=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    base_unit: Literal["g", "ml", "ct"]
    is_synthetic: Literal[True]
    lag_7d: float = Field(gt=0)
    lag_14d: float = Field(gt=0)
    lag_30d: float = Field(gt=0)
    rolling_vol_30d: float = Field(ge=0)
    weight_delta_pct: float | None
    cms_reprice_30d: int | None = Field(ge=0)
    cpi_food_yoy: float | None
    ppi_finished_yoy: float | None
    days_to_major_holiday: int | None = Field(ge=0)
    last_value: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_horizon(self) -> TrainingObservation:
        origin, target, available = map(
            ensure_utc, (self.as_of_utc, self.target_at, self.target_available_at)
        )
        if target != origin + timedelta(days=14) or available < target:
            raise ValueError("Target must be exactly 14 days after origin and available thereafter")
        return self


@dataclass(frozen=True)
class TemporalFold:
    """An expanding training prefix and a disjoint chronological validation block."""

    train_indices: tuple[int, ...]
    validation_indices: tuple[int, ...]


class QuantileFitPredict(Protocol):
    """A fresh estimator must be fitted on each supplied fold and quantile."""

    def __call__(
        self, quantile: float, train_x: list[list[float | None]], train_y: list[float],
        validation_x: list[list[float | None]], /,
    ) -> list[float]: ...


def expanding_window_splits(
    clocks: list[TrainingClock], *, min_train_periods: int = 30,
    validation_periods: int = 14, n_splits: int = 3,
) -> list[TemporalFold]:
    """Group equal origin times and purge overlapping or not-yet-known labels.

    Validation occupies the final disjoint origin blocks. A row enters training
    only when origin, target and label availability all precede validation start.
    Periods count distinct origin timestamps, not fabricated calendar observations.
    """
    if min(min_train_periods, validation_periods, n_splits) < 1 or not clocks:
        raise ValueError("Positive split sizes and nonempty training clocks are required")
    origins = [ensure_utc(row.origin) for row in clocks]
    if origins != sorted(origins):
        raise ValueError("Training origins must be sorted chronologically")
    for row in clocks:
        origin, target, available = map(ensure_utc,
                                       (row.origin, row.target_at, row.target_available_at))
        if not origin < target <= available:
            raise ValueError("Target clocks must follow training origin and observation")
    periods = sorted(set(origins))
    start = len(periods) - validation_periods * n_splits
    if start < 1:
        raise ValueError("Insufficient training periods for validation blocks")
    folds = []
    for split in range(n_splits):
        validation_times = set(periods[start + split * validation_periods:
                                      start + (split + 1) * validation_periods])
        cutoff = min(validation_times)
        train = tuple(i for i, row in enumerate(clocks)
                      if origins[i] < cutoff and ensure_utc(row.target_at) < cutoff
                      and ensure_utc(row.target_available_at) < cutoff)
        if len({origins[i] for i in train}) < min_train_periods:
            raise ValueError("Insufficient purged training history")
        validation = tuple(i for i, origin in enumerate(origins) if origin in validation_times)
        folds.append(TemporalFold(train, validation))
    return folds


def pinball_loss(y_true: list[float], predictions: list[float], quantile: float) -> float:
    """Mean quantile loss with explicit finite-value and shape validation."""
    if not isfinite(quantile) or not 0 < quantile < 1:
        raise ValueError("Quantile must lie strictly between zero and one")
    if not y_true or len(y_true) != len(predictions):
        raise ValueError("Loss arrays must be nonempty with equal lengths")
    losses = []
    for target, predicted in zip(y_true, predictions, strict=True):
        if not isfinite(target) or not isfinite(predicted):
            raise ValueError("Loss inputs must be finite")
        residual = target - predicted
        loss = max(quantile * residual, (quantile - 1) * residual)
        if not isfinite(loss):
            raise ValueError("Loss exceeds finite numeric range")
        losses.append(loss)
    return sum(losses) / len(losses)


def reserve_evaluation_windows(
    clocks: list[TrainingClock], periods_per_window: int = 14,
) -> tuple[list[int], list[int], list[int]]:
    """Reserve held-out calibration and test origins with label availability purges."""
    if periods_per_window < 1:
        raise ValueError("Holdout window size must be positive")
    origins = [ensure_utc(row.origin) for row in clocks]
    if origins != sorted(origins):
        raise ValueError("Training origins must be sorted chronologically")
    periods = sorted(set(origins))
    if len(periods) <= periods_per_window:
        raise ValueError("Insufficient origins for a test window")
    test_cutoff = periods[-periods_per_window]
    calibration_candidates = [
        i for i, origin in enumerate(origins)
        if origin < test_cutoff and ensure_utc(clocks[i].target_available_at) < test_cutoff
    ]
    calibration_periods = sorted({origins[i] for i in calibration_candidates})
    if len(calibration_periods) < periods_per_window:
        raise ValueError("Insufficient resolved origins for a calibration window")
    calibration_cutoff = calibration_periods[-periods_per_window]
    tuning = [i for i, origin in enumerate(origins) if origin < calibration_cutoff
              and ensure_utc(clocks[i].target_available_at) < calibration_cutoff]
    calibration = [i for i in calibration_candidates if origins[i] >= calibration_cutoff]
    test = [i for i, origin in enumerate(origins) if origin >= test_cutoff]
    return tuning, calibration, test


def cross_validate_quantiles(
    x: list[list[float | None]], y: list[float], clocks: list[TrainingClock],
    fit_predict: QuantileFitPredict, *, min_train_periods: int = 30,
    validation_periods: int = 14, n_splits: int = 3,
) -> dict[float, float]:
    """Evaluate injected estimators on purged folds, weighted by validation row count.

    Currency and unit basis must be homogeneous in the supplied table. The caller
    must reserve separate temporal calibration and final test data before tuning.
    No model registration or remote write is performed by this evaluation core.
    """
    if len(x) != len(y) or len(y) != len(clocks):
        raise ValueError("Feature, target and clock lengths must agree")
    if not x or not x[0] or any(len(row) != len(x[0]) for row in x):
        raise ValueError("A rectangular nonempty feature matrix is required")
    if any(value is not None and not isfinite(value) for row in x for value in row):
        raise ValueError("Features must be finite or explicitly missing")
    if any(not isfinite(value) for value in y):
        raise ValueError("Targets must be finite")
    folds = expanding_window_splits(clocks, min_train_periods=min_train_periods,
                                   validation_periods=validation_periods, n_splits=n_splits)
    total = sum(len(fold.validation_indices) for fold in folds)
    losses = {quantile: 0.0 for quantile in QUANTILES}
    for fold in folds:
        train_x = [x[i] for i in fold.train_indices]
        train_y = [y[i] for i in fold.train_indices]
        val_x = [x[i] for i in fold.validation_indices]
        val_y = [y[i] for i in fold.validation_indices]
        for quantile in QUANTILES:
            predicted = fit_predict(quantile, train_x, train_y, val_x)
            losses[quantile] += pinball_loss(val_y, predicted, quantile) * len(val_y) / total
    return losses


@dataclass(frozen=True)
class TrainingResult:
    """Measured synthetic holdout metrics and a logged median model reference."""

    mlflow_run_id: str
    model_version: str
    mean_pinball_loss: float
    pinball_by_quantile: dict[float, float]
    selected_params: dict[str, float | int]
    conformity_adjustment: float
    holdout_coverage: float
    holdout_count: int
    median_model_uri: str
    is_synthetic: Literal[True] = True


def train_quantile_lightgbm(
    feature_table_path: str,
    experiment_name: str = "shrinkflation-flagship-lgbm",
    n_trials: int = 40,
    n_splits: int = 5,
    *,
    tracking_dir: Path = Path("mlruns"),
    register_models: bool = False,
    report_dir: Path | None = None,
) -> TrainingResult:
    """Train three quantiles from a synthetic Parquet table and log to local MLflow.

    The table follows TrainingObservation and must hold a single currency/unit cohort.
    Optuna sees only tuning folds. Split CQR uses later calibration outcomes, followed
    by a separate test block. Registration, where supported by the local store, is opt-in.
    """
    if min(n_trials, n_splits) < 1:
        raise ValueError("Trial and split counts must be positive")
    path = Path(feature_table_path)
    if not path.is_file():
        raise FileNotFoundError(path)

    import lightgbm as lgb
    import mlflow
    import mlflow.lightgbm
    import numpy as np
    import optuna
    import pyarrow.parquet as pq

    rows = [TrainingObservation.model_validate(row) for row in pq.read_table(path).to_pylist()]
    cohorts = {(row.currency, row.base_unit) for row in rows}
    identities = {(row.product_id, row.as_of_utc) for row in rows}
    if len(cohorts) != 1 or len(identities) != len(rows):
        raise ValueError("Training requires one currency/unit cohort and unique product origins")
    rows.sort(key=lambda row: ensure_utc(row.as_of_utc))
    clocks = [TrainingClock(row.as_of_utc, row.target_at, row.target_available_at) for row in rows]
    x = [[getattr(row, name) for name in FEATURE_NAMES] for row in rows]
    y = [row.target for row in rows]
    tuning, calibration, holdout = reserve_evaluation_windows(clocks)
    tune_x, tune_y, tune_clocks = [x[i] for i in tuning], [y[i] for i in tuning], [
        clocks[i] for i in tuning
    ]
    expanding_window_splits(tune_clocks, n_splits=n_splits)

    def fit(quantile: float, features: list[list[float | None]], targets: list[float],
            params: dict[str, float | int]) -> lgb.LGBMRegressor:
        model = lgb.LGBMRegressor(
            objective="quantile", alpha=quantile, random_state=42, n_jobs=1,
            verbosity=-1, **params,
        )
        model.fit(np.asarray(features, dtype=float), targets, feature_name=list(FEATURE_NAMES))
        return model

    def objective(trial: optuna.Trial) -> float:
        params = {
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.15, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 8, 48),
            "n_estimators": trial.suggest_int("n_estimators", 40, 200),
        }

        def predict(q: float, train_x: list[list[float | None]], train_y: list[float],
                    val_x: list[list[float | None]]) -> list[float]:
            return fit(q, train_x, train_y, params).predict(np.asarray(val_x, dtype=float)).tolist()

        losses = cross_validate_quantiles(tune_x, tune_y, tune_clocks, predict, n_splits=n_splits)
        return sum(losses.values()) / len(losses)

    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=42))
    study.optimize(objective, n_trials=n_trials)
    params = study.best_params
    models = {q: fit(q, tune_x, tune_y, params) for q in QUANTILES}
    cal_x = np.asarray([x[i] for i in calibration], dtype=float)
    cal_low = models[0.10].predict(cal_x).tolist()
    cal_high = models[0.90].predict(cal_x).tolist()
    calibration_bounds = [sorted(pair) for pair in zip(cal_low, cal_high, strict=True)]
    correction = calibrate_cqr(
        [y[i] for i in calibration],
        [bounds[0] for bounds in calibration_bounds],
        [bounds[1] for bounds in calibration_bounds],
    )
    test_x = np.asarray([x[i] for i in holdout], dtype=float)
    test_y = [y[i] for i in holdout]
    predictions = {q: model.predict(test_x).tolist() for q, model in models.items()}
    losses = {q: pinball_loss(test_y, values, q) for q, values in predictions.items()}
    coverage = sum(
        min(a, b) - correction <= actual <= max(a, b) + correction
        for actual, a, b in zip(test_y, predictions[0.10], predictions[0.90], strict=True)
    ) / len(test_y)
    mean_loss = sum(losses.values()) / len(losses)
    previous_tracking = mlflow.get_tracking_uri()
    previous_registry = mlflow.get_registry_uri()
    local_uri = tracking_dir.resolve().as_uri()
    mlflow.set_tracking_uri(local_uri)
    mlflow.set_registry_uri(local_uri)
    try:
        if mlflow.active_run() is not None:
            raise ValueError("Finish the active MLflow run before local training")
        experiment = mlflow.set_experiment(experiment_name)
        location = urlsplit(experiment.artifact_location)
        if (location.scheme != "file" or location.netloc
                or not Path(url2pathname(location.path)).resolve().is_relative_to(
                    tracking_dir.resolve()
                )):
            raise ValueError("Experiment artifacts must stay within the local MLflow folder")
        with mlflow.start_run(experiment_id=experiment.experiment_id) as run:
            mlflow.set_tag("is_synthetic", "true")
            mlflow.log_params(params)
            mlflow.log_metrics({"cv_pinball": study.best_value, "holdout_pinball": mean_loss,
                                "holdout_coverage": coverage, "cqr_adjustment": correction,
                                **{f"holdout_pinball_p{q*100:.0f}": v for q, v in losses.items()}})
            for q, model in models.items():
                name = f"p{q * 100:.0f}"
                mlflow.lightgbm.log_model(
                    model.booster_, artifact_path=name,
                    registered_model_name=f"{experiment_name}-{name}" if register_models else None,
                )
            run_id = run.info.run_id
            median_uri = mlflow.get_artifact_uri("p50")
    finally:
        mlflow.set_tracking_uri(previous_tracking)
        mlflow.set_registry_uri(previous_registry)
    if report_dir is not None:
        from services.ml.synthetic_artifacts import export_training_artifacts
        from services.ml.synthetic_backtest import rolling_holdout

        if any(rows[i].last_value is None for i in calibration):
            raise ValueError("Calibration rows require a point-in-time last price")
        cal_baseline = [float(rows[i].last_value or 0) for i in calibration]
        radius = calibrate_cqr([y[i] for i in calibration], cal_baseline, cal_baseline)
        report = rolling_holdout([rows[i] for i in holdout], predictions, correction, radius)
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "backtest.json").write_text(
            json.dumps(report, allow_nan=False, indent=2) + "\n", encoding="utf-8"
        )
        export_training_artifacts(
            report_dir, run_id, [rows[i] for i in holdout], predictions,
            correction=correction, holdout_loss=mean_loss, observed_coverage=coverage,
        )
    return TrainingResult(run_id, run_id, mean_loss, losses, params, correction, coverage,
                          len(test_y), median_uri)
