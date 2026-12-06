"""Canonical historical quantity-evidence contract, validator, matcher, and exporter."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.parse import urlsplit

DEFAULT_REGISTRY_PATH = Path("apps/web/src/data/quantity_evidence.v1.json")
DEFAULT_EXPORT_PATH = Path("apps/web/public/data/quantity-evidence.json")

# Exact conversion factors consistent with apps/web/src/lib/shopping.ts.
UNIT_SPECS: dict[str, tuple[str | None, Decimal | None, bool]] = {
    "g": ("g", Decimal("1"), False),
    "kg": ("g", Decimal("1000"), False),
    "oz": ("g", Decimal("28.349523125"), False),
    "lb": ("g", Decimal("453.59237"), False),
    "ml": ("ml", Decimal("1"), False),
    "l": ("ml", Decimal("1000"), False),
    "us_fl_oz": ("ml", Decimal("29.5735295625"), False),
    "ambiguous_fl_oz": (None, None, False),
    "count": ("ct", Decimal("1"), True),
    "ct": ("ct", Decimal("1"), True),
    "sheet": ("sheet", Decimal("1"), True),
    "roll": ("roll", Decimal("1"), True),
}

VALID_PRECISIONS = frozenset({"exact_date", "month", "year", "unknown"})
VALID_REVIEW_STATUSES = frozenset(
    {"prior_manual_review", "fresh_source_checked", "structural_only"}
)
VALID_RETAILER_SCOPES = frozenset({"named_retailer", "unknown_retailer"})

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,79}$")
_BARCODE_RE = re.compile(r"^\d{1,32}$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_MARKET_RE = re.compile(r"^[A-Z]{2,8}$")
_EXACT_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
_YEAR_RE = re.compile(r"^\d{4}$")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_DECIMAL_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")


class QuantityEvidenceError(ValueError):
    """Raised when quantity-evidence input or export violates the contract."""


def _is_safe_text(value: object, *, required: bool = True, max_len: int = 240) -> str | None:
    if value is None:
        if required:
            raise QuantityEvidenceError("Required text field is missing")
        return None
    if not isinstance(value, str):
        raise QuantityEvidenceError("Text field must be a string")
    if _CONTROL_RE.search(value):
        raise QuantityEvidenceError("Text field contains forbidden control characters")
    cleaned = value.strip()
    if required and not cleaned:
        raise QuantityEvidenceError("Required text field cannot be blank")
    if len(cleaned) > max_len:
        raise QuantityEvidenceError(f"Text field exceeds {max_len} characters")
    return cleaned or None


def _parse_positive_decimal(value: object, field_name: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise QuantityEvidenceError(f"{field_name} must be a positive finite decimal")
    if not isinstance(value, (str, int, float, Decimal)):
        raise QuantityEvidenceError(f"{field_name} must be numeric or a decimal string")
    if not _DECIMAL_RE.fullmatch(str(value).strip()):
        raise QuantityEvidenceError(f"{field_name} must use decimal notation")
    try:
        dec = Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise QuantityEvidenceError(f"{field_name} is not a valid decimal") from exc
    if not dec.is_finite() or not math.isfinite(float(dec)) or float(dec) <= 0:
        raise QuantityEvidenceError(f"{field_name} must be finite and strictly positive")
    return dec


def _parse_packs(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1 or value > 10000:
        raise QuantityEvidenceError("packs must be an integer between 1 and 10000")
    return value


def _validate_https_url(value: object) -> str:
    text = _is_safe_text(value, required=True, max_len=500)
    assert text is not None
    parsed = urlsplit(text)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise QuantityEvidenceError("Source URL must be HTTPS without credentials")
    return text


def _validate_period(raw: object, field_name: str) -> dict[str, str | None]:
    if not isinstance(raw, dict):
        raise QuantityEvidenceError(f"{field_name} must be an object with precision and value")
    precision = raw.get("precision")
    value = raw.get("value")
    if precision not in VALID_PRECISIONS:
        raise QuantityEvidenceError(f"{field_name}.precision is invalid: {precision!r}")
    if precision == "unknown":
        if value is not None:
            raise QuantityEvidenceError(
                f"{field_name}.value must be null when precision is unknown"
            )
        return {"precision": "unknown", "value": None}
    if not isinstance(value, str):
        raise QuantityEvidenceError(
            f"{field_name}.value must be a string for precision {precision}"
        )
    cleaned = value.strip()
    if precision == "exact_date":
        if not _EXACT_DATE_RE.fullmatch(cleaned):
            raise QuantityEvidenceError(f"{field_name}.value must be YYYY-MM-DD: {cleaned}")
        try:
            parsed = date.fromisoformat(cleaned)
        except ValueError as exc:
            raise QuantityEvidenceError(f"{field_name}.value is not a real calendar date") from exc
        if parsed.year < 1900:
            raise QuantityEvidenceError(f"{field_name}.value year must be >= 1900")
    elif precision == "month":
        if not _MONTH_RE.fullmatch(cleaned):
            raise QuantityEvidenceError(f"{field_name}.value must be YYYY-MM: {cleaned}")
        year, month = int(cleaned[:4]), int(cleaned[5:7])
        if year < 1900 or not (1 <= month <= 12):
            raise QuantityEvidenceError(f"{field_name}.value has invalid year/month")
    elif precision == "year":
        if not _YEAR_RE.fullmatch(cleaned):
            raise QuantityEvidenceError(f"{field_name}.value must be YYYY: {cleaned}")
        if int(cleaned) < 1900:
            raise QuantityEvidenceError(f"{field_name}.value year must be >= 1900")
    return {"precision": precision, "value": cleaned}


def _period_bounds(period: dict[str, str | None]) -> tuple[date, date] | None:
    precision = period["precision"]
    val = period["value"]
    if precision == "unknown" or val is None:
        return None
    if precision == "exact_date":
        d = date.fromisoformat(val)
        return (d, d)
    if precision == "month":
        y, m = int(val[:4]), int(val[5:7])
        start = date(y, m, 1)
        end = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
        return (start, date.fromordinal(end.toordinal() - 1))
    if precision == "year":
        y = int(val)
        return (date(y, 1, 1), date(y, 12, 31))
    return None


def _check_temporal_consistency(
    before_period: dict[str, str | None],
    after_period: dict[str, str | None],
) -> None:
    b_bounds = _period_bounds(before_period)
    a_bounds = _period_bounds(after_period)
    if b_bounds is None or a_bounds is None:
        return
    b_start, b_end = b_bounds
    a_start, a_end = a_bounds
    if before_period["precision"] == "exact_date" and after_period["precision"] == "exact_date":
        if b_start >= a_start:
            raise QuantityEvidenceError(
                f"Contradictory exact dates: before ({b_start}) must precede after ({a_start})"
            )
    elif b_start > a_end:
        raise QuantityEvidenceError(
            f"Contradictory temporal periods: before ({before_period['value']}) "
            f"cannot be later than after ({after_period['value']})"
        )


def _validate_available_at(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise QuantityEvidenceError("source.available_at must be an ISO-8601 UTC timestamp or null")
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise QuantityEvidenceError(f"Invalid source.available_at timestamp: {text}") from exc
    if parsed.tzinfo is None:
        raise QuantityEvidenceError("source.available_at must include timezone offset or Z")
    return text


def _validate_side(raw: object, side_name: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise QuantityEvidenceError(f"{side_name} must be an object")
    raw_label = _is_safe_text(raw.get("raw_quantity_label"), required=True, max_len=120)
    unit = raw.get("unit")
    if not isinstance(unit, str) or unit not in UNIT_SPECS:
        raise QuantityEvidenceError(f"{side_name}.unit is unsupported: {unit!r}")
    dimension, factor, whole_only = UNIT_SPECS[unit]
    quantity = _parse_positive_decimal(raw.get("quantity"), f"{side_name}.quantity")
    if whole_only and quantity != quantity.to_integral_value():
        raise QuantityEvidenceError(f"{side_name}.quantity must be a whole number for unit {unit}")
    packs = _parse_packs(raw.get("packs", 1))

    raw_price = raw.get("price")
    raw_currency = raw.get("currency")
    if raw_price is None and raw_currency is None:
        price: Decimal | None = None
        currency: str | None = None
    elif raw_price is not None and raw_currency is not None:
        price = _parse_positive_decimal(raw_price, f"{side_name}.price")
        if not isinstance(raw_currency, str) or not _CURRENCY_RE.fullmatch(raw_currency):
            raise QuantityEvidenceError(f"{side_name}.currency must be a 3-letter uppercase code")
        currency = raw_currency
    else:
        raise QuantityEvidenceError(
            f"{side_name}.price and {side_name}.currency must both be set or both be null"
        )

    observed_period = _validate_period(raw.get("observed_period"), f"{side_name}.observed_period")
    total_normalized = (quantity * Decimal(packs) * factor) if factor is not None else None
    per = 100 if dimension in ("g", "ml") else (1 if dimension is not None else None)
    unit_price = (
        (price / total_normalized * Decimal(per))
        if (price is not None and total_normalized is not None and per is not None)
        else None
    )
    for derived in (total_normalized, unit_price):
        if derived is not None and (not math.isfinite(float(derived)) or float(derived) <= 0):
            raise QuantityEvidenceError(f"{side_name} exceeds supported numeric precision")

    return {
        "raw_quantity_label": raw_label,
        "quantity": str(quantity),
        "unit": unit,
        "packs": packs,
        "dimension": dimension,
        "total_normalized": _decimal_str(total_normalized)
        if total_normalized is not None
        else None,
        "price": str(price) if price is not None else None,
        "currency": currency,
        "unit_price_basis": per,
        "unit_price": str(unit_price) if unit_price is not None else None,
        "observed_period": observed_period,
        "_decimal_total": total_normalized,
        "_decimal_price": price,
    }


def _decimal_str(value: Decimal) -> str:
    normalized = value.normalize()
    text = format(normalized, "f")
    return "0" if text in ("-0", "-0.0") else text


def evaluate_case(raw_case: object) -> dict[str, Any]:
    """Validate one canonical quantity-evidence record and compute eligibility outcomes."""
    if not isinstance(raw_case, dict):
        raise QuantityEvidenceError("Each case entry must be an object")

    case_id = raw_case.get("id")
    if not isinstance(case_id, str) or not _ID_RE.fullmatch(case_id):
        raise QuantityEvidenceError(f"Invalid case id: {case_id!r}")

    product = raw_case.get("product")
    if not isinstance(product, dict):
        raise QuantityEvidenceError(f"{case_id}: product must be an object")
    name = _is_safe_text(product.get("name"), required=True, max_len=160)
    brand = _is_safe_text(product.get("brand"), required=True, max_len=120)
    variant = _is_safe_text(product.get("variant"), required=False, max_len=120)
    market = product.get("market")
    if not isinstance(market, str) or not _MARKET_RE.fullmatch(market):
        raise QuantityEvidenceError(f"{case_id}: product.market must be uppercase letters")

    barcode = product.get("barcode")
    barcode_confirmed = product.get("barcode_confirmed")
    if not isinstance(barcode_confirmed, bool):
        raise QuantityEvidenceError(f"{case_id}: product.barcode_confirmed must be a boolean")
    if barcode is None:
        if barcode_confirmed:
            raise QuantityEvidenceError(
                f"{case_id}: barcode_confirmed cannot be true when barcode is null"
            )
    else:
        if not isinstance(barcode, str) or not _BARCODE_RE.fullmatch(barcode):
            raise QuantityEvidenceError(
                f"{case_id}: product.barcode must be digits only (preserving leading zeros)"
            )

    retailer = _is_safe_text(product.get("retailer"), required=False, max_len=120)
    location_id = product.get("location_id")
    if location_id is not None and (type(location_id) is not int or location_id < 1):
        raise QuantityEvidenceError(f"{case_id}: location_id must be a positive integer or null")
    retailer_scope = product.get("retailer_scope")
    if retailer_scope not in VALID_RETAILER_SCOPES:
        raise QuantityEvidenceError(f"{case_id}: invalid retailer_scope {retailer_scope!r}")
    if retailer_scope == "named_retailer" and not retailer:
        raise QuantityEvidenceError(f"{case_id}: named_retailer scope requires a retailer name")
    if retailer_scope == "unknown_retailer" and retailer:
        raise QuantityEvidenceError(f"{case_id}: unknown_retailer scope must have retailer=null")

    declared_order = raw_case.get("declared_order", "before_then_after")
    if declared_order != "before_then_after":
        raise QuantityEvidenceError(f"{case_id}: unsupported declared_order {declared_order!r}")

    before = _validate_side(raw_case.get("before"), f"{case_id}.before")
    after = _validate_side(raw_case.get("after"), f"{case_id}.after")
    _check_temporal_consistency(before["observed_period"], after["observed_period"])

    source = raw_case.get("source")
    if not isinstance(source, dict):
        raise QuantityEvidenceError(f"{case_id}: source must be an object")
    publisher = _is_safe_text(source.get("publisher"), required=True, max_len=160)
    url = _validate_https_url(source.get("url"))
    locator = _is_safe_text(source.get("locator"), required=True, max_len=240)
    published = _validate_period(source.get("published"), f"{case_id}.source.published")
    available_at = _validate_available_at(source.get("available_at"))

    review = raw_case.get("review")
    if not isinstance(review, dict):
        raise QuantityEvidenceError(f"{case_id}: review must be an object")
    review_status = review.get("status")
    if review_status not in VALID_REVIEW_STATUSES:
        raise QuantityEvidenceError(f"{case_id}: invalid review.status {review_status!r}")
    reviewed_on = _is_safe_text(review.get("reviewed_on"), required=True, max_len=32)
    assert reviewed_on is not None
    if not _EXACT_DATE_RE.fullmatch(reviewed_on):
        raise QuantityEvidenceError(f"{case_id}: review.reviewed_on must be YYYY-MM-DD")
    date.fromisoformat(reviewed_on)
    claims = review.get("verified_claims")
    if (
        not isinstance(claims, list)
        or not claims
        or not all(isinstance(c, str) and c.strip() for c in claims)
    ):
        raise QuantityEvidenceError(f"{case_id}: review.verified_claims must be a non-empty list")

    # 1. Historical source comparison eligibility and unrounded Decimal decomposition.
    hist_reasons: list[str] = []
    if before["unit"] == "ambiguous_fl_oz" or after["unit"] == "ambiguous_fl_oz":
        hist_reasons.append("ambiguous_fluid_ounce")
    elif before["dimension"] != after["dimension"]:
        hist_reasons.append("incompatible_dimension")

    if before["_decimal_price"] is None or after["_decimal_price"] is None:
        hist_reasons.append("missing_price_pair")
    elif before["currency"] != after["currency"]:
        hist_reasons.append("different_currency")

    if not hist_reasons:
        b_total: Decimal = before["_decimal_total"]
        a_total: Decimal = after["_decimal_total"]
        b_price: Decimal = before["_decimal_price"]
        a_price: Decimal = after["_decimal_price"]
        qty_pct = (a_total / b_total - Decimal(1)) * Decimal(100)
        price_pct = (a_price / b_price - Decimal(1)) * Decimal(100)
        unit_pct = ((a_price / a_total) / (b_price / b_total) - Decimal(1)) * Decimal(100)
        if not all(math.isfinite(float(value)) for value in (qty_pct, price_pct, unit_pct)):
            raise QuantityEvidenceError("Comparison exceeds supported numeric precision")
        historical_comparison: dict[str, Any] = {
            "status": "ready",
            "reasons": [],
            "dimension": before["dimension"],
            "currency": before["currency"],
            "unit_price_basis": before["unit_price_basis"],
            "quantity_change_pct": _decimal_str(qty_pct),
            "shelf_price_change_pct": _decimal_str(price_pct),
            "unit_cost_change_pct": _decimal_str(unit_pct),
        }
    else:
        historical_comparison = {
            "status": "not_ready",
            "reasons": hist_reasons,
            "dimension": before["dimension"] if before["dimension"] == after["dimension"] else None,
            "currency": before["currency"] if before["currency"] == after["currency"] else None,
            "unit_price_basis": None,
            "quantity_change_pct": None,
            "shelf_price_change_pct": None,
            "unit_cost_change_pct": None,
        }

    # 2. Exact dated observation join eligibility (strictly separate from shelf comparison).
    join_reasons: list[str] = []
    if not barcode_confirmed or not barcode:
        join_reasons.append("unconfirmed_barcode")
    if retailer_scope != "named_retailer" or not retailer:
        join_reasons.append("unknown_retailer")
    if location_id is None:
        join_reasons.append("unknown_location")
    if before["observed_period"]["precision"] != "exact_date":
        join_reasons.append("missing_exact_before_date")
    if after["observed_period"]["precision"] != "exact_date":
        join_reasons.append("missing_exact_after_date")
    if before["unit"] == "ambiguous_fl_oz" or after["unit"] == "ambiguous_fl_oz":
        join_reasons.append("ambiguous_fluid_ounce")
    elif before["dimension"] != after["dimension"]:
        join_reasons.append("incompatible_dimension")
    if before["currency"] and after["currency"] and before["currency"] != after["currency"]:
        join_reasons.append("different_currency")
    if before["price"] is None or after["price"] is None:
        join_reasons.append("missing_price_pair")

    exact_observation_join = {
        "status": "eligible" if not join_reasons else "blocked",
        "reasons": join_reasons,
    }

    # Strip internal Decimal helper keys before returning serializable representation.
    clean_before = {k: v for k, v in before.items() if not k.startswith("_")}
    clean_after = {k: v for k, v in after.items() if not k.startswith("_")}

    out: dict[str, Any] = {
        "id": case_id,
        "product": {
            "name": name,
            "brand": brand,
            "variant": variant,
            "market": market,
            "barcode": barcode,
            "barcode_confirmed": barcode_confirmed,
            "retailer": retailer,
            "retailer_scope": retailer_scope,
            "location_id": location_id,
        },
        "declared_order": declared_order,
        "before": clean_before,
        "after": clean_after,
        "source": {
            "publisher": publisher,
            "url": url,
            "locator": locator,
            "published": published,
            "available_at": available_at,
        },
        "review": {
            "status": review_status,
            "reviewed_on": reviewed_on,
            "verified_claims": list(claims),
        },
        "eligibility": {
            "historical_comparison": historical_comparison,
            "exact_observation_join": exact_observation_join,
            "point_in_time_availability": {
                "has_available_at": available_at is not None,
                "available_at": available_at,
            },
        },
    }
    if "presentation" in raw_case and isinstance(raw_case["presentation"], dict):
        out["presentation"] = dict(raw_case["presentation"])
    return out


def validate_registry_payload(
    payload: object,
    *,
    registry_sha256: str | None = None,
) -> dict[str, Any]:
    """Validate a complete quantity-evidence registry document."""
    if not isinstance(payload, dict):
        raise QuantityEvidenceError("Registry payload must be a JSON object")
    if type(payload.get("schema_version")) is not int or payload.get("schema_version") != 1:
        raise QuantityEvidenceError("Registry schema_version must be 1")
    is_synthetic = payload.get("is_synthetic")
    if not isinstance(is_synthetic, bool):
        raise QuantityEvidenceError("Registry is_synthetic must be a boolean")
    raw_cases = payload.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        raise QuantityEvidenceError("Registry cases must be a non-empty list")

    seen_ids: set[str] = set()
    evaluated_cases: list[dict[str, Any]] = []
    for raw_case in raw_cases:
        evaluated = evaluate_case(raw_case)
        if not is_synthetic and evaluated["review"]["status"] == "structural_only":
            evaluated["eligibility"]["exact_observation_join"]["status"] = "blocked"
            evaluated["eligibility"]["exact_observation_join"]["reasons"].append(
                "unreviewed_evidence"
            )
        cid = evaluated["id"]
        if cid in seen_ids:
            raise QuantityEvidenceError(f"Duplicate quantity-evidence case id: {cid}")
        seen_ids.add(cid)
        evaluated_cases.append(evaluated)

    return {
        "schema_version": 1,
        "registry_kind": payload.get("registry_kind", "curated_historical_quantity_evidence"),
        "is_synthetic": is_synthetic,
        "registry_sha256": registry_sha256,
        "case_count": len(evaluated_cases),
        "historical_ready_count": sum(
            c["eligibility"]["historical_comparison"]["status"] == "ready" for c in evaluated_cases
        ),
        "exact_join_eligible_count": sum(
            c["eligibility"]["exact_observation_join"]["status"] == "eligible"
            for c in evaluated_cases
        ),
        "cases": evaluated_cases,
    }


def load_and_validate_registry(registry_path: Path = DEFAULT_REGISTRY_PATH) -> dict[str, Any]:
    """Read and validate the canonical quantity-evidence JSON registry read-only."""
    if not registry_path.is_file():
        raise QuantityEvidenceError(f"Quantity-evidence registry not found: {registry_path}")
    raw_bytes = registry_path.read_bytes()
    digest = hashlib.sha256(raw_bytes).hexdigest()
    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise QuantityEvidenceError(f"Malformed JSON in {registry_path}") from exc
    return validate_registry_payload(payload, registry_sha256=digest)


def _norm_store(value: str | None) -> str:
    return " ".join((value or "").strip().lower().split())


def match_evidence_to_histories(
    validated_registry: dict[str, Any],
    series_list: list[dict[str, Any]],
    *,
    allow_synthetic: bool = False,
) -> dict[str, Any]:
    """Conservatively match eligible exact-date quantity evidence to public price histories.

    Never joins by product name, never crosses stores or currencies, never backfills
    broad report periods onto arbitrary dates, and rejects conflicting quantity evidence
    on the same (series, date).
    """
    is_synthetic = bool(validated_registry.get("is_synthetic", False))
    if is_synthetic and not allow_synthetic:
        raise QuantityEvidenceError(
            "Synthetic quantity-evidence fixtures cannot match real public histories"
        )

    blocked_cases: list[dict[str, Any]] = []
    eligible_cases: list[dict[str, Any]] = []
    for case in validated_registry["cases"]:
        join_info = case["eligibility"]["exact_observation_join"]
        if join_info["status"] == "eligible":
            eligible_cases.append(case)
        else:
            blocked_cases.append({"case_id": case["id"], "reasons": list(join_info["reasons"])})

    # Index eligible cases by exact (barcode, normalized_store).
    by_identity: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for case in eligible_cases:
        key = (case["product"]["barcode"], _norm_store(case["product"]["retailer"]))
        by_identity[key].append(case)

    matched_series: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []

    for series in series_list:
        barcode = str(series.get("barcode") or "").strip()
        store = _norm_store(series.get("store"))
        currency = str(series.get("currency") or "")
        if not barcode or not store:
            continue
        candidates = by_identity.get((barcode, store), [])
        if not candidates:
            continue

        points_by_date: dict[str, dict[str, Any]] = {
            str(pt["observed_at"]): pt for pt in series.get("points", []) if pt.get("observed_at")
        }

        # Check all matching cases for this series and detect any same-date quantity disagreement.
        per_date_quantities: dict[str, set[tuple[str, str]]] = defaultdict(set)
        valid_matches: list[dict[str, Any]] = []

        for case in sorted(candidates, key=lambda c: c["id"]):
            market = case["product"]["market"]
            expected_country = "GB" if market == "UK" else market
            country = series.get("country")
            if country == "UK":
                country = "GB"
            if (
                country != expected_country
                or series.get("location_id") != case["product"]["location_id"]
                or series.get("price_basis") != "package"
            ):
                continue
            case_currency = case["before"]["currency"]
            if case_currency and case_currency != currency:
                continue
            b_date = case["before"]["observed_period"]["value"]
            a_date = case["after"]["observed_period"]["value"]
            if b_date not in points_by_date or a_date not in points_by_date:
                continue
            consistent_prices = True
            for side, observed_day in ((case["before"], b_date), (case["after"], a_date)):
                try:
                    observed_prices = {
                        _parse_positive_decimal(point.get("price"), "history.price")
                        for point in series.get("points", [])
                        if point.get("observed_at") == observed_day
                    }
                    consistent_prices = consistent_prices and observed_prices == {
                        Decimal(side["price"])
                    }
                except QuantityEvidenceError:
                    consistent_prices = False
            if not consistent_prices:
                continue
            per_date_quantities[b_date].add(
                (case["before"]["dimension"], case["before"]["total_normalized"])
            )
            per_date_quantities[a_date].add(
                (case["after"]["dimension"], case["after"]["total_normalized"])
            )
            valid_matches.append(case)

        if not valid_matches:
            continue

        series_conflict_dates = [
            d for d, vals in sorted(per_date_quantities.items()) if len(vals) > 1
        ]
        if series_conflict_dates:
            conflicts.append(
                {
                    "series_id": series.get("id"),
                    "barcode": barcode,
                    "store": series.get("store"),
                    "conflicting_dates": series_conflict_dates,
                    "case_ids": [c["id"] for c in valid_matches],
                }
            )
            continue

        # Deduplicate deterministically by (before_date, after_date, normalized values).
        deduped: list[dict[str, Any]] = []
        seen_signatures: set[tuple[str, str, str, str, str]] = set()
        for case in valid_matches:
            sig = (
                case["before"]["observed_period"]["value"],
                case["after"]["observed_period"]["value"],
                case["before"]["dimension"],
                case["before"]["total_normalized"],
                case["after"]["total_normalized"],
            )
            if sig in seen_signatures:
                continue
            seen_signatures.add(sig)
            deduped.append(case)

        for case in deduped:
            matched_series.append(
                {
                    "series_id": series.get("id"),
                    "barcode": barcode,
                    "store": series.get("store"),
                    "currency": currency,
                    "case_id": case["id"],
                    "before_date": case["before"]["observed_period"]["value"],
                    "after_date": case["after"]["observed_period"]["value"],
                    "dimension": case["before"]["dimension"],
                    "before_total_normalized": case["before"]["total_normalized"],
                    "after_total_normalized": case["after"]["total_normalized"],
                    "source_available_at": case["source"]["available_at"],
                }
            )

    return {
        "schema_version": 1,
        "evaluated_series_count": len(series_list),
        "eligible_case_count": len(eligible_cases),
        "matched_series_count": len({m["series_id"] for m in matched_series}),
        "matched_pair_count": len(matched_series),
        "unmatched_series_count": len(series_list) - len({m["series_id"] for m in matched_series}),
        "conflict_count": len(conflicts),
        "matched_series": matched_series,
        "conflicts": conflicts,
        "blocked_cases": blocked_cases,
    }


def _ensure_distinct_paths(output_path: Path, forbidden: list[Path | None]) -> None:
    target = output_path.resolve()
    if target.suffix.lower() in {".sqlite", ".sqlite3", ".db"}:
        raise QuantityEvidenceError("Export output path must not target a SQLite database file")
    for other in forbidden:
        if other is not None and target == other.resolve():
            raise QuantityEvidenceError(f"Export output path must differ from input path: {other}")


def _build_quantity_evidence(
    *,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    snapshot_path: Path | None = None,
    allow_synthetic: bool = False,
) -> dict[str, Any]:
    validated = load_and_validate_registry(registry_path)
    if validated["is_synthetic"] and not allow_synthetic:
        raise QuantityEvidenceError("Synthetic registries cannot be exported as public evidence")

    match_report: dict[str, Any] | None = None
    snapshot_sha256: str | None = None
    if snapshot_path is not None:
        if not snapshot_path.is_file():
            raise QuantityEvidenceError(f"Snapshot file not found for matching: {snapshot_path}")
        snapshot_bytes = snapshot_path.read_bytes()
        snapshot_sha256 = hashlib.sha256(snapshot_bytes).hexdigest()
        snapshot_doc = json.loads(snapshot_bytes.decode("utf-8"))
        if not isinstance(snapshot_doc, dict) or not isinstance(snapshot_doc.get("history"), dict):
            raise QuantityEvidenceError("Snapshot must contain a history object")
        series = snapshot_doc.get("history", {}).get("series", [])
        if not isinstance(series, list):
            raise QuantityEvidenceError("Snapshot history.series must be a list")
        match_report = match_evidence_to_histories(
            validated, series, allow_synthetic=allow_synthetic
        )

    return {
        **validated,
        "snapshot_sha256": snapshot_sha256,
        "matching": match_report,
    }


def export_quantity_evidence(
    *,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    output_path: Path = DEFAULT_EXPORT_PATH,
    snapshot_path: Path | None = None,
    allow_synthetic: bool = False,
) -> dict[str, Any]:
    """Validate canonical evidence, bind its matching result to input bytes, and write JSON."""
    _ensure_distinct_paths(output_path, [registry_path, snapshot_path])
    artifact = _build_quantity_evidence(
        registry_path=registry_path,
        snapshot_path=snapshot_path,
        allow_synthetic=allow_synthetic,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(artifact, indent=2, ensure_ascii=False) + "\n"
    with NamedTemporaryFile(
        mode="w", dir=output_path.parent, encoding="utf-8", delete=False
    ) as handle:
        tmp = Path(handle.name)
        handle.write(rendered)
    try:
        tmp.replace(output_path)
    finally:
        tmp.unlink(missing_ok=True)

    return artifact


def verify_exported_quantity_evidence(
    exported_path: Path,
    *,
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    deployed_path: Path | None = None,
    snapshot_path: Path | None = None,
) -> dict[str, Any]:
    """Verify exported and deployed quantity-evidence JSON bytes and registry SHA-256."""
    if not exported_path.is_file():
        raise QuantityEvidenceError(f"Exported quantity-evidence artifact missing: {exported_path}")
    exported_bytes = exported_path.read_bytes()
    if deployed_path is not None and (
        not deployed_path.is_file() or deployed_path.read_bytes() != exported_bytes
    ):
        raise QuantityEvidenceError(
            "Deployed quantity-evidence artifact does not match exported bytes"
        )
    try:
        artifact = json.loads(exported_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise QuantityEvidenceError(
            "Exported quantity-evidence artifact is malformed JSON"
        ) from exc

    if not isinstance(artifact, dict) or artifact.get("schema_version") != 1:
        raise QuantityEvidenceError(
            "Exported quantity-evidence artifact has invalid schema_version"
        )
    expected = _build_quantity_evidence(registry_path=registry_path, snapshot_path=snapshot_path)
    if artifact.get("is_synthetic") is not False:
        raise QuantityEvidenceError("Public quantity-evidence artifact must not be synthetic")
    if artifact.get("registry_sha256") != expected["registry_sha256"]:
        raise QuantityEvidenceError(
            "Exported quantity-evidence registry_sha256 does not match canonical registry"
        )
    if artifact.get("case_count") != expected["case_count"]:
        raise QuantityEvidenceError("Exported quantity-evidence case_count mismatch")
    if artifact != expected:
        raise QuantityEvidenceError(
            "Exported quantity evidence differs from canonical facts or snapshot matching"
        )
    return artifact


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_EXPORT_PATH)
    parser.add_argument("--snapshot", type=Path, default=None)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args(argv)

    if args.validate_only:
        validated = load_and_validate_registry(args.registry)
        print(
            f"Validated {validated['case_count']} quantity-evidence cases "
            f"({validated['historical_ready_count']} shelf-ready, "
            f"{validated['exact_join_eligible_count']} exact-join eligible, "
            f"registry sha256 {validated['registry_sha256'][:12]})."
        )
        return 0

    artifact = export_quantity_evidence(
        registry_path=args.registry,
        output_path=args.output,
        snapshot_path=args.snapshot,
    )
    matched = (artifact.get("matching") or {}).get("matched_series_count", 0)
    print(
        f"Exported {artifact['case_count']} quantity-evidence cases "
        f"({artifact['historical_ready_count']} shelf-ready, "
        f"{matched} exact-matched histories) to {args.output}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
