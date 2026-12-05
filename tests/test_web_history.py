"""Published histories compare like identities and exclude ambiguous observations."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from services.ingestion.web_catalog import PublicPrice
from services.ingestion.web_history import build_histories


def price(identifier, day, amount, **patch):
    values = dict(
        id=identifier,
        barcode="00123",
        name="Northvale Oats",
        brand="Northvale",
        location_id=20,
        store="Pinecrest Market",
        city="Madison",
        country="US",
        currency="USD",
        price=Decimal(amount),
        observed_at=date.fromisoformat(day),
        available_at=datetime(2026, 12, 5, tzinfo=UTC),
        price_basis="package",
        base_unit=None,
        unit_price=None,
        discounted=None,
        snapshot_sha256="a" * 64,
    )
    values.update(patch)
    return PublicPrice(**values)


def test_observed_price_change_preserves_dates_and_does_not_invent_quantity():
    history = build_histories([price(1, "2026-11-01", "4"), price(2, "2026-12-01", "5")])
    series = history.series[0]
    assert series.price_change_pct == Decimal("25") and series.gap_days == 30
    assert series.unit_price_change_pct is None
    assert series.shrinkflation_status == series.forecast_status == "not_ready"
    assert [point.id for point in series.points] == [1, 2]
    assert series.barcode == "00123" and series.observed_days == 2


def test_store_currency_and_basis_are_never_crossed():
    rows = [
        price(1, "2026-11-01", "4"),
        price(2, "2026-12-01", "5", location_id=21),
        price(3, "2026-12-02", "6", currency="EUR"),
        price(4, "2026-12-03", "7", price_basis="kg", base_unit="g", unit_price="0.007"),
    ]
    assert not build_histories(rows).series


def test_conflicting_day_is_excluded_and_equal_reports_collapse_deterministically():
    rows = [
        price(1, "2026-11-01", "4"),
        price(2, "2026-12-01", "5"),
        price(3, "2026-12-01", "6"),
        price(4, "2026-12-02", "7"),
        price(5, "2026-12-02", "7"),
    ]
    result = build_histories(rows)
    assert result.conflicting_days == 1
    assert [p.id for p in result.series[0].points] == [1, 4]
    assert result == build_histories(reversed(rows))


def test_explicit_basis_supports_unit_change_without_metadata_quantities():
    rows = [
        price(1, "2026-11-01", "4", price_basis="kg", base_unit="g", unit_price="0.004"),
        price(2, "2026-12-01", "5", price_basis="kg", base_unit="g", unit_price="0.005"),
    ]
    assert build_histories(rows).series[0].unit_price_change_pct == Decimal("25")


def test_series_and_point_caps_are_disclosed_and_preserve_endpoints():
    rows = [price(day, f"2026-11-{day:02d}", str(day)) for day in range(1, 8)]
    for location in (21, 22):
        rows.extend(
            [
                price(location, "2026-11-01", "1", location_id=location, country="FR"),
                price(location + 10, "2026-12-01", "2", location_id=location, country="FR"),
            ]
        )
    result = build_histories(rows, limit=2, per_country=1, per_series=3)
    assert result.eligible_series == 3 and len(result.series) == 2
    assert (
        result.total_limit == 2 and result.per_country_limit == 1 and result.per_series_limit == 3
    )
    series = next(row for row in result.series if row.country == "US")
    assert [p.id for p in series.points] == [1, 6, 7] and series.observed_days == 7
    assert series.previous_price == Decimal("6") and series.latest_price == Decimal("7")
    with pytest.raises(ValueError):
        build_histories(rows, per_series=2)
