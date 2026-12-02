"""Typed stub for Phase 3 multi-quantile LightGBM training and MLflow registration.

Reference repos to read before implementation (via shrinkflation-references):
- microsoft/LightGBM: examples/python-guide/simple_example.py
- optuna/optuna: examples/lightgbm/lightgbm_simple.py
- mlflow/mlflow: examples/lightgbm/
- aansensei/macro-event-lab: pipeline/src/macro_event_lab/arena/boosting.py, selection.py
"""

from __future__ import annotations

from dataclasses import dataclass

QUANTILES: tuple[float, float, float] = (0.10, 0.50, 0.90)


@dataclass(frozen=True)
class TrainingResult:
    """Summary of an Expanding-Window CV Optuna run logged to MLflow."""

    mlflow_run_id: str
    model_version: str
    mean_pinball_loss: float
    pinball_by_quantile: dict[float, float]
    selected_params: dict[str, float | int]


def train_quantile_lightgbm(
    feature_table_path: str,
    experiment_name: str = "shrinkflation-flagship-lgbm",
    n_trials: int = 40,
    n_splits: int = 5,
) -> TrainingResult:
    """Train LGBMRegressor(objective='quantile') for P10, P50, and P90.

    Contract:
    - Uses Expanding Window Time-Series Cross-Validation (never random K-Fold).
    - Optimizes average Pinball Loss across `QUANTILES` with Optuna.
    - Logs parameters, Pinball Loss per quantile, and artifacts to MLflow Model Registry.
    """
    raise NotImplementedError("phase 3: expanding-window quantile LightGBM training with Optuna")
