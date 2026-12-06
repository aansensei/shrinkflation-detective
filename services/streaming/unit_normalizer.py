"""Retail package size parser and unit-economics normalizer.

Parses free-text weight, volume, and count strings into canonical base units
(grams `g`, milliliters `ml`, or count `ct`) and computes display unit prices
(`$/oz`, `$/ml`, `$/count`).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Literal

BaseUnit = Literal["g", "ml", "ct"]

GRAMS_PER_OZ = 28.3495
ML_PER_FL_OZ = 29.5735

UNIT_TO_GRAMS: dict[str, float] = {
    "ounces": 28.3495,
    "ounce": 28.3495,
    "oz": 28.3495,
    "pounds": 453.592,
    "pound": 453.592,
    "lbs": 453.592,
    "lb": 453.592,
    "kilograms": 1000.0,
    "kilogram": 1000.0,
    "kg": 1000.0,
    "grams": 1.0,
    "gram": 1.0,
    "g": 1.0,
}

UNIT_TO_ML: dict[str, float] = {
    "fluid ounces": 29.5735,
    "fluid ounce": 29.5735,
    "fl. oz.": 29.5735,
    "fl. oz": 29.5735,
    "fl oz": 29.5735,
    "floz": 29.5735,
    "milliliters": 1.0,
    "milliliter": 1.0,
    "ml": 1.0,
    "liters": 1000.0,
    "liter": 1000.0,
    "litres": 1000.0,
    "litre": 1000.0,
    "l": 1000.0,
    "gallons": 3785.41,
    "gallon": 3785.41,
    "gal": 3785.41,
    "quarts": 946.353,
    "quart": 946.353,
    "qt": 946.353,
    "pints": 473.176,
    "pint": 473.176,
    "pt": 473.176,
}

UNIT_TO_COUNT: dict[str, float] = {
    "sheets": 1.0,
    "sheet": 1.0,
    "rolls": 1.0,
    "roll": 1.0,
    "rl": 1.0,
    "wipes": 1.0,
    "wipe": 1.0,
    "count": 1.0,
    "ct": 1.0,
    "packs": 1.0,
    "pack": 1.0,
    "pk": 1.0,
    "bags": 1.0,
    "bag": 1.0,
    "bars": 1.0,
    "bar": 1.0,
    "cans": 1.0,
    "can": 1.0,
    "bottles": 1.0,
    "bottle": 1.0,
    "pods": 1.0,
    "pod": 1.0,
    "tablets": 1.0,
    "tablet": 1.0,
}

# Longest unit first prevents short prefixes such as "l" from capturing "lb" or "lbs".
ALL_UNITS: list[str] = sorted(
    set(UNIT_TO_ML) | set(UNIT_TO_GRAMS) | set(UNIT_TO_COUNT),
    key=len,
    reverse=True,
)
PHYSICAL_UNITS: list[str] = sorted(
    set(UNIT_TO_ML) | set(UNIT_TO_GRAMS),
    key=len,
    reverse=True,
)
COUNT_UNITS: list[str] = sorted(set(UNIT_TO_COUNT), key=len, reverse=True)

_NUM = r"(?:\d+\s*/\s*\d+|\d+(?:\.\d+)?)"
_NUM_GUARD = r"(?<![\d.\-/])(?<!\d[eE])(?<!\d[eE][+\-])"
_ALL_UNITS_RE = "|".join(re.escape(u) for u in ALL_UNITS)
_PHYS_UNITS_RE = "|".join(re.escape(u) for u in PHYSICAL_UNITS)
_COUNT_UNITS_RE = "|".join(re.escape(u) for u in COUNT_UNITS)

# Word boundary after the unit token stops "lb" from matching as "l" + "b".
_UNIT_BOUNDARY = r"(?=$|[^a-z])"

_MULTI_X_RE = re.compile(
    rf"{_NUM_GUARD}(?P<mult>\d+(?:\.\d+)?)\s*[x\u00d7]\s*{_NUM_GUARD}(?P<amt>{_NUM})\s*(?P<unit>{_ALL_UNITS_RE}){_UNIT_BOUNDARY}"
)
_SLASH_PACK_RE = re.compile(
    rf"{_NUM_GUARD}(?P<mult>\d+(?:\.\d+)?)\s*(?:{_COUNT_UNITS_RE})\s*/\s*{_NUM_GUARD}(?P<amt>{_NUM})\s*(?P<unit>{_PHYS_UNITS_RE}){_UNIT_BOUNDARY}"
)
_PACK_OF_SUFFIX_RE = re.compile(
    rf"{_NUM_GUARD}(?P<amt>{_NUM})\s*(?P<unit>{_PHYS_UNITS_RE}){_UNIT_BOUNDARY}.*?(?:pack\s+of|pk\s+of)\s*{_NUM_GUARD}(?P<mult>\d+)"
)
_PACK_OF_PREFIX_RE = re.compile(
    rf"(?:pack\s+of|pk\s+of)\s*{_NUM_GUARD}(?P<mult>\d+)\s*[\(\-,:\s]*{_NUM_GUARD}(?P<amt>{_NUM})\s*(?P<unit>{_PHYS_UNITS_RE}){_UNIT_BOUNDARY}"
)
_SINGLE_RE = re.compile(
    rf"{_NUM_GUARD}(?P<amt>{_NUM})\s*(?P<unit>{_ALL_UNITS_RE}){_UNIT_BOUNDARY}"
)
_NEGATIVE_INPUT_RE = re.compile(
    rf"(?:^|[(\[,;]|[x\u00d7/]|(?:pack|pk)\s+of)\s*-\s*\d"
    rf"|-\s*\d+(?:\.\d+)?\s*(?:[x\u00d7]|(?:{_COUNT_UNITS_RE})\s*/)"
)


@dataclass(frozen=True)
class NormalizedMeasurement:
    """Canonical base measurement and derived display unit prices."""

    raw_text: str
    parsed_amount: float | None
    parsed_unit: str | None
    weight_normalized: float | None
    base_unit: BaseUnit | None
    price_per_100_base: float | None
    display_unit_price: float | None
    display_unit_label: str | None


def _valid_positive(value: float | None) -> float | None:
    if value is None or isinstance(value, bool) or not math.isfinite(value) or value <= 0:
        return None
    return float(value)


def _parse_number(token: str) -> float:
    cleaned = token.replace(" ", "")
    if "/" in cleaned:
        num, den = cleaned.split("/", 1)
        denominator = float(den)
        if denominator == 0:
            raise ValueError("Fraction denominator cannot be zero")
        return float(num) / denominator
    return float(cleaned)


def _parse_weight_raw(weight_raw: str | None) -> tuple[float | None, str | None]:
    if not weight_raw:
        return None, None

    text = re.sub(r"\s+", " ", weight_raw.lower().strip())
    if _NEGATIVE_INPUT_RE.search(text):
        return None, None

    try:
        for pattern in (_SLASH_PACK_RE, _MULTI_X_RE, _PACK_OF_SUFFIX_RE, _PACK_OF_PREFIX_RE):
            match = pattern.search(text)
            if match:
                mult = float(match.group("mult"))
                amt = _parse_number(match.group("amt"))
                unit = match.group("unit").strip()
                return mult * amt, unit

        single = _SINGLE_RE.search(text)
        if single:
            amt = _parse_number(single.group("amt"))
            unit = single.group("unit").strip()
            return amt, unit
    except ValueError:
        return None, None

    return None, None


def parse_weight(weight_raw: str | None) -> tuple[float | None, str | None]:
    """Parse a raw size string into `(total_amount, matched_unit)`.

    Handles single values, `N x M unit`, `N ct / M unit`, fractional values such as
    `1/2 gal`, and `M unit (Pack of N)` expressions.
    """
    raw_amount, unit = _parse_weight_raw(weight_raw)
    if raw_amount is None or unit is None:
        return None, None
    return round(raw_amount, 4), unit


def _convert_to_standard_raw(
    amount: float | None, unit: str | None
) -> tuple[float | None, BaseUnit | None]:
    valid_amount = _valid_positive(amount)
    if valid_amount is None or unit is None:
        return None, None

    if unit in UNIT_TO_GRAMS:
        return valid_amount * UNIT_TO_GRAMS[unit], "g"
    if unit in UNIT_TO_ML:
        return valid_amount * UNIT_TO_ML[unit], "ml"
    if unit in UNIT_TO_COUNT:
        return valid_amount * UNIT_TO_COUNT[unit], "ct"
    return None, None


def convert_to_standard(
    amount: float | None, unit: str | None
) -> tuple[float | None, BaseUnit | None]:
    """Convert `(amount, unit)` to canonical base storage units (`g`, `ml`, or `ct`)."""
    raw_norm, base_unit = _convert_to_standard_raw(amount, unit)
    if raw_norm is None or base_unit is None:
        return None, None
    return round(raw_norm, 4), base_unit


def derive_display_unit_price(
    price: float | None, weight_normalized: float | None, base_unit: BaseUnit | None
) -> tuple[float | None, str | None]:
    """Derive human-facing unit price (`$/oz`, `$/ml`, or `$/count`) from base storage."""
    valid_price = _valid_positive(price)
    valid_weight = _valid_positive(weight_normalized)
    if valid_price is None or valid_weight is None or base_unit is None:
        return None, None

    if base_unit == "g":
        oz = valid_weight / GRAMS_PER_OZ
        return round(valid_price / oz, 4), "$/oz"
    if base_unit == "ml":
        return round(valid_price / valid_weight, 6), "$/ml"
    return round(valid_price / valid_weight, 4), "$/count"


def normalize(weight_raw: str | None, price: float | None) -> NormalizedMeasurement:
    """Normalize a raw package string and shelf price into base and display metrics."""
    raw_amount, unit = _parse_weight_raw(weight_raw)
    amount = round(raw_amount, 4) if raw_amount is not None else None
    raw_normalized, base_unit = _convert_to_standard_raw(raw_amount, unit)
    normalized = round(raw_normalized, 4) if raw_normalized is not None else None
    valid_price = _valid_positive(price)

    if raw_normalized is not None and valid_price is not None and raw_normalized > 0:
        multiplier = 1.0 if base_unit == "ct" else 100.0
        price_per_100 = round((valid_price / raw_normalized) * multiplier, 4)
    else:
        price_per_100 = None

    display_price, display_label = derive_display_unit_price(valid_price, raw_normalized, base_unit)
    return NormalizedMeasurement(
        raw_text=weight_raw or "",
        parsed_amount=amount,
        parsed_unit=unit,
        weight_normalized=normalized,
        base_unit=base_unit,
        price_per_100_base=price_per_100,
        display_unit_price=display_price,
        display_unit_label=display_label,
    )
