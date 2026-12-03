"""Grouping preserves signed contributions and rejects incomplete explanations."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from services.ml.features import ProductFeatureVector
from services.ml.shap import (
    FeatureContributions,
    explain_unit_price_treeshap,
    group_contributions,
)

VALUES = {
    "lag_7d": 1.0, "lag_14d": -0.5, "lag_30d": 0.2, "rolling_vol_30d": 0.1,
    "weight_delta_pct": 0.4, "cms_reprice_30d": 0.2,
    "cpi_food_yoy": 0.3, "ppi_finished_yoy": -0.1, "days_to_major_holiday": -0.2,
}


def test_grouping_is_additive_and_preserves_signed_values():
    attribution = group_contributions(FeatureContributions(2.0, VALUES, 3.4))
    assert attribution.macro_cost_push == pytest.approx(0.2)
    assert attribution.package_shrinkage == pytest.approx(0.4)
    assert attribution.retailer_repricing_seasonality == pytest.approx(0.8)
    assert (attribution.base_value + attribution.macro_cost_push
            + attribution.package_shrinkage + attribution.retailer_repricing_seasonality
            == pytest.approx(attribution.predicted_unit_price))


def test_bad_additivity_missing_features_and_nan_are_rejected():
    for explanation in [FeatureContributions(2, VALUES, 9),
                        FeatureContributions(2, {"lag_7d": 1}, 3),
                        FeatureContributions(float("nan"), VALUES, 3.4)]:
        with pytest.raises(ValueError):
            group_contributions(explanation)


def test_injected_exact_explainer_is_used_without_loading_a_model():
    class Explainer:
        def explain(self, model_uri, features):
            assert model_uri == "fixture:median" and features.product_id == "fictional"
            return FeatureContributions(2, VALUES, 3.4)

    row = ProductFeatureVector("fictional", datetime(2026, 12, 3, tzinfo=UTC),
                               1, 1, 1, 0, None, None, None, None, None)
    result = explain_unit_price_treeshap("fixture:median", row, explainer=Explainer())
    assert result.predicted_unit_price == 3.4


def test_native_booster_uses_model_feature_order_and_preserves_missing_values(monkeypatch):
    import sys

    names = list(reversed(VALUES))

    class Booster:
        params = {"objective": "quantile", "alpha": 0.5}

        def feature_name(self):
            return names

        def predict(self, values, *, pred_contrib=False, raw_score=False):
            assert values[0][0] is None and values[0][-1] == 1
            assert pred_contrib != raw_score
            return [[*(VALUES[name] for name in names), 2]] if pred_contrib else [3.4]

    flavor = SimpleNamespace(load_model=lambda uri: Booster())
    monkeypatch.setitem(sys.modules, "mlflow", SimpleNamespace(lightgbm=flavor))
    monkeypatch.setitem(sys.modules, "mlflow.lightgbm", flavor)
    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace(asarray=lambda values, **k: values))
    row = ProductFeatureVector("fictional", datetime(2026, 12, 3, tzinfo=UTC),
                               1, 1, 1, 0, None, None, None, None, None)
    assert explain_unit_price_treeshap("fixture:median", row).predicted_unit_price == 3.4
