"""Build a bounded public price snapshot from an unchanged local collection archive."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import heapq
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict

from services.ingestion.open_prices import (
    BASE_URL,
    LICENSE_URL,
    download_export,
    enforce_export_request,
)
from services.ingestion.open_prices_silver import normalize_price
from services.ingestion.web_history import PublicHistory, PublicReadiness, build_histories
from services.ml.forecast_feasibility import audit_observations, build_distribution_artifact
from services.ml.macro_bridge.interface import ensure_utc

_PICTOGRAPH = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\ufe0f\u20e3\u200d]")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.\w+")


class PublicPrice(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    barcode: str
    name: str
    image_url: str | None = None
    catalog_quantity: str | None = None
    brand: str | None
    location_id: int
    store: str | None
    city: str | None
    country: str
    currency: str
    price: Decimal
    observed_at: date
    available_at: datetime
    price_basis: Literal["package", "kg", "l", "unit", "unknown"]
    base_unit: Literal["g", "ml", "ct"] | None
    unit_price: Decimal | None
    discounted: bool | None
    snapshot_sha256: str


class CountryCoverage(BaseModel):
    code: str
    eligible: int
    published: int


class PublicCatalog(BaseModel):
    schema_version: Literal[1] = 1
    is_sample: Literal[False] = False
    source: str = "Open Prices / Open Food Facts"
    source_url: str = "https://prices.openfoodfacts.org/"
    export_url: str = BASE_URL + "/prices.jsonl.gz"
    license: str = "ODbL-1.0"
    license_url: str = LICENSE_URL
    generated_at: datetime
    source_observations: int
    eligible_observations: int
    per_country_limit: int
    total_limit: int
    selection: str = (
        "Newest eligible named product observations per country, with country-balanced caps"
    )
    label_time_basis: str = (
        "Labels, photos and package text reflect catalog metadata, "
        "never historical quantity evidence"
    )
    countries: list[CountryCoverage]
    observations: list[PublicPrice]
    history: PublicHistory
    readiness: PublicReadiness


def _label(value: object) -> str | None:
    """Normalize provider display labels without publishing pictographs or controls."""
    if not isinstance(value, str):
        return None
    text = " ".join(unicodedata.normalize("NFC", value).split())
    text = _PICTOGRAPH.sub("", text)
    text = re.sub(r"[\u2013\u2014]|(?<=\s)-(?=\s)", " ", text)
    text = "".join(char for char in text if unicodedata.category(char) not in {"Cc", "Cs"})
    return " ".join(text.split())[:200] or None


def _image_url(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        url = urlsplit(value)
        hosts = {
            f"images.open{project}facts.org"
            for project in ("food", "beauty", "petfood", "products")
        }
        if (
            url.scheme == "https"
            and url.hostname in hosts
            and url.username is None
            and url.password is None
            and url.port is None
            and not url.query
            and not url.fragment
            and url.path.startswith("/images/products/")
        ):
            return value
    except ValueError:
        pass
    return None


def _cached_product_images(
    db: sqlite3.Connection,
    cutoff: datetime,
    photo_metadata: dict[str, Any] | None = None,
) -> dict[str, tuple[str, str]]:
    """Read images from a verified cached export when an older projection omits them.

    The caller may provide a separately fetched public product export. This helper
    never modifies the ledger or downloads data. Photos are not historical packaging.
    """
    snapshots = [
        json.loads(row[0])
        for row in db.execute("SELECT metadata FROM source_snapshots WHERE kind='products'")
    ]
    if photo_metadata is not None:
        snapshots.insert(0, photo_metadata)
    snapshots.sort(key=lambda row: row.get("downloaded_at", ""), reverse=True)
    for metadata in snapshots:
        if (
            metadata.get("url") != BASE_URL + "/products.jsonl.gz"
            or metadata.get("license") != "ODbL-1.0"
        ):
            continue
        if ensure_utc(datetime.fromisoformat(metadata["downloaded_at"])) > cutoff:
            continue
        path = Path(metadata.get("path", ""))
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != metadata.get(
            "sha256"
        ):
            continue
        images = {}
        with gzip.open(path, "rt", encoding="utf-8") as source:
            for line in source:
                product = json.loads(line)
                image = _image_url(product.get("image_url"))
                if image:
                    images[str(product["id"])] = (str(product.get("code", "")), image)
        return images
    return {}


def build_catalog(
    state: Path,
    as_of: datetime,
    *,
    per_country: int = 200,
    limit: int = 5000,
    photo_metadata: dict[str, Any] | None = None,
) -> PublicCatalog:
    """Use silver eligibility and explicit price bases without inferring historical quantities.

    Selection is bounded by country before a round-robin global cap. Counts describe
    the full eligible input, while the public list is a disclosed, nonrandom subset.
    The existing ledger is opened read-only in a consistent SQLite transaction.
    """
    cutoff = ensure_utc(as_of)
    if per_country < 1 or limit < 1:
        raise ValueError("Publication limits must be positive")
    pools: dict[str, list[tuple[str, int, PublicPrice]]] = defaultdict(list)
    counts: Counter[str] = Counter()
    source_count = 0
    history_rows: list[PublicPrice] = []
    audit_rows = []
    with closing(sqlite3.connect(state.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        products = {
            key: json.loads(payload)
            for key, payload in db.execute(
                "SELECT record_key,payload FROM current_records WHERE kind='products' AND active=1"
            )
        }
        cached_images = (
            _cached_product_images(db, cutoff, photo_metadata)
            if photo_metadata is not None
            or not any(product.get("image_url") for product in products.values())
            else {}
        )
        locations = {
            key: json.loads(payload)
            for key, payload in db.execute(
                "SELECT record_key,payload FROM current_records WHERE kind='locations' AND active=1"
            )
        }
        query = (
            "SELECT c.payload,c.snapshot,s.metadata FROM current_records c "
            "LEFT JOIN source_snapshots s ON s.kind=c.kind AND s.sha256=c.snapshot "
            "WHERE c.kind='prices' AND c.active=1"
        )
        for payload, snapshot, metadata in db.execute(query):
            source_count += 1
            record = json.loads(payload)
            if record.get("type") != "PRODUCT":
                continue
            row = normalize_price(
                record,
                snapshot,
                json.loads(metadata) if metadata else {},
                cutoff,
            )
            audit_rows.append(row)
            if not row.eligible_for_price_history or row.license != "ODbL-1.0":
                continue
            product = products.get(str(row.product_id), {})
            location = locations.get(str(row.location_id), {})
            name = _label(record.get("product_name")) or _label(product.get("product_name"))
            country = location.get("osm_address_country_code")
            if (
                not name
                or not isinstance(country, str)
                or not re.fullmatch(r"[A-Za-z]{2}", country)
            ):
                continue
            country = country.upper()
            assert row.price is not None and row.product_code is not None
            assert row.location_id is not None and row.currency is not None
            assert row.price_date is not None and row.available_at is not None
            public = PublicPrice(
                id=row.provider_id,
                barcode=row.product_code,
                name=name,
                catalog_quantity=_label(product.get("quantity")),
                image_url=(
                    cached_images[str(row.product_id)][1]
                    if str(row.product_id) in cached_images
                    and cached_images[str(row.product_id)][0] == row.product_code
                    else None
                )
                or _image_url(product.get("image_url")),
                brand=_label(product.get("brands")),
                location_id=row.location_id,
                store=_label(location.get("osm_name")) or _label(location.get("osm_brand")),
                city=_label(location.get("osm_address_city")),
                country=country,
                currency=row.currency,
                price=row.price,
                observed_at=row.price_date,
                available_at=row.available_at,
                price_basis=row.price_basis,
                base_unit=row.base_unit,
                unit_price=row.unit_price,
                discounted=row.price_is_discounted,
                snapshot_sha256=snapshot,
            )
            # Crowdsourced labels can carry someone's address, so the whole observation is withheld.
            if any(
                label and _EMAIL.search(label)
                for label in (
                    public.name,
                    public.brand,
                    public.store,
                    public.city,
                    public.catalog_quantity,
                )
            ):
                continue
            counts[country] += 1
            history_rows.append(public)
            entry = (row.price_date.isoformat(), row.provider_id, public)
            heap = pools[country]
            if len(heap) < per_country:
                heapq.heappush(heap, entry)
            elif entry[:2] > heap[0][:2]:
                heapq.heapreplace(heap, entry)
    ranked = {country: sorted(heap, reverse=True) for country, heap in pools.items()}
    selected: list[PublicPrice] = []
    for rank in range(per_country):
        for country in sorted(ranked):
            if rank < len(ranked[country]) and len(selected) < limit:
                selected.append(ranked[country][rank][2])
        if len(selected) >= limit:
            break
    selected.sort(key=lambda row: (row.observed_at, row.id), reverse=True)
    published = Counter(row.country for row in selected)
    audit = audit_observations(audit_rows)
    readiness = PublicReadiness(
        decision=audit["real_training_gate"]["decision"],
        reasons=audit["real_training_gate"]["reasons"],
        series=audit["series"],
        unambiguous_series_dates=audit["unambiguous_series_dates"],
        conflicting_series_dates=audit["conflicting_series_dates"],
        complete_normalized_windows=audit["real_training_gate"]["complete_normalized_windows"],
        series_with_130_day_run=audit["series_with_130_day_run"],
        snapshot_availability_days=audit["snapshot_availability_days"],
    )
    return PublicCatalog(
        generated_at=cutoff,
        source_observations=source_count,
        eligible_observations=sum(counts.values()),
        per_country_limit=per_country,
        total_limit=limit,
        countries=[
            CountryCoverage(code=code, eligible=count, published=published[code])
            for code, count in sorted(counts.items())
        ],
        observations=selected,
        history=build_histories(history_rows),
        readiness=readiness,
    )


def write_catalog(
    state: Path,
    output: Path,
    as_of: datetime,
    *,
    per_country: int = 200,
    limit: int = 5000,
    photo_metadata: dict[str, Any] | None = None,
) -> PublicCatalog:
    """Atomically replace the derived snapshot while leaving source state unchanged."""
    if state.resolve() == output.resolve():
        raise ValueError("Public output must differ from the source archive")
    catalog = build_catalog(
        state, as_of, per_country=per_country, limit=limit, photo_metadata=photo_metadata
    )
    document = catalog.model_dump_json() + "\n"
    if len(document.encode("utf-8")) > 8 * 1024 * 1024:
        raise ValueError("Public snapshot exceeds the 8 MiB transfer budget")
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=output.parent, encoding="utf-8", delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(document)
    try:
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return catalog



def write_feasibility_distribution(
    state: Path, output: Path, catalog: PublicCatalog,
) -> None:
    """Keep the aggregate sidecar aligned with the catalog snapshot."""
    if output.resolve() == state.resolve():
        raise ValueError("Distribution output must differ from the source state")
    artifact = build_distribution_artifact(state, catalog.generated_at)
    for key in (
        "series", "unambiguous_series_dates", "conflicting_series_dates",
        "snapshot_availability_days",
    ):
        if artifact[key] != getattr(catalog.readiness, key):
            raise ValueError("Distribution does not match readiness snapshot")
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=output.parent, encoding="utf-8", delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(json.dumps(artifact, indent=2) + "\n")
    try:
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path("data/open_prices/state.sqlite3"))
    parser.add_argument(
        "--output", type=Path, default=Path("apps/web/public/data/open-prices.json")
    )
    parser.add_argument("--per-country", type=int, default=200)
    parser.add_argument("--limit", type=int, default=5000)
    parser.add_argument(
        "--refresh-photos",
        action="store_true",
        help="GET public product-photo metadata without changing the archive",
    )
    args = parser.parse_args()
    now = datetime.now(UTC)
    photo_metadata = None
    if args.refresh_photos:
        with httpx.Client(
            timeout=60,
            follow_redirects=False,
            event_hooks={"request": [enforce_export_request]},
            headers={"User-Agent": "shrinkflation-detective/0.1 (open data research)"},
        ) as client:
            photo_metadata = download_export(
                client, "products", Path("raw_data/open_data/photo_exports"), now
            )
    catalog = write_catalog(
        args.state,
        args.output,
        now,
        per_country=args.per_country,
        limit=args.limit,
        photo_metadata=photo_metadata,
    )
    write_feasibility_distribution(
        args.state, args.output.with_name("forecast-feasibility-distribution.json"), catalog,
    )
    print(f"Real observations: {len(catalog.observations)}. Output: {args.output.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
