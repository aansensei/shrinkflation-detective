"""Injectable retail and macro stores must not leak future revisions into features."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from services.ml.features import (
    PointInTimeCount,
    RetailFeatureObservation,
    build_feature_frame,
)
from services.ml.macro_bridge import FixtureMacro, MacroObservation

NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)


class Store:
    def __init__(self):
        self.rows = [RetailFeatureObservation(
            "store:USD:0123", NOW - timedelta(days=day), NOW - timedelta(days=day),
            float(day),
        ) for day in range(1, 31)]
        self.count = None

    def price_history(self, product_id, forecast_time):
        return self.rows

    def reprice_count(self, product_id, forecast_time):
        return self.count


def features(store, macro=None, **kwargs):
    return build_feature_frame(
        ["store:USD:0123"], NOW, macro or FixtureMacro([]), store=store, **kwargs
    )


def test_exact_lags_complete_volatility_and_missing_evidence():
    row = features(Store())[0]
    assert (row.lag_7d, row.lag_14d, row.lag_30d) == (7, 14, 30)
    assert row.rolling_vol_30d == pytest.approx((899 / 12) ** 0.5)
    assert row.weight_delta_pct is None and row.cms_reprice_30d is None
    assert row.cpi_food_yoy is None and row.days_to_major_holiday is None


def test_future_price_revisions_and_wrong_products_are_filtered_at_both_clocks():
    store = Store()
    original = features(store)[0]
    store.rows += [
        replace(store.rows[6], unit_price=900, available_at=NOW + timedelta(seconds=1)),
        replace(store.rows[6], unit_price=900, observed_at=NOW + timedelta(seconds=1)),
        replace(store.rows[6], unit_price=900, product_id="other"),
    ]
    assert features(store)[0] == original


def test_known_revision_replaces_only_its_observation_day():
    store = Store()
    store.rows.append(replace(store.rows[6], unit_price=77, available_at=NOW))
    assert features(store)[0].lag_7d == 77


def test_sparse_history_is_not_forward_filled():
    store = Store()
    store.rows.pop(10)
    assert features(store) == []


def test_macro_yoy_filters_future_vintages_and_future_reference_periods():
    observations = [
        MacroObservation("CUSR0000SAF11", date(2025, 10, 1), NOW - timedelta(days=365), 100),
        MacroObservation("CUSR0000SAF11", date(2026, 10, 1), NOW, 110),
        MacroObservation("CUSR0000SAF11", date(2026, 10, 1), NOW + timedelta(days=1), 900),
        MacroObservation("CUSR0000SAF11", date(2027, 10, 1), NOW, 900),
    ]
    assert features(Store(), FixtureMacro(observations))[0].cpi_food_yoy == pytest.approx(10)


def test_verified_quantities_sketch_window_and_injected_holidays():
    store = Store()
    store.rows[-1] = replace(store.rows[-1], quantity=100, quantity_unit="g")
    store.rows[0] = replace(store.rows[0], quantity=90, quantity_unit="g")
    store.count = PointInTimeCount(4, NOW - timedelta(days=30), NOW, NOW)
    row = features(store, holiday_dates=(NOW.date() + timedelta(days=7),))[0]
    assert row.weight_delta_pct == pytest.approx(-10)
    assert row.cms_reprice_30d == 4 and row.days_to_major_holiday == 7
    store.count = replace(store.count, available_at=NOW + timedelta(seconds=1))
    assert features(store)[0].cms_reprice_30d is None
    store.rows[0] = replace(store.rows[0], quantity_unit="ml")
    assert features(store)[0].weight_delta_pct is None


def test_naive_times_and_invalid_price_are_rejected():
    store = Store()
    store.rows[0] = replace(store.rows[0], observed_at=NOW.replace(tzinfo=None))
    with pytest.raises(ValueError, match="aware"):
        features(store)
    store = Store()
    store.rows[0] = replace(store.rows[0], unit_price=float("nan"))
    with pytest.raises(ValueError, match="positive"):
        features(store)
