"""Deterministic fictional sample payloads served while live pipelines are in preparation."""

from __future__ import annotations

from services.api.schemas import (
    ForecastPoint,
    FreshnessStatus,
    HistoryPoint,
    MacroComparisonPoint,
    MacroHealthResponse,
    MlopsHealthMetrics,
    ProductInspectorResponse,
    ShapBreakdown,
    WallOfShameItem,
    WallOfShameResponse,
)

SAMPLE_FRESHNESS = FreshnessStatus(
    source="fictional_seed_v1",
    status="sample",
    as_of_utc="2026-12-01T14:00:00Z",
    message="Serving deterministic fictional sample data until live ingestion is connected.",
)

SAMPLE_PRODUCTS: list[WallOfShameItem] = [
    WallOfShameItem(
        id="sku-nv-001",
        name="Northvale Kettle Corn Sea Salt",
        brand="Northvale Pantry",
        retailer="Pinecrest Market",
        category="snacks",
        old_size="10.0 oz",
        new_size="8.5 oz",
        weight_delta_pct=-15.0,
        shelf_price=4.99,
        unit_price_display=0.5871,
        unit_label="$/oz",
        unit_price_inflation_pct=17.65,
        p90_anomaly=True,
        observed_at="2026-11-28",
    ),
    WallOfShameItem(
        id="sku-hl-002",
        name="Harborlight Whole Oat Beverage",
        brand="Harborlight Dairy",
        retailer="Lakeview Mart",
        category="dairy",
        old_size="64.0 fl oz",
        new_size="52.0 fl oz",
        weight_delta_pct=-18.75,
        shelf_price=4.49,
        unit_price_display=0.0029,
        unit_label="$/ml",
        unit_price_inflation_pct=23.08,
        p90_anomaly=True,
        observed_at="2026-11-29",
    ),
    WallOfShameItem(
        id="sku-cf-003",
        name="Copperfield Ultra Quilted Bath Tissue",
        brand="Copperfield Goods",
        retailer="Pinecrest Market",
        category="household",
        old_size="244 sheets",
        new_size="208 sheets",
        weight_delta_pct=-14.75,
        shelf_price=12.49,
        unit_price_display=0.0600,
        unit_label="$/count",
        unit_price_inflation_pct=17.31,
        p90_anomaly=True,
        observed_at="2026-11-27",
    ),
    WallOfShameItem(
        id="sku-br-004",
        name="Briarwood Cold Brew Concentrate",
        brand="Briarwood Roasters",
        retailer="Cedarline Grocers",
        category="beverages",
        old_size="32.0 fl oz",
        new_size="28.0 fl oz",
        weight_delta_pct=-12.5,
        shelf_price=6.79,
        unit_price_display=0.0082,
        unit_label="$/ml",
        unit_price_inflation_pct=14.29,
        p90_anomaly=True,
        observed_at="2026-11-30",
    ),
    WallOfShameItem(
        id="sku-md-005",
        name="Meadowlark Botanical Dish Liquid",
        brand="Meadowlark Home",
        retailer="Lakeview Mart",
        category="household",
        old_size="19.4 fl oz",
        new_size="18.0 fl oz",
        weight_delta_pct=-7.22,
        shelf_price=3.99,
        unit_price_display=0.0075,
        unit_label="$/ml",
        unit_price_inflation_pct=7.78,
        p90_anomaly=False,
        observed_at="2026-11-26",
    ),
    WallOfShameItem(
        id="sku-sr-006",
        name="Sunridge Mint Fluoride Toothpaste",
        brand="Sunridge Care",
        retailer="Cedarline Grocers",
        category="personal care",
        old_size="6.0 oz",
        new_size="5.4 oz",
        weight_delta_pct=-10.0,
        shelf_price=4.29,
        unit_price_display=0.7944,
        unit_label="$/oz",
        unit_price_inflation_pct=11.11,
        p90_anomaly=True,
        observed_at="2026-11-25",
    ),
]


