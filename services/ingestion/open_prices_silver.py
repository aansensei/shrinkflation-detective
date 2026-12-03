"""Read-only, quality-flagged Open Prices observations with collection provenance."""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sqlite3
from collections import Counter
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from services.ingestion.open_prices import BASE_URL, LICENSE_URL
from services.ml.macro_bridge.interface import ensure_utc


class PriceObservation(BaseModel):
    """A provider price date is distinct from the time this snapshot became available."""

    model_config = ConfigDict(frozen=True)

    provider_id: int
    product_code: str | None
    product_id: int | None
    category_tag: str | None
    location_id: int | None
    currency: str | None
    price: Decimal | None
    price_without_discount: Decimal | None
    price_is_discounted: bool | None
    price_date: date | None
    available_at: datetime | None
    price_basis: Literal["package", "kg", "l", "unit", "unknown"]
    unit_price: Decimal | None
    base_unit: Literal["g", "ml", "ct"] | None
    duplicate_of: int | None
    quality_flags: tuple[str, ...]
    source_snapshot_sha256: str
    source_url: str
    license: str
    license_url: str = LICENSE_URL
    is_synthetic: Literal[False] = False

    @property
    def eligible_for_price_history(self) -> bool:
        return not (set(self.quality_flags) - {"historical_quantity_unverified"})


def _amount(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount > 0 else None


def _identity(value: Any) -> int | None:
    return value if type(value) is int and value > 0 else None


def normalize_price(
    record: dict[str, Any], snapshot: str, metadata: dict[str, Any], as_of: datetime
) -> PriceObservation:
    """Retain defective rows with flags, without consulting current product metadata.

    Only the price record's explicit per-kg, per-liter or per-unit basis permits
    normalization. A packaged product with no basis remains a shelf-price record.
    Snapshot download time is a conservative availability bound for this export,
    not a claim that historical revisions were known on their observation dates.
    """
    cutoff = ensure_utc(as_of)
    flags: list[str] = []
    amount = _amount(record.get("price"))
    if amount is None:
        flags.append("invalid_price")
    price_date = None
    try:
        raw_date = record.get("date")
        if not isinstance(raw_date, str):
            raise ValueError("Missing date")
        price_date = date.fromisoformat(raw_date)
        if raw_date != price_date.isoformat():
            raise ValueError("Noncanonical date")
    except (ValueError, TypeError):
        price_date = None
        flags.append("invalid_date")
    if price_date is not None:
        if price_date > cutoff.date():
            flags.append("future_date")
        if price_date < date(2000, 1, 1):
            flags.append("pre_2000_date")
    available_at = None
    try:
        available_at = ensure_utc(datetime.fromisoformat(metadata["downloaded_at"]))
    except (KeyError, ValueError, TypeError):
        flags.append("invalid_availability")
    if available_at is not None and available_at > cutoff:
        flags.append("future_availability")
    currency = record.get("currency")
    if not isinstance(currency, str) or re.fullmatch(r"[A-Z]{3}", currency) is None:
        currency = None
        flags.append("invalid_currency")
    location_id = _identity(record.get("location_id"))
    if location_id is None:
        flags.append("missing_location")
    product_code = record.get("product_code") or None
    category = record.get("category_tag") or None
    if record.get("type") == "PRODUCT":
        if not product_code:
            flags.append("missing_product_code")
    elif record.get("type") == "CATEGORY":
        if not category:
            flags.append("missing_category")
    else:
        flags.append("invalid_type")
    duplicate = _identity(record.get("duplicate_of"))
    if record.get("duplicate_of") is not None:
        flags.append("duplicate")
    basis: Literal["package", "kg", "l", "unit", "unknown"] = "unknown"
    unit: Literal["g", "ml", "ct"] | None = None
    unit_price = None
    raw_basis = record.get("price_per")
    if raw_basis in {"KILOGRAM", "LITER", "UNIT"}:
        if raw_basis == "KILOGRAM":
            basis, unit = "kg", "g"
        elif raw_basis == "LITER":
            basis, unit = "l", "ml"
        else:
            basis, unit = "unit", "ct"
        if amount is not None:
            unit_price = amount if unit == "ct" else amount / 1000
    elif raw_basis is None and record.get("type") == "PRODUCT":
        basis = "package"
        flags.append("historical_quantity_unverified")
    else:
        flags.append("unknown_price_basis")
    return PriceObservation(
        provider_id=record["id"], product_code=product_code,
        product_id=_identity(record.get("product_id")), category_tag=category,
        location_id=location_id, currency=currency, price=amount,
        price_without_discount=_amount(record.get("price_without_discount")),
        price_is_discounted=record.get("price_is_discounted"),
        price_date=price_date, available_at=available_at, price_basis=basis,
        unit_price=unit_price, base_unit=unit, duplicate_of=duplicate,
        quality_flags=tuple(flags), source_snapshot_sha256=snapshot,
        source_url=metadata.get("url", BASE_URL + "/prices.jsonl.gz"),
        license=metadata.get("license", "ODbL-1.0"),
    )


def iter_silver_observations(state: Path, as_of: datetime) -> Iterator[PriceObservation]:
    """Read active projected prices in a SQLite read transaction without altering state."""
    ensure_utc(as_of)
    with closing(sqlite3.connect(state.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        connection.execute("BEGIN")
        for payload, snapshot, metadata in connection.execute(
            "SELECT c.payload,c.snapshot,s.metadata FROM current_records c "
            "LEFT JOIN source_snapshots s ON s.kind=c.kind AND s.sha256=c.snapshot "
            "WHERE c.kind='prices' AND c.active=1 ORDER BY CAST(c.record_key AS INTEGER)"
        ):
            yield normalize_price(
                json.loads(payload), snapshot, json.loads(metadata) if metadata else {}, as_of
            )


def write_silver(state: Path, output: Path, as_of: datetime) -> dict[str, Any]:
    """Write labeled JSONL and quality counts to an ignored analytical output folder."""
    output.mkdir(parents=True, exist_ok=True)
    count = eligible = normalized = 0
    flags: Counter[str] = Counter()
    currencies: Counter[str] = Counter()
    with gzip.open(output / "observations.jsonl.gz", "wt", encoding="utf-8") as target:
        for row in iter_silver_observations(state, as_of):
            target.write(row.model_dump_json() + "\n")
            count += 1
            eligible += row.eligible_for_price_history
            normalized += row.eligible_for_price_history and row.unit_price is not None
            flags.update(row.quality_flags)
            currencies[row.currency or "unknown"] += 1
    report = {
        "schema_version": 1, "as_of": ensure_utc(as_of).isoformat(),
        "source": "Open Prices / Open Food Facts", "license": "ODbL-1.0",
        "license_url": LICENSE_URL, "is_synthetic": False, "rows": count,
        "eligible_price_history_rows": eligible, "eligible_normalized_rows": normalized,
        "quality_flag_counts": dict(sorted(flags.items())),
        "currency_counts": dict(sorted(currencies.items())),
        "quantity_time_basis": "No current package quantity is joined to historical prices",
    }
    (output / "quality_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path("data/open_prices/state.sqlite3"))
    parser.add_argument("--output", type=Path, default=Path("data/open_prices/silver"))
    parser.add_argument("--as-of", type=datetime.fromisoformat, default=datetime.now(UTC))
    args = parser.parse_args()
    print(json.dumps(write_silver(args.state, args.output, args.as_of), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
