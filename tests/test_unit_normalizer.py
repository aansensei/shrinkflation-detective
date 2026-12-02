"""Unit tests for the ported package size parser and unit-economics normalizer."""

from __future__ import annotations

import json
from pathlib import Path

from services.streaming.unit_normalizer import (
    GRAMS_PER_OZ,
    ML_PER_FL_OZ,
    convert_to_standard,
    normalize,
    parse_weight,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "raw_data_sample"


def test_lb_and_lbs_do_not_parse_as_liters() -> None:
    """Regression guard: longest-unit-first and word boundary prevent `lb` matching `l`."""
    amount_lb, unit_lb = parse_weight("1.5 lb")
    assert amount_lb == 1.5
    assert unit_lb == "lb"
    grams_lb, base_lb = convert_to_standard(amount_lb, unit_lb)
    assert base_lb == "g"
    assert grams_lb == round(1.5 * 453.592, 4)

    amount_lbs, unit_lbs = parse_weight("2 lbs")
    assert amount_lbs == 2.0
    assert unit_lbs == "lbs"
    grams_lbs, base_lbs = convert_to_standard(amount_lbs, unit_lbs)
    assert base_lbs == "g"
    assert grams_lbs == round(2.0 * 453.592, 4)


def test_liters_still_parse_as_ml() -> None:
    amount, unit = parse_weight("2 L")
    assert amount == 2.0
    assert unit == "l"
    ml, base = convert_to_standard(amount, unit)
    assert base == "ml"
    assert ml == 2000.0


def test_blueprint_pack_of_n_and_multipack_cases() -> None:
    amount, unit = parse_weight("13.5 Fl Oz (Pack of 2)")
    assert amount == 27.0
    assert unit == "fl oz"
    ml, base = convert_to_standard(amount, unit)
    assert base == "ml"
    assert ml == round(27.0 * ML_PER_FL_OZ, 4)

    m_amt, m_unit = parse_weight("12 x 1.5 oz")
    assert m_amt == 18.0
    assert m_unit == "oz"

    slash_amt, slash_unit = parse_weight("4 ct / 12 fl oz")
    assert slash_amt == 48.0
    assert slash_unit == "fl oz"

    prefix_amt, prefix_unit = parse_weight("Pack of 3, 8 fl. oz")
    assert prefix_amt == 24.0
    assert prefix_unit == "fl. oz"


def test_count_and_fraction_units() -> None:
    assert convert_to_standard(*parse_weight("12 ct")) == (12.0, "ct")
    assert convert_to_standard(*parse_weight("6 rolls")) == (6.0, "ct")
    assert convert_to_standard(*parse_weight("244 sheets")) == (244.0, "ct")

    half_gal_amt, half_gal_unit = parse_weight("1/2 gal")
    assert half_gal_amt == 0.5
    assert half_gal_unit == "gal"
    ml, base = convert_to_standard(half_gal_amt, half_gal_unit)
    assert base == "ml"
    assert ml == round(0.5 * 3785.41, 4)


def test_display_unit_prices_derived_from_base() -> None:
    res_solid = normalize("16 oz", 4.00)
    assert res_solid.base_unit == "g"
    assert res_solid.weight_normalized == round(16 * GRAMS_PER_OZ, 4)
    assert res_solid.display_unit_label == "$/oz"
    assert res_solid.display_unit_price == 0.25

    res_liquid = normalize("500 ml", 2.50)
    assert res_liquid.base_unit == "ml"
    assert res_liquid.display_unit_label == "$/ml"
    assert res_liquid.display_unit_price == 0.005

    res_count = normalize("10 ct", 5.00)
    assert res_count.base_unit == "ct"
    assert res_count.display_unit_label == "$/count"
    assert res_count.display_unit_price == 0.5


def test_legacy_kroger_raw_fixtures_high_parse_rate() -> None:
    """Verify the normalizer parses the vast majority of real legacy Kroger size strings."""
    total_with_size = 0
    parsed_ok = 0
    for fixture_file in sorted(FIXTURES_DIR.glob("*.json")):
        products = json.loads(fixture_file.read_text(encoding="utf-8"))
        for product in products:
            for item in product.get("items", []):
                raw_size = item.get("size")
                if not raw_size:
                    continue
                total_with_size += 1
                result = normalize(raw_size, None)
                if result.weight_normalized is not None and result.base_unit in ("g", "ml", "ct"):
                    parsed_ok += 1

    assert total_with_size > 100
    assert (parsed_ok / total_with_size) >= 0.95
