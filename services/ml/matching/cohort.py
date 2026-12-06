"""Read-only extraction of a bounded market/category cohort from Open Prices SQLite."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal, cast

from services.ml.macro_bridge.interface import ensure_utc
from services.ml.matching.schema import CohortCoverage, CohortProduct
from services.streaming.unit_normalizer import convert_to_standard, parse_weight

DEFAULT_STATE_PATH = Path("data/open_prices/state.sqlite3")
DEFAULT_COHORT_DIR = Path("data/open_prices/matching")
COHORT_ID = "US:en:beverages"
COHORT_COUNTRY = "US"
COHORT_CATEGORY = "en:beverages"


def normalize_brand_key(brands_raw: str | None) -> str:
    """Normalize primary brand string for blocking while keeping raw brand intact."""
    if not brands_raw:
        return ""
    primary = brands_raw.split(",")[0].strip().casefold()
    return re.sub(r"[^a-z0-9]+", "", primary)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w", dir=path.parent, delete=False, encoding="utf-8", newline="\n"
        ) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _assign_family_ids(rows: list[CohortProduct]) -> dict[int, str]:
    """Assign family_id via connected components of normalized brand and 7-digit UPC prefix."""
    parent = {r.product_id: r.product_id for r in rows}

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    by_brand: dict[str, list[int]] = defaultdict(list)
    by_upc7: dict[str, list[int]] = defaultdict(list)

    for row in rows:
        pid = row.product_id
        if row.normalized_brand:
            by_brand[row.normalized_brand].append(pid)
        if len(row.code) >= 8 and row.code[:7].isdigit():
            by_upc7[row.code[:7]].append(pid)

    for group in list(by_brand.values()) + list(by_upc7.values()):
        if 2 <= len(group) <= 100:
            head = group[0]
            for member in group[1:]:
                union(head, member)

    return {pid: f"fam-{find(pid)}" for pid in parent}


def extract_us_beverages_cohort(
    state_path: Path = DEFAULT_STATE_PATH,
    *,
    as_of: datetime | None = None,
) -> tuple[list[CohortProduct], CohortCoverage]:
    """Extract named, branded US beverage products from active SQLite records read-only."""
    if not state_path.is_file():
        raise FileNotFoundError(f"State SQLite database not found: {state_path}")
    now_utc = ensure_utc(as_of) if as_of is not None else datetime.now(UTC)
    state_sha = _sha256_file(state_path)

    with closing(sqlite3.connect(state_path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        prod_snap_row = conn.execute(
            "SELECT sha256, metadata FROM source_snapshots WHERE kind='products' "
            "ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        prod_snap_sha = str(prod_snap_row[0]) if prod_snap_row else ("0" * 64)
        prod_available_at: datetime | None = None
        if prod_snap_row and prod_snap_row[1]:
            meta = json.loads(prod_snap_row[1])
            if isinstance(meta.get("downloaded_at"), str):
                prod_available_at = ensure_utc(datetime.fromisoformat(meta["downloaded_at"]))

        us_locations: set[int] = set()
        for key, payload_str in conn.execute(
            "SELECT record_key, payload FROM current_records WHERE kind='locations' AND active=1"
        ):
            loc = json.loads(payload_str)
            if loc.get("osm_address_country_code") == COHORT_COUNTRY:
                us_locations.add(int(key))

        price_counts: dict[int, int] = defaultdict(int)
        price_dates: dict[int, list[str]] = defaultdict(list)
        for (payload_str,) in conn.execute(
            "SELECT payload FROM current_records WHERE kind='prices' AND active=1"
        ):
            price_row = json.loads(payload_str)
            pid = price_row.get("product_id")
            lid = price_row.get("location_id")
            if not isinstance(pid, int) or not isinstance(lid, int) or lid not in us_locations:
                continue
            obs_date = price_row.get("date")
            price_counts[pid] += 1
            if isinstance(obs_date, str):
                price_dates[pid].append(obs_date)

        total_active_products = 0
        cohort_all = 0
        raw_candidates: list[CohortProduct] = []
        with_qty_raw = 0
        with_parsed_qty = 0

        for key, payload_str, snap_sha in conn.execute(
            "SELECT record_key, payload, snapshot FROM current_records "
            "WHERE kind='products' AND active=1 ORDER BY CAST(record_key AS INTEGER)"
        ):
            total_active_products += 1
            pid = int(key)
            if pid not in price_counts:
                continue
            prod = json.loads(payload_str)
            cats = tuple(str(c) for c in (prod.get("categories_tags") or []) if isinstance(c, str))
            if COHORT_CATEGORY not in cats:
                continue
            cohort_all += 1
            name = " ".join(str(prod.get("product_name") or "").split())
            brands = " ".join(str(prod.get("brands") or "").split())
            code = str(prod.get("code") or "").strip()
            if not name or not brands or not code:
                continue

            qty_raw = " ".join(str(prod.get("quantity") or "").split()) or None
            if qty_raw:
                with_qty_raw += 1
            parsed_amt, parsed_unit = parse_weight(qty_raw)
            norm_qty, base_unit_raw = convert_to_standard(parsed_amt, parsed_unit)
            base_unit = (
                cast(Literal["g", "ml", "ct"], base_unit_raw)
                if base_unit_raw in {"g", "ml", "ct"}
                else None
            )
            if norm_qty is not None and base_unit is not None:
                with_parsed_qty += 1

            dates = sorted(price_dates[pid])
            nb = normalize_brand_key(brands)
            raw_candidates.append(
                CohortProduct(
                    product_id=pid,
                    code=code,
                    product_name=name,
                    brands=brands,
                    normalized_brand=nb,
                    family_id="pending",
                    categories_tags=cats,
                    labels_tags=tuple(
                        str(x) for x in (prod.get("labels_tags") or []) if isinstance(x, str)
                    ),
                    quantity_raw=qty_raw,
                    product_quantity=(
                        float(prod["product_quantity"])
                        if isinstance(prod.get("product_quantity"), int | float)
                        and not isinstance(prod.get("product_quantity"), bool)
                        else None
                    ),
                    product_quantity_unit=(
                        str(prod["product_quantity_unit"])
                        if prod.get("product_quantity_unit") is not None
                        else None
                    ),
                    parsed_amount=parsed_amt,
                    parsed_unit=parsed_unit,
                    normalized_quantity=norm_qty,
                    base_unit=base_unit,
                    us_price_count=price_counts[pid],
                    first_observed_date=dates[0] if dates else None,
                    last_observed_date=dates[-1] if dates else None,
                    source=str(prod.get("source")) if prod.get("source") else None,
                    source_last_synced=(
                        str(prod.get("source_last_synced"))
                        if prod.get("source_last_synced")
                        else None
                    ),
                    snapshot_sha256=str(snap_sha),
                    available_at=prod_available_at,
                )
            )

    family_map = _assign_family_ids(raw_candidates)
    products = [
        row.model_copy(update={"family_id": family_map[row.product_id]})
        for row in raw_candidates
    ]

    coverage = CohortCoverage(
        cohort=COHORT_ID,
        country=COHORT_COUNTRY,
        category_tag=COHORT_CATEGORY,
        state_sha256=state_sha,
        extracted_at=now_utc,
        total_active_products=total_active_products,
        country_priced_products=len(price_counts),
        cohort_products_all=cohort_all,
        cohort_products_named_branded=len(products),
        distinct_normalized_brands=len(
            {p.normalized_brand for p in products if p.normalized_brand}
        ),
        distinct_families=len({p.family_id for p in products}),
        products_with_quantity_raw=with_qty_raw,
        products_with_parsed_quantity=with_parsed_qty,
        source_snapshot_sha256=prod_snap_sha,
        available_at=prod_available_at,
    )
    return products, coverage


def write_cohort_artifacts(
    products: list[CohortProduct],
    coverage: CohortCoverage,
    output_dir: Path = DEFAULT_COHORT_DIR,
) -> tuple[Path, Path]:
    """Write bounded cohort JSONL and coverage JSON under an ignored artifact directory."""
    cohort_path = output_dir / "us_beverages_cohort.jsonl"
    coverage_path = output_dir / "us_beverages_coverage.json"
    lines = [p.model_dump_json() for p in products]
    _write_text_atomic(cohort_path, ("\n".join(lines) + "\n") if lines else "")
    _write_text_atomic(coverage_path, coverage.model_dump_json(indent=2) + "\n")
    return cohort_path, coverage_path


def load_cohort_products(cohort_path: Path) -> list[CohortProduct]:
    """Load extracted CohortProduct records from JSONL."""
    products: list[CohortProduct] = []
    with cohort_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped:
                products.append(CohortProduct.model_validate_json(stripped))
    return products
