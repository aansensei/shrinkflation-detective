"""Multi-form package size parser and cross-form comparison for USDA FDC records."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Literal

from services.streaming.unit_normalizer import (
    _NEGATIVE_INPUT_RE,
    UNIT_TO_COUNT,
    UNIT_TO_GRAMS,
    UNIT_TO_ML,
    BaseUnit,
    _parse_number,
    convert_to_standard,
)

FDC_UNIT_ALIASES: dict[str, str] = {
    "onz": "oz",
    "ozs": "oz",
    "lbr": "lb",
    "grm": "g",
    "gr": "g",
    "gm": "g",
    "gms": "g",
    "kgm": "kg",
    "kgs": "kg",
    "oza": "fl oz",
    "fl.oz.": "fl oz",
    "fl.oz": "fl oz",
    "fluid oz": "fl oz",
    "fluid ozs": "fl oz",
    "mlt": "ml",
    "ltr": "l",
    "gll": "gal",
    "qts": "qt",
    "pts": "pt",
    "ea": "ct",
    "each": "ct",
    "h87": "ct",
    "1n": "ct",
    "pieces": "ct",
    "piece": "ct",
    "pcs": "ct",
    "pc": "ct",
    "pouches": "ct",
    "pouch": "ct",
    "cups": "ct",
    "packets": "ct",
    "packet": "ct",
    "boxes": "ct",
    "box": "ct",
    "sachets": "ct",
    "sachet": "ct",
    "slices": "ct",
    "slice": "ct",
    "capsules": "ct",
    "capsule": "ct",
}

FDC_UNIT_TO_GRAMS: dict[str, float] = {
    **UNIT_TO_GRAMS,
    **{k: UNIT_TO_GRAMS[v] for k, v in FDC_UNIT_ALIASES.items() if v in UNIT_TO_GRAMS},
}
FDC_UNIT_TO_ML: dict[str, float] = {
    **UNIT_TO_ML,
    **{k: UNIT_TO_ML[v] for k, v in FDC_UNIT_ALIASES.items() if v in UNIT_TO_ML},
}
FDC_UNIT_TO_COUNT: dict[str, float] = {
    **UNIT_TO_COUNT,
    **{k: UNIT_TO_COUNT[v] for k, v in FDC_UNIT_ALIASES.items() if v in UNIT_TO_COUNT},
}

METRIC_UNITS: frozenset[str] = frozenset(
    {
        "g",
        "gram",
        "grams",
        "grm",
        "gr",
        "gm",
        "gms",
        "kg",
        "kilogram",
        "kilograms",
        "kgm",
        "kgs",
        "ml",
        "milliliter",
        "milliliters",
        "mlt",
        "l",
        "liter",
        "liters",
        "litre",
        "litres",
        "ltr",
    }
)

ALL_FDC_UNITS: list[str] = sorted(
    set(FDC_UNIT_TO_ML) | set(FDC_UNIT_TO_GRAMS) | set(FDC_UNIT_TO_COUNT),
    key=len,
    reverse=True,
)
PHYSICAL_FDC_UNITS: list[str] = sorted(
    set(FDC_UNIT_TO_ML) | set(FDC_UNIT_TO_GRAMS),
    key=len,
    reverse=True,
)
COUNT_FDC_UNITS: list[str] = sorted(set(FDC_UNIT_TO_COUNT), key=len, reverse=True)

_NUM = r"(?:\d+/\d+|\d+\.\d+|\.\d+|\d+)"
_NUM_GUARD = r"(?<![\d.\-])(?<!\d/)(?<!\d[eE])(?<!\d[eE][+\-])"
_UNIT_BOUNDARY = r"(?=$|[^a-z])"
_ALL_UNITS_RE = "|".join(re.escape(u) for u in ALL_FDC_UNITS)
_PHYS_UNITS_RE = "|".join(re.escape(u) for u in PHYSICAL_FDC_UNITS)
_COUNT_UNITS_RE = "|".join(re.escape(u) for u in COUNT_FDC_UNITS)

_COMPOUND_LB_OZ_RE = re.compile(
    rf"{_NUM_GUARD}(?P<lb>\d+(?:\.\d+)?|\.\d+)\s*(?:pounds?|lbs?|lbr)\s*"
    rf"(?:(?P<sep>/)\s*|\s+)"
    rf"(?P<oz>\d+(?:\.\d+)?|\.\d+)\s*(?:ounces?|ozs?|onz){_UNIT_BOUNDARY}"
)
_COMPOUND_VOLUME_RE = re.compile(
    rf"{_NUM_GUARD}(?P<big>\d+(?:\.\d+)?|\.\d+)\s*(?P<unit>quarts?|qts?|pints?|pts?)\s*"
    rf"(?:(?P<sep>/)\s*|\s+)"
    rf"(?P<floz>\d+(?:\.\d+)?|\.\d+)\s*(?:fl\.?\s*ozs?|fluid\s+ozs?|oza){_UNIT_BOUNDARY}"
)
_MULTI_X_RE = re.compile(
    rf"{_NUM_GUARD}(?P<mult>\d+(?:\.\d+)?|\.\d+)\s*[x\u00d7]\s*{_NUM_GUARD}"
    rf"(?P<amt>{_NUM})\s*(?P<unit>{_ALL_UNITS_RE}){_UNIT_BOUNDARY}"
)
_SLASH_PACK_RE = re.compile(
    rf"{_NUM_GUARD}(?P<mult>\d+(?:\.\d+)?|\.\d+)\s*(?:{_COUNT_UNITS_RE})\s*/\s*{_NUM_GUARD}"
    rf"(?P<amt>{_NUM})\s*(?P<unit>{_PHYS_UNITS_RE}){_UNIT_BOUNDARY}"
)
_PACK_WORD_PREFIX_RE = re.compile(
    rf"{_NUM_GUARD}(?P<mult>\d+)\s*(?:{_COUNT_UNITS_RE})\s*(?:of\s*|[-,:x]\s*|\s+)\s*"
    rf"{_NUM_GUARD}(?P<amt>{_NUM})\s*(?P<unit>{_PHYS_UNITS_RE}){_UNIT_BOUNDARY}"
)
_PACK_OF_SUFFIX_RE = re.compile(
    rf"{_NUM_GUARD}(?P<amt>{_NUM})\s*(?P<unit>{_PHYS_UNITS_RE}){_UNIT_BOUNDARY}"
    rf"\s*[\(\-,:\s]*(?:pack\s+of|pk\s+of)\s*{_NUM_GUARD}(?P<mult>\d+)\s*\)?"
)
_PACK_OF_PREFIX_RE = re.compile(
    rf"(?:pack\s+of|pk\s+of)\s*{_NUM_GUARD}(?P<mult>\d+)\s*[\(\-,:\s]*"
    rf"{_NUM_GUARD}(?P<amt>{_NUM})\s*(?P<unit>{_PHYS_UNITS_RE}){_UNIT_BOUNDARY}"
)
_PAREN_PACK_RE = re.compile(
    rf"{_NUM_GUARD}(?P<mult>\d+)\s*\(\s*{_NUM_GUARD}(?P<amt>{_NUM})\s*"
    rf"(?P<unit>{_PHYS_UNITS_RE}){_UNIT_BOUNDARY}\s*\)(?:\s*(?:{_COUNT_UNITS_RE}){_UNIT_BOUNDARY})?"
)
_SINGLE_RE = re.compile(
    rf"{_NUM_GUARD}(?P<amt>{_NUM})\s*(?P<unit>{_ALL_UNITS_RE}){_UNIT_BOUNDARY}"
)

_WORD_NUMBERS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bhalf\s+gallon\b"), "0.5 gallon"),
    (re.compile(r"\bhalf\s+gal\b"), "0.5 gal"),
    (re.compile(r"\bone\s+gallon\b"), "1 gallon"),
    (re.compile(r"\bone\s+quart\b"), "1 quart"),
    (re.compile(r"\bone\s+pint\b"), "1 pint"),
)

_MIXED_FRACTION_RE = re.compile(r"(?<![\d./])(\d+)[ -]([1-9])/(2|3|4|8|16)(?=\s*[a-z])")

Direction = Literal["reduction", "enlargement"]


@dataclass(frozen=True)
class SizeCandidate:
    """Single parsed candidate representation of a package size string."""

    value: float
    base_unit: BaseUnit
    raw_fragment: str
    is_metric: bool


@dataclass(frozen=True)
class SizeComparison:
    """Result of comparing two package size strings under cross-form rules."""

    comparable: bool
    changed: bool
    before_value: float | None
    after_value: float | None
    base_unit: BaseUnit | None
    pct_change: float | None
    direction: Direction | None
    reason: str


def _convert_fdc_unit(amount: float, unit: str) -> tuple[float | None, BaseUnit | None]:
    if not math.isfinite(amount) or amount <= 0:
        return None, None
    canonical = FDC_UNIT_ALIASES.get(unit, unit)
    return convert_to_standard(amount, canonical)


def _mask_span(buffer: list[str], start: int, end: int) -> None:
    for idx in range(start, end):
        buffer[idx] = " "


def _join_mixed_fraction(match: re.Match[str]) -> str:
    """Rewrite `8 1/2` as `8.5` so the whole amount stays attached to its unit."""
    whole, top, bottom = (int(part) for part in match.groups())
    return f"{whole + top / bottom:g}" if top < bottom else match.group(0)


def _preprocess_text(weight_raw: str) -> str:
    text = re.sub(r"\s+", " ", weight_raw.lower().strip())
    # One or two trailing digits denote a decimal; three-digit groups denote thousands.
    text = re.sub(r"(?<![\d,])(\d+),(\d{1,2})(?![\d,])", r"\1.\2", text)
    text = re.sub(
        r"(?<![\d,])\d{1,3}(?:,\d{3})+(?![\d,])",
        lambda match: match.group(0).replace(",", ""),
        text,
    )
    text = re.sub(r"(\d+)\s+/\s+(\d+)", r"\1/\2", text)
    text = _MIXED_FRACTION_RE.sub(_join_mixed_fraction, text)
    for pattern, repl in _WORD_NUMBERS:
        text = pattern.sub(repl, text)
    return text


def parse_size_candidates(weight_raw: str | None) -> list[SizeCandidate]:
    """Extract all valid positive `(value, base_unit)` candidates from `weight_raw`.

    Handles compound pound-ounce and quart or pint plus fluid ounce forms,
    multipacks, slash/parenthesis dual-unit declarations, GS1 unit codes, and
    count-only declarations.
    """
    if not weight_raw or not weight_raw.strip():
        return []

    text = _preprocess_text(weight_raw)
    if _NEGATIVE_INPUT_RE.search(text):
        return []

    chars = list(text)
    candidates: list[SizeCandidate] = []

    for match in _COMPOUND_LB_OZ_RE.finditer(text):
        lb_val = float(match.group("lb"))
        oz_val = float(match.group("oz"))
        has_slash = match.group("sep") is not None
        if lb_val <= 0 or oz_val <= 0:
            continue
        # Slash-separated `1 LB / 16 OZ` states two equivalent forms, whereas
        # `1 LB / 4 OZ` (or `1 LB 4 OZ`) represents a compound 20 oz package.
        rel_lb_oz_diff = abs(lb_val * 16.0 - oz_val) / (lb_val * 16.0)
        if not has_slash or (oz_val < 16.0 and rel_lb_oz_diff > 0.05):
            grams = (lb_val * 16.0 + oz_val) * FDC_UNIT_TO_GRAMS["oz"]
            candidates.append(
                SizeCandidate(
                    value=round(grams, 4),
                    base_unit="g",
                    raw_fragment=match.group(0).strip(),
                    is_metric=False,
                )
            )
            _mask_span(chars, match.start(), match.end())

    for match in _COMPOUND_VOLUME_RE.finditer(text):
        big_val = float(match.group("big"))
        floz_val = float(match.group("floz"))
        per_big = 32.0 if match.group("unit").startswith("q") else 16.0
        if big_val <= 0 or floz_val <= 0:
            continue
        # `1 QT/32 FL OZ` states two equivalent forms, whereas `1 QT/1.8 FL OZ`
        # is one compound 33.8 fl oz package.
        rel_diff = abs(big_val * per_big - floz_val) / (big_val * per_big)
        if match.group("sep") is None or (floz_val < per_big and rel_diff > 0.05):
            millilitres = (big_val * per_big + floz_val) * FDC_UNIT_TO_ML["fl oz"]
            candidates.append(
                SizeCandidate(
                    value=round(millilitres, 4),
                    base_unit="ml",
                    raw_fragment=match.group(0).strip(),
                    is_metric=False,
                )
            )
            _mask_span(chars, match.start(), match.end())

    remaining = "".join(chars)
    for pattern in (
        _SLASH_PACK_RE,
        _MULTI_X_RE,
        _PACK_WORD_PREFIX_RE,
        _PACK_OF_SUFFIX_RE,
        _PACK_OF_PREFIX_RE,
        _PAREN_PACK_RE,
    ):
        for match in pattern.finditer(remaining):
            try:
                mult = float(match.group("mult"))
                amt = _parse_number(match.group("amt"))
            except ValueError:
                continue
            unit = match.group("unit").strip()
            total_value, base_unit = _convert_fdc_unit(mult * amt, unit)
            if total_value is not None and base_unit is not None:
                candidates.append(
                    SizeCandidate(
                        value=round(total_value, 4),
                        base_unit=base_unit,
                        raw_fragment=match.group(0).strip(),
                        is_metric=unit in METRIC_UNITS,
                    )
                )
                _mask_span(chars, match.start(), match.end())
        remaining = "".join(chars)

    for match in _SINGLE_RE.finditer(remaining):
        try:
            amt = _parse_number(match.group("amt"))
        except ValueError:
            continue
        unit = match.group("unit").strip()
        total_value, base_unit = _convert_fdc_unit(amt, unit)
        if total_value is not None and base_unit is not None:
            candidates.append(
                SizeCandidate(
                    value=round(total_value, 4),
                    base_unit=base_unit,
                    raw_fragment=match.group(0).strip(),
                    is_metric=unit in METRIC_UNITS,
                )
            )

    deduped: list[SizeCandidate] = []
    seen: set[tuple[float, BaseUnit, bool]] = set()
    for cand in candidates:
        key = (round(cand.value, 6), cand.base_unit, cand.is_metric)
        if key not in seen:
            seen.add(key)
            deduped.append(cand)
    return deduped


def parse_all_sizes(weight_raw: str | None) -> list[tuple[float, BaseUnit]]:
    """Return deduplicated `(value_in_base_unit, base_unit)` candidate pairs."""
    out: list[tuple[float, BaseUnit]] = []
    seen: set[tuple[float, BaseUnit]] = set()
    for cand in parse_size_candidates(weight_raw):
        key = (cand.value, cand.base_unit)
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def compare_package_sizes(
    before_raw: str | None,
    after_raw: str | None,
    *,
    min_change_pct: float = 0.02,
    max_change_pct: float | None = None,
) -> SizeComparison:
    """Compare two package size strings across all written candidate forms.

    A size change is detected only when NO written form of `after_raw` matches
    any written form of `before_raw` in the same comparable base unit within
    `min_change_pct`. Shared physical units (`g`, `ml`) take precedence over
    count (`ct`) when both sides declare physical weight or volume.
    """
    before_cands = parse_size_candidates(before_raw)
    after_cands = parse_size_candidates(after_raw)
    if not before_cands or not after_cands:
        return SizeComparison(
            comparable=False,
            changed=False,
            before_value=None,
            after_value=None,
            base_unit=None,
            pct_change=None,
            direction=None,
            reason="unparseable",
        )

    shared_units = {b.base_unit for b in before_cands} & {a.base_unit for a in after_cands}
    if not shared_units:
        return SizeComparison(
            comparable=False,
            changed=False,
            before_value=None,
            after_value=None,
            base_unit=None,
            pct_change=None,
            direction=None,
            reason="incompatible_units",
        )

    physical_shared = shared_units & {"g", "ml"}
    active_units = physical_shared if physical_shared else shared_units

    pairs: list[tuple[SizeCandidate, SizeCandidate]] = [
        (b, a)
        for b in before_cands
        for a in after_cands
        if b.base_unit == a.base_unit and b.base_unit in active_units
    ]

    for b, a in pairs:
        rel_diff = abs(a.value - b.value) / b.value
        if rel_diff < min_change_pct:
            return SizeComparison(
                comparable=True,
                changed=False,
                before_value=b.value,
                after_value=a.value,
                base_unit=b.base_unit,
                pct_change=(a.value - b.value) / b.value,
                direction=None,
                reason="no_change_within_tolerance",
            )

    def _pair_rank(pair: tuple[SizeCandidate, SizeCandidate]) -> tuple[int, int, int, float]:
        b, a = pair
        unit_rank = 0 if b.base_unit in ("g", "ml") else 1
        both_metric = 0 if (b.is_metric and a.is_metric) else 1
        any_metric = 0 if (b.is_metric or a.is_metric) else 1
        rel_diff = abs(a.value - b.value) / b.value
        return (unit_rank, both_metric, any_metric, rel_diff)

    best_b, best_a = min(pairs, key=_pair_rank)
    pct_change = (best_a.value - best_b.value) / best_b.value
    abs_pct = abs(pct_change)
    direction: Direction = "reduction" if pct_change < 0 else "enlargement"

    if max_change_pct is not None and abs_pct > max_change_pct:
        return SizeComparison(
            comparable=True,
            changed=False,
            before_value=best_b.value,
            after_value=best_a.value,
            base_unit=best_b.base_unit,
            pct_change=pct_change,
            direction=direction,
            reason="above_max_change_pct",
        )

    return SizeComparison(
        comparable=True,
        changed=True,
        before_value=best_b.value,
        after_value=best_a.value,
        base_unit=best_b.base_unit,
        pct_change=pct_change,
        direction=direction,
        reason="changed",
    )
