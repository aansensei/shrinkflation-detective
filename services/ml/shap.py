"""Typed stub for Phase 3 TreeSHAP attribution decomposition.

Reference repos to read before implementation (via shrinkflation-references):
- shap/shap: shap/explainers/_tree.py
"""

from __future__ import annotations

from dataclasses import dataclass

from services.ml.features import ProductFeatureVector


@dataclass(frozen=True)
class ShapAttribution:
    """Exact TreeSHAP decomposition grouped into three business drivers."""

    base_value: float
    macro_cost_push: float
    package_shrinkage: float
    retailer_repricing_seasonality: float
    predicted_unit_price: float


def explain_unit_price_treeshap(
    model_uri: str,
    features: ProductFeatureVector,
) -> ShapAttribution:
    """Compute exact TreeSHAP values for a single LightGBM P50 prediction.

    Contract:
    - Sums feature-level SHAP values into macro (`cpi_food_yoy`, `ppi_finished_yoy`),
      package shrinkage (`weight_delta_pct`), and retailer repricing/seasonality
      (`lag_*`, `rolling_vol_30d`, `cms_reprice_30d`, `days_to_major_holiday`).
    - Satisfies additivity: `base_value + macro + shrinkage + repricing == predicted_unit_price`.
    """
    raise NotImplementedError("phase 3: exact TreeSHAP attribution for LightGBM")
