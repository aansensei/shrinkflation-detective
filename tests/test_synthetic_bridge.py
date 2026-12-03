"""The synthetic bridge keeps feature and label availability separate."""

from datetime import UTC, datetime, timedelta

import pytest

from services.ml.synthetic_bridge import build_training_rows

START = datetime(2026, 1, 1, tzinfo=UTC)


def events():
    return [{
        "is_synthetic": True, "region": "synthetic", "external_sku": "fixture",
        "observed_at": (START + timedelta(days=day)).isoformat(),
        "shelf_price": 10, "weight_raw": "100 g", "promo_price": 1,
    } for day in range(45)]


def test_future_price_and_quantity_enter_the_target_only():
    source = events()
    row, = build_training_rows(source, base_unit="g")
    assert row.lag_7d == row.last_value == row.target == 0.1
    assert row.target_at == START + timedelta(days=44)
    source[44].update(shelf_price=12, weight_raw="50 g",
                      available_at=(START + timedelta(days=46)).isoformat())
    updated, = build_training_rows(source, base_unit="g")
    assert updated.target == 0.24
    assert updated.target_available_at == START + timedelta(days=46)
    assert updated.lag_7d == row.lag_7d and updated.weight_delta_pct == 0


def test_late_feature_cannot_fill_history_and_late_current_uses_last_known():
    source = events()
    source[30].update(shelf_price=80, available_at=(START + timedelta(days=31)).isoformat())
    row, = build_training_rows(source, base_unit="g")
    assert row.last_value == 0.1
    source[23]["available_at"] = source[30]["available_at"]
    assert not build_training_rows(source, base_unit="g")


def test_non_synthetic_and_cross_basis_data_are_not_mixed():
    source = events()
    assert not build_training_rows(source, base_unit="ml")
    source[0]["is_synthetic"] = False
    with pytest.raises(ValueError, match="fictional corpus"):
        build_training_rows(source, base_unit="g")
