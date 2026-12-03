"""Validated attribution grouping with an explicit exact-explainer boundary.

Implementation references:
- shap/shap: shap/explainers/_tree.py
"""

from __future__ import annotations

from dataclasses import dataclass
from math import fsum, isclose, isfinite
from typing import Protocol

from services.ml.features import ProductFeatureVector
from services.ml.train import FEATURE_NAMES

MACRO_FEATURES = {"cpi_food_yoy", "ppi_finished_yoy"}
PACKAGE_FEATURES = {"weight_delta_pct"}
REPRICING_FEATURES = {
    "lag_7d", "lag_14d", "lag_30d", "rolling_vol_30d", "cms_reprice_30d",
    "days_to_major_holiday",
}


@dataclass(frozen=True)
class FeatureContributions:
    """Signed feature contributions for one prediction on the model's output scale."""

    base_value: float
    values: dict[str, float]
    prediction: float


class ExactTreeExplainer(Protocol):
    """The adapter must compute exact TreeSHAP for the specified median model."""

    def explain(self, model_uri: str, features: ProductFeatureVector) -> FeatureContributions: ...


@dataclass(frozen=True)
class ShapAttribution:
    """Additive feature groups. Names describe associations, not causal evidence."""

    base_value: float
    macro_cost_push: float
    package_shrinkage: float
    retailer_repricing_seasonality: float
    predicted_unit_price: float


def group_contributions(explanation: FeatureContributions) -> ShapAttribution:
    """Require every model feature and preserve additivity without a residual bucket."""
    expected = set(FEATURE_NAMES)
    groups = MACRO_FEATURES | PACKAGE_FEATURES | REPRICING_FEATURES
    if set(explanation.values) != expected or groups != expected:
        raise ValueError("Every feature must have exactly one known attribution group")
    values = [explanation.base_value, explanation.prediction, *explanation.values.values()]
    if not all(isfinite(value) for value in values):
        raise ValueError("Attribution values must be finite")
    total = fsum([explanation.base_value, *explanation.values.values()])
    if not isclose(total, explanation.prediction, rel_tol=1e-7, abs_tol=1e-9):
        raise ValueError("Attribution additivity check failed")
    return ShapAttribution(
        explanation.base_value,
        fsum(explanation.values[name] for name in MACRO_FEATURES),
        fsum(explanation.values[name] for name in PACKAGE_FEATURES),
        fsum(explanation.values[name] for name in REPRICING_FEATURES),
        explanation.prediction,
    )


def explain_unit_price_treeshap(
    model_uri: str,
    features: ProductFeatureVector,
    *,
    explainer: ExactTreeExplainer | None = None,
) -> ShapAttribution:
    """Compute exact TreeSHAP values for a single LightGBM P50 prediction.

    Contract:
    - Sums feature-level SHAP values into macro (`cpi_food_yoy`, `ppi_finished_yoy`),
      package shrinkage (`weight_delta_pct`), and retailer repricing/seasonality
      (`lag_*`, `rolling_vol_30d`, `cms_reprice_30d`, `days_to_major_holiday`).
    - Satisfies additivity: `base_value + macro + shrinkage + repricing == predicted_unit_price`.
    """
    if explainer is not None:
        return group_contributions(explainer.explain(model_uri, features))

    import mlflow.lightgbm
    import numpy as np

    booster = mlflow.lightgbm.load_model(model_uri)
    if booster.params.get("objective") != "quantile" or booster.params.get("alpha") != 0.5:
        raise ValueError("Attribution requires a LightGBM median quantile booster")
    names = booster.feature_name()
    if len(names) != len(FEATURE_NAMES) or set(names) != set(FEATURE_NAMES):
        raise ValueError("Booster feature names do not match the feature contract")
    matrix = np.asarray([[getattr(features, name) for name in names]], dtype=float)
    contributions = booster.predict(matrix, pred_contrib=True)[0]
    prediction = float(booster.predict(matrix, raw_score=True)[0])
    return group_contributions(FeatureContributions(
        float(contributions[-1]),
        dict(zip(names, map(float, contributions[:-1]), strict=True)),
        prediction,
    ))