def get_sample_wall_of_shame() -> WallOfShameResponse:
    return WallOfShameResponse(
        is_sample=True,
        freshness=SAMPLE_FRESHNESS,
        items=SAMPLE_PRODUCTS,
    )


def get_sample_inspector(product_id: str) -> ProductInspectorResponse | None:
    product = next((p for p in SAMPLE_PRODUCTS if p.id == product_id), None)
    if product is None:
        return None

    base = product.unit_price_display
    history = [
        HistoryPoint(
            date=f"2026-11-{day:02d}",
            unit_price=round(base * (0.86 if day < 18 else 1.0), 4),
            shelf_price=product.shelf_price,
            size_label=product.old_size if day < 18 else product.new_size,
        )
        for day in (1, 5, 9, 13, 17, 21, 25, 29)
    ]
    forecast_14d = [
        ForecastPoint(
            date=f"2026-12-{day:02d}",
            p10=round(base * (0.91 - day * 0.002), 4),
            p50=round(base * (0.96 - day * 0.001), 4),
            p90=round(base * (1.03 + day * 0.001), 4),
        )
        for day in (2, 4, 6, 8, 10, 12, 14, 15)
    ]
    base_val = round(base * 0.84, 4)
    macro_push = round(base * 0.03, 4)
    shrink_push = round(base * 0.11, 4)
    reprice_push = round(base - (base_val + macro_push + shrink_push), 4)

    return ProductInspectorResponse(
        is_sample=True,
        freshness=SAMPLE_FRESHNESS,
        product=product,
        verdict="WAIT" if product.p90_anomaly else "BUY",
        drop_probability=0.74 if product.p90_anomaly else 0.22,
        expected_savings_pct=8.4 if product.p90_anomaly else 1.8,
        history=history,
        forecast_14d=forecast_14d,
        shap=ShapBreakdown(
            base_value=base_val,
            macro_cost_push=macro_push,
            package_shrinkage=shrink_push,
            retailer_repricing=reprice_push,
            predicted_unit_price=round(base, 4),
        ),
    )


def get_sample_macro_health() -> MacroHealthResponse:
    return MacroHealthResponse(
        is_sample=True,
        freshness=SAMPLE_FRESHNESS,
        series=[
            MacroComparisonPoint(
                month="2026-05",
                cpi_food_yoy=2.4,
                ppi_finished_yoy=3.1,
                real_shelf_inflation_yoy=5.2,
            ),
            MacroComparisonPoint(
                month="2026-06",
                cpi_food_yoy=2.5,
                ppi_finished_yoy=3.6,
                real_shelf_inflation_yoy=5.8,
            ),
            MacroComparisonPoint(
                month="2026-07",
                cpi_food_yoy=2.6,
                ppi_finished_yoy=4.0,
                real_shelf_inflation_yoy=6.4,
            ),
            MacroComparisonPoint(
                month="2026-08",
                cpi_food_yoy=2.7,
                ppi_finished_yoy=4.2,
                real_shelf_inflation_yoy=7.1,
            ),
            MacroComparisonPoint(
                month="2026-09",
                cpi_food_yoy=2.8,
                ppi_finished_yoy=4.5,
                real_shelf_inflation_yoy=7.9,
            ),
            MacroComparisonPoint(
                month="2026-10",
                cpi_food_yoy=2.9,
                ppi_finished_yoy=4.1,
                real_shelf_inflation_yoy=8.3,
            ),
        ],
        mlops=MlopsHealthMetrics(
            model_version="lgbm-cqr-sample-v0",
            pinball_loss_mean=0.0184,
            cqr_coverage_pct=82.5,
            wilson_ci_low_pct=78.1,
            wilson_ci_high_pct=86.2,
            target_coverage_pct=80.0,
            drift_status="stable",
            last_trained_utc="2026-11-30T06:00:00Z",
        ),
    )
