"""Immutable read-only cohort capture ledger and content-addressed version store."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator

from services.ml.macro_bridge.interface import ensure_utc
from services.ml.matching.cohort import (
    COHORT_CATEGORY,
    COHORT_COUNTRY,
    COHORT_ID,
    DEFAULT_STATE_PATH,
    _assign_family_ids,
    _sha256_file,
    _write_text_atomic,
    normalize_brand_key,
)
from services.ml.matching.schema import CohortProduct
from services.streaming.unit_normalizer import convert_to_standard, parse_weight

DEFAULT_CAPTURE_DIR = Path("data/open_prices/matching/captures")
OPEN_PRICES_SOURCE = "Open Prices / Open Food Facts"
OPEN_PRICES_LICENSE: Literal["ODbL-1.0"] = "ODbL-1.0"


class CaptureConsistencyError(ValueError):
    """Raised when source SQLite mutates during capture or the capture ledger is inconsistent."""

    def __init__(self, code: str = "inconsistent_source_read", message: str | None = None) -> None:
        super().__init__(message or code)
        self.code = code


def _canonical_sha256(payload: object) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _parse_optional_utc(raw: object) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    dt = datetime.fromisoformat(raw.strip())
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def compute_product_content_sha256(
    *,
    product_id: int,
    code: str,
    product_name: str,
    brands: str,
    normalized_brand: str,
    family_id: str,
    categories_tags: tuple[str, ...],
    labels_tags: tuple[str, ...],
    quantity_raw: str | None,
    product_quantity: float | None,
    product_quantity_unit: str | None,
    parsed_amount: float | None,
    parsed_unit: str | None,
    normalized_quantity: float | None,
    base_unit: Literal["g", "ml", "ct"] | None,
    us_price_count: int,
    first_observed_date: str | None,
    last_observed_date: str | None,
    source: str | None,
    source_url: str,
    license_name: str = OPEN_PRICES_LICENSE,
) -> str:
    """Compute a deterministic content hash over product facts, excluding volatile clocks."""
    fact_payload = {
        "product_id": product_id,
        "code": code,
        "product_name": product_name,
        "brands": brands,
        "normalized_brand": normalized_brand,
        "family_id": family_id,
        "categories_tags": list(categories_tags),
        "labels_tags": list(labels_tags),
        "quantity_raw": quantity_raw,
        "product_quantity": product_quantity,
        "product_quantity_unit": product_quantity_unit,
        "parsed_amount": parsed_amount,
        "parsed_unit": parsed_unit,
        "normalized_quantity": normalized_quantity,
        "base_unit": base_unit,
        "us_price_count": us_price_count,
        "first_observed_date": first_observed_date,
        "last_observed_date": last_observed_date,
        "source": source,
        "source_url": source_url,
        "license": license_name,
    }
    return _canonical_sha256(fact_payload)


class RetentionPolicy(BaseModel):
    """Bounded storage retention limits for capture manifests and product versions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_capture_manifests: int = Field(default=90, ge=1)
    max_versions_per_product: int = Field(default=16, ge=1)
    max_total_versions: int = Field(default=50000, ge=1)
    coverage_start_at: datetime | None = None

    @field_validator("coverage_start_at")
    @classmethod
    def _require_tz(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return ensure_utc(value)


class CapturedProductVersion(BaseModel):
    """Immutable content-addressed product snapshot stored in product_versions.jsonl."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    product_id: int = Field(ge=1)
    code: str = Field(min_length=1)
    product_name: str = Field(min_length=1)
    brands: str = Field(min_length=1)
    normalized_brand: str
    family_id: str
    categories_tags: tuple[str, ...] = ()
    labels_tags: tuple[str, ...] = ()
    quantity_raw: str | None = None
    product_quantity: float | None = None
    product_quantity_unit: str | None = None
    parsed_amount: float | None = None
    parsed_unit: str | None = None
    normalized_quantity: float | None = None
    base_unit: Literal["g", "ml", "ct"] | None = None
    us_price_count: int = Field(ge=1)
    first_observed_date: str | None = None
    last_observed_date: str | None = None
    source: str | None = None
    source_url: str = Field(min_length=1)
    license: Literal["ODbL-1.0"] = "ODbL-1.0"
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_last_synced: str | None = None
    source_provider_last_modified: str | None = None
    source_fetched_at: datetime | None = None
    first_known_available_at: datetime | None = None
    first_captured_at: datetime
    last_captured_at: datetime

    @field_validator(
        "source_fetched_at",
        "first_known_available_at",
        "first_captured_at",
        "last_captured_at",
    )
    @classmethod
    def _require_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return ensure_utc(value)

    def version_key(self) -> str:
        return f"{self.product_id}:{self.content_sha256}"

    def compute_content_sha256(self) -> str:
        return compute_product_content_sha256(
            product_id=self.product_id,
            code=self.code,
            product_name=self.product_name,
            brands=self.brands,
            normalized_brand=self.normalized_brand,
            family_id=self.family_id,
            categories_tags=self.categories_tags,
            labels_tags=self.labels_tags,
            quantity_raw=self.quantity_raw,
            product_quantity=self.product_quantity,
            product_quantity_unit=self.product_quantity_unit,
            parsed_amount=self.parsed_amount,
            parsed_unit=self.parsed_unit,
            normalized_quantity=self.normalized_quantity,
            base_unit=self.base_unit,
            us_price_count=self.us_price_count,
            first_observed_date=self.first_observed_date,
            last_observed_date=self.last_observed_date,
            source=self.source,
            source_url=self.source_url,
            license_name=self.license,
        )

    def to_cohort_product(self) -> CohortProduct:
        """Convert a captured version into a CohortProduct using non-fabricated availability."""
        return CohortProduct(
            product_id=self.product_id,
            code=self.code,
            product_name=self.product_name,
            brands=self.brands,
            normalized_brand=self.normalized_brand,
            family_id=self.family_id,
            categories_tags=self.categories_tags,
            labels_tags=self.labels_tags,
            quantity_raw=self.quantity_raw,
            product_quantity=self.product_quantity,
            product_quantity_unit=self.product_quantity_unit,
            parsed_amount=self.parsed_amount,
            parsed_unit=self.parsed_unit,
            normalized_quantity=self.normalized_quantity,
            base_unit=self.base_unit,
            us_price_count=self.us_price_count,
            first_observed_date=self.first_observed_date,
            last_observed_date=self.last_observed_date,
            source=self.source,
            source_last_synced=self.source_last_synced,
            snapshot_sha256=self.snapshot_sha256,
            available_at=self.first_known_available_at,
        )


class CaptureManifest(BaseModel):
    """Append-only manifest describing a single consistent SQLite cohort capture."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    capture_id: str = Field(min_length=4, max_length=120)
    cohort: str = Field(min_length=1)
    country: str = Field(min_length=2)
    category_tag: str = Field(min_length=1)
    source: str = OPEN_PRICES_SOURCE
    license: Literal["ODbL-1.0"] = "ODbL-1.0"
    captured_at: datetime
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_fetched_at: datetime | None = None
    source_provider_last_modified: str | None = None
    cohort_content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    total_active_products: int = Field(ge=0)
    country_priced_products: int = Field(ge=0)
    cohort_products_all: int = Field(ge=0)
    cohort_products_named_branded: int = Field(ge=0)
    distinct_normalized_brands: int = Field(ge=0)
    distinct_families: int = Field(ge=0)
    products_with_quantity_raw: int = Field(ge=0)
    products_with_parsed_quantity: int = Field(ge=0)
    product_version_keys: tuple[str, ...]

    @field_validator("captured_at", "source_fetched_at")
    @classmethod
    def _require_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return ensure_utc(value)

    def capture_sha256(self) -> str:
        """Compute canonical SHA-256 over the manifest payload."""
        payload = self.model_dump(mode="json")
        payload["captured_at"] = self.captured_at.astimezone(UTC).isoformat()
        payload["source_fetched_at"] = (
            self.source_fetched_at.astimezone(UTC).isoformat()
            if self.source_fetched_at is not None
            else None
        )
        return _canonical_sha256(payload)


class LatestCapturePointer(BaseModel):
    """Pointer file recording the latest valid capture manifest ID and digest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    capture_id: str = Field(min_length=4, max_length=120)
    capture_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    cohort_content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    captured_at: datetime
    source_fetched_at: datetime | None = None

    @field_validator("captured_at", "source_fetched_at")
    @classmethod
    def _require_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return ensure_utc(value)


class QuantityMetadataChangeCandidate(BaseModel):
    """Quantity metadata change across retained versions; never a verified shrinkflation claim."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    product_id: int = Field(ge=1)
    code: str = Field(min_length=1)
    product_name: str = Field(min_length=1)
    brands: str = Field(min_length=1)
    status: Literal["metadata_change_candidate"] = "metadata_change_candidate"
    is_verified_shrinkflation: Literal[False] = False
    previous_content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    current_content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    previous_quantity_raw: str | None = None
    current_quantity_raw: str | None = None
    previous_normalized_quantity: float | None = None
    current_normalized_quantity: float | None = None
    previous_base_unit: Literal["g", "ml", "ct"] | None = None
    current_base_unit: Literal["g", "ml", "ct"] | None = None
    previous_captured_at: datetime
    current_captured_at: datetime
    previous_source_fetched_at: datetime | None = None
    current_source_fetched_at: datetime | None = None
    note: str = (
        "Catalog quantity metadata changed across captures; requires independent verification "
        "before any shrinkflation claim."
    )


class CaptureResult(BaseModel):
    """Summary returned after capturing or replaying a SQLite cohort snapshot."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    manifest: CaptureManifest
    capture_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    idempotent_replay: bool
    new_versions_added: int = Field(ge=0)
    total_retained_versions: int = Field(ge=0)
    total_retained_manifests: int = Field(ge=0)
    quantity_change_candidates: tuple[QuantityMetadataChangeCandidate, ...] = ()


def _versions_path(capture_dir: Path) -> Path:
    return capture_dir / "product_versions.jsonl"


def _manifests_path(capture_dir: Path) -> Path:
    return capture_dir / "capture_manifests.jsonl"


def _latest_path(capture_dir: Path) -> Path:
    return capture_dir / "latest_capture.json"


def _load_versions(capture_dir: Path) -> list[CapturedProductVersion]:
    path = _versions_path(capture_dir)
    if not path.is_file():
        return []
    versions: list[CapturedProductVersion] = []
    seen_keys: set[str] = set()
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            try:
                version = CapturedProductVersion.model_validate_json(stripped)
            except Exception as exc:
                raise CaptureConsistencyError(
                    "corrupted_capture_ledger",
                    f"Invalid product version record at line {line_no}: {exc}",
                ) from exc
            if version.content_sha256 != version.compute_content_sha256():
                raise CaptureConsistencyError(
                    "corrupted_capture_ledger",
                    f"Product version {version.version_key()} failed content_sha256 check",
                )
            key = version.version_key()
            if key in seen_keys:
                raise CaptureConsistencyError(
                    "corrupted_capture_ledger",
                    f"Duplicate product version key {key} in {path}",
                )
            seen_keys.add(key)
            versions.append(version)
    return versions


def _load_manifests(capture_dir: Path) -> list[CaptureManifest]:
    path = _manifests_path(capture_dir)
    if not path.is_file():
        return []
    manifests: list[CaptureManifest] = []
    seen_ids: set[str] = set()
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            try:
                manifest = CaptureManifest.model_validate_json(stripped)
            except Exception as exc:
                raise CaptureConsistencyError(
                    "corrupted_capture_ledger",
                    f"Invalid capture manifest at line {line_no}: {exc}",
                ) from exc
            if manifest.capture_id in seen_ids:
                raise CaptureConsistencyError(
                    "corrupted_capture_ledger",
                    f"Duplicate capture_id {manifest.capture_id} in {path}",
                )
            seen_ids.add(manifest.capture_id)
            manifests.append(manifest)
    return manifests


def _write_jsonl_atomic(
    path: Path, items: list[CapturedProductVersion] | list[CaptureManifest]
) -> None:
    lines = [item.model_dump_json() for item in items]
    _write_text_atomic(path, ("\n".join(lines) + "\n") if lines else "")


def _append_jsonl_lines(
    path: Path, items: list[CapturedProductVersion] | list[CaptureManifest]
) -> None:
    if not items:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        for item in items:
            handle.write(item.model_dump_json() + "\n")


def _extract_snapshot_consistent(
    state_path: Path,
) -> tuple[
    str,
    str,
    datetime | None,
    str | None,
    int,
    int,
    int,
    int,
    int,
    list[CohortProduct],
]:
    if not state_path.is_file():
        raise FileNotFoundError(f"State SQLite database not found: {state_path}")

    pre_sha256 = _sha256_file(state_path)

    with closing(sqlite3.connect(state_path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        prod_snapshot_clocks: dict[str, datetime | None] = {}
        prod_snap_sha = "0" * 64
        source_fetched_at: datetime | None = None
        source_provider_last_modified: str | None = None
        for sha_val, raw_meta in conn.execute(
            "SELECT sha256, metadata FROM source_snapshots WHERE kind='products' ORDER BY rowid ASC"
        ):
            snap_key = str(sha_val)
            snap_avail: datetime | None = None
            raw_mod_val: str | None = None
            if raw_meta:
                meta = json.loads(raw_meta)
                if isinstance(meta, dict):
                    snap_avail = _parse_optional_utc(meta.get("downloaded_at"))
                    raw_mod = meta.get("provider_last_modified")
                    if isinstance(raw_mod, str) and raw_mod.strip():
                        raw_mod_val = raw_mod.strip()
            prod_snapshot_clocks[snap_key] = snap_avail
            prod_snap_sha = snap_key
            source_fetched_at = snap_avail
            source_provider_last_modified = raw_mod_val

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
                    available_at=prod_snapshot_clocks.get(str(snap_sha)),
                )
            )

    post_sha256 = _sha256_file(state_path)
    if post_sha256 != pre_sha256:
        raise CaptureConsistencyError(
            "inconsistent_source_read",
            f"Source SQLite changed during capture read ({pre_sha256} != {post_sha256})",
        )

    family_map = _assign_family_ids(raw_candidates)
    products = [
        row.model_copy(update={"family_id": family_map[row.product_id]})
        for row in raw_candidates
    ]
    return (
        pre_sha256,
        prod_snap_sha,
        source_fetched_at,
        source_provider_last_modified,
        total_active_products,
        len(price_counts),
        cohort_all,
        with_qty_raw,
        with_parsed_qty,
        products,
    )


def _earliest_known_datetime(a: datetime | None, b: datetime | None) -> datetime | None:
    if a is None:
        return b
    if b is None:
        return a
    return min(a, b)


def _apply_retention(
    manifests: list[CaptureManifest],
    versions: list[CapturedProductVersion],
    policy: RetentionPolicy,
) -> tuple[list[CaptureManifest], list[CapturedProductVersion]]:
    retained_manifests = list(manifests)
    if policy.coverage_start_at is not None:
        retained_manifests = [
            m for m in retained_manifests if m.captured_at >= policy.coverage_start_at
        ]
    if len(retained_manifests) > policy.max_capture_manifests:
        retained_manifests = retained_manifests[-policy.max_capture_manifests :]

    latest_keys = set(retained_manifests[-1].product_version_keys) if retained_manifests else set()
    by_product: dict[int, list[CapturedProductVersion]] = defaultdict(list)
    for ver in versions:
        by_product[ver.product_id].append(ver)

    per_product_kept: list[CapturedProductVersion] = []
    for _pid, prod_versions in sorted(by_product.items()):
        ordered = sorted(
            prod_versions,
            key=lambda v: (
                v.version_key() in latest_keys,
                v.last_captured_at,
                v.first_captured_at,
                v.content_sha256,
            ),
        )
        per_product_kept.extend(ordered[-policy.max_versions_per_product :])

    if len(per_product_kept) > policy.max_total_versions:
        per_product_kept.sort(
            key=lambda v: (
                v.version_key() in latest_keys,
                v.last_captured_at,
                v.first_captured_at,
                v.content_sha256,
            )
        )
        per_product_kept = per_product_kept[-policy.max_total_versions :]

    per_product_kept.sort(key=lambda v: (v.first_captured_at, v.product_id))
    return retained_manifests, per_product_kept


def _detect_quantity_changes(
    versions: list[CapturedProductVersion],
) -> list[QuantityMetadataChangeCandidate]:
    by_product: dict[int, list[CapturedProductVersion]] = defaultdict(list)
    for ver in versions:
        by_product[ver.product_id].append(ver)

    candidates: list[QuantityMetadataChangeCandidate] = []
    for _pid, prod_versions in sorted(by_product.items()):
        if len(prod_versions) < 2:
            continue
        ordered = sorted(
            prod_versions,
            key=lambda v: (v.first_captured_at, v.last_captured_at),
        )
        for idx in range(1, len(ordered)):
            prev = ordered[idx - 1]
            curr = ordered[idx]
            if prev.content_sha256 == curr.content_sha256:
                continue
            if (
                prev.quantity_raw != curr.quantity_raw
                or prev.normalized_quantity != curr.normalized_quantity
                or prev.base_unit != curr.base_unit
            ):
                candidates.append(
                    QuantityMetadataChangeCandidate(
                        product_id=curr.product_id,
                        code=curr.code,
                        product_name=curr.product_name,
                        brands=curr.brands,
                        previous_content_sha256=prev.content_sha256,
                        current_content_sha256=curr.content_sha256,
                        previous_quantity_raw=prev.quantity_raw,
                        current_quantity_raw=curr.quantity_raw,
                        previous_normalized_quantity=prev.normalized_quantity,
                        current_normalized_quantity=curr.normalized_quantity,
                        previous_base_unit=prev.base_unit,
                        current_base_unit=curr.base_unit,
                        previous_captured_at=prev.first_captured_at,
                        current_captured_at=curr.first_captured_at,
                        previous_source_fetched_at=prev.source_fetched_at,
                        current_source_fetched_at=curr.source_fetched_at,
                    )
                )
    return candidates


def capture_cohort_snapshot(
    state_path: Path = DEFAULT_STATE_PATH,
    *,
    capture_dir: Path = DEFAULT_CAPTURE_DIR,
    as_of: datetime | None = None,
    retention_policy: RetentionPolicy | None = None,
) -> CaptureResult:
    """Capture a bounded read-only SQLite snapshot into the content-addressed ledger."""
    captured_at = ensure_utc(as_of) if as_of is not None else datetime.now(UTC)
    policy = retention_policy or RetentionPolicy()

    (
        state_sha256,
        prod_snap_sha,
        source_fetched_at,
        source_provider_last_modified,
        total_active_products,
        country_priced_products,
        cohort_all,
        with_qty_raw,
        with_parsed_qty,
        products,
    ) = _extract_snapshot_consistent(state_path)

    existing_versions = _load_versions(capture_dir)
    existing_manifests = _load_manifests(capture_dir)
    version_by_key: dict[str, CapturedProductVersion] = {
        v.version_key(): v for v in existing_versions
    }

    version_keys: list[str] = []
    new_versions: list[CapturedProductVersion] = []
    updated_versions: dict[str, CapturedProductVersion] = {}

    for prod in sorted(products, key=lambda p: p.product_id):
        source_url = f"https://world.openfoodfacts.org/product/{prod.code}"
        content_sha = compute_product_content_sha256(
            product_id=prod.product_id,
            code=prod.code,
            product_name=prod.product_name,
            brands=prod.brands,
            normalized_brand=prod.normalized_brand,
            family_id=prod.family_id,
            categories_tags=prod.categories_tags,
            labels_tags=prod.labels_tags,
            quantity_raw=prod.quantity_raw,
            product_quantity=prod.product_quantity,
            product_quantity_unit=prod.product_quantity_unit,
            parsed_amount=prod.parsed_amount,
            parsed_unit=prod.parsed_unit,
            normalized_quantity=prod.normalized_quantity,
            base_unit=prod.base_unit,
            us_price_count=prod.us_price_count,
            first_observed_date=prod.first_observed_date,
            last_observed_date=prod.last_observed_date,
            source=prod.source,
            source_url=source_url,
            license_name=OPEN_PRICES_LICENSE,
        )
        v_key = f"{prod.product_id}:{content_sha}"
        version_keys.append(v_key)

        prior = version_by_key.get(v_key)
        if prior is None:
            ver = CapturedProductVersion(
                product_id=prod.product_id,
                code=prod.code,
                product_name=prod.product_name,
                brands=prod.brands,
                normalized_brand=prod.normalized_brand,
                family_id=prod.family_id,
                categories_tags=prod.categories_tags,
                labels_tags=prod.labels_tags,
                quantity_raw=prod.quantity_raw,
                product_quantity=prod.product_quantity,
                product_quantity_unit=prod.product_quantity_unit,
                parsed_amount=prod.parsed_amount,
                parsed_unit=prod.parsed_unit,
                normalized_quantity=prod.normalized_quantity,
                base_unit=prod.base_unit,
                us_price_count=prod.us_price_count,
                first_observed_date=prod.first_observed_date,
                last_observed_date=prod.last_observed_date,
                source=prod.source,
                source_url=source_url,
                license=OPEN_PRICES_LICENSE,
                content_sha256=content_sha,
                snapshot_sha256=prod.snapshot_sha256,
                source_last_synced=prod.source_last_synced,
                source_provider_last_modified=source_provider_last_modified,
                source_fetched_at=prod.available_at,
                first_known_available_at=prod.available_at,
                first_captured_at=captured_at,
                last_captured_at=captured_at,
            )
            version_by_key[v_key] = ver
            new_versions.append(ver)
        else:
            earliest = _earliest_known_datetime(
                prior.first_known_available_at, prod.available_at
            )
            if earliest != prior.first_known_available_at:
                updated = prior.model_copy(update={"first_known_available_at": earliest})
                version_by_key[v_key] = updated
                updated_versions[v_key] = updated

    cohort_content_sha256 = _canonical_sha256(version_keys)

    matching_manifest = next(
        (
            m
            for m in reversed(existing_manifests)
            if m.source_state_sha256 == state_sha256
            and m.cohort_content_sha256 == cohort_content_sha256
        ),
        None,
    )
    if (
        matching_manifest is not None
        and not new_versions
        and not updated_versions
        and all(k in version_by_key for k in matching_manifest.product_version_keys)
    ):
        latest_manifest = existing_manifests[-1]
        if not _latest_path(capture_dir).is_file():
            pointer = LatestCapturePointer(
                capture_id=latest_manifest.capture_id,
                capture_sha256=latest_manifest.capture_sha256(),
                source_state_sha256=latest_manifest.source_state_sha256,
                cohort_content_sha256=latest_manifest.cohort_content_sha256,
                captured_at=latest_manifest.captured_at,
                source_fetched_at=latest_manifest.source_fetched_at,
            )
            _write_text_atomic(_latest_path(capture_dir), pointer.model_dump_json(indent=2) + "\n")
        changes = tuple(_detect_quantity_changes(existing_versions))
        return CaptureResult(
            manifest=matching_manifest,
            capture_sha256=matching_manifest.capture_sha256(),
            idempotent_replay=True,
            new_versions_added=0,
            total_retained_versions=len(existing_versions),
            total_retained_manifests=len(existing_manifests),
            quantity_change_candidates=changes,
        )

    existing_ids = {m.capture_id for m in existing_manifests}
    base_capture_id = f"cap-{captured_at.strftime('%Y%m%dT%H%M%SZ')}-{state_sha256[:12]}"
    capture_id = base_capture_id
    suffix = 1
    while capture_id in existing_ids:
        capture_id = f"{base_capture_id}-{suffix}"
        suffix += 1

    manifest = CaptureManifest(
        capture_id=capture_id,
        cohort=COHORT_ID,
        country=COHORT_COUNTRY,
        category_tag=COHORT_CATEGORY,
        captured_at=captured_at,
        source_state_sha256=state_sha256,
        source_snapshot_sha256=prod_snap_sha,
        source_fetched_at=source_fetched_at,
        source_provider_last_modified=source_provider_last_modified,
        cohort_content_sha256=cohort_content_sha256,
        total_active_products=total_active_products,
        country_priced_products=country_priced_products,
        cohort_products_all=cohort_all,
        cohort_products_named_branded=len(products),
        distinct_normalized_brands=len(
            {p.normalized_brand for p in products if p.normalized_brand}
        ),
        distinct_families=len({p.family_id for p in products}),
        products_with_quantity_raw=with_qty_raw,
        products_with_parsed_quantity=with_parsed_qty,
        product_version_keys=tuple(version_keys),
    )

    merged_versions = [updated_versions.get(v.version_key(), v) for v in existing_versions]
    merged_versions.extend(new_versions)
    merged_manifests = [*existing_manifests, manifest]

    retained_manifests, retained_versions = _apply_retention(
        merged_manifests, merged_versions, policy
    )

    capture_dir.mkdir(parents=True, exist_ok=True)
    need_rewrite_versions = bool(updated_versions) or (
        len(retained_versions) != len(merged_versions)
    )
    need_rewrite_manifests = len(retained_manifests) != len(merged_manifests)

    if need_rewrite_versions or not _versions_path(capture_dir).is_file():
        _write_jsonl_atomic(_versions_path(capture_dir), retained_versions)
    else:
        _append_jsonl_lines(_versions_path(capture_dir), new_versions)

    if need_rewrite_manifests or not _manifests_path(capture_dir).is_file():
        _write_jsonl_atomic(_manifests_path(capture_dir), retained_manifests)
    else:
        _append_jsonl_lines(_manifests_path(capture_dir), [manifest])

    if retained_manifests:
        latest_manifest = retained_manifests[-1]
        latest_sha = latest_manifest.capture_sha256()
        pointer = LatestCapturePointer(
            capture_id=latest_manifest.capture_id,
            capture_sha256=latest_sha,
            source_state_sha256=latest_manifest.source_state_sha256,
            cohort_content_sha256=latest_manifest.cohort_content_sha256,
            captured_at=latest_manifest.captured_at,
            source_fetched_at=latest_manifest.source_fetched_at,
        )
        _write_text_atomic(_latest_path(capture_dir), pointer.model_dump_json(indent=2) + "\n")
    else:
        _latest_path(capture_dir).unlink(missing_ok=True)

    changes = tuple(_detect_quantity_changes(retained_versions))
    return CaptureResult(
        manifest=manifest,
        capture_sha256=manifest.capture_sha256(),
        idempotent_replay=False,
        new_versions_added=len(new_versions),
        total_retained_versions=len(retained_versions),
        total_retained_manifests=len(retained_manifests),
        quantity_change_candidates=changes,
    )


def load_capture_manifest(
    capture_dir: Path = DEFAULT_CAPTURE_DIR,
    *,
    capture_id: str | None = None,
) -> CaptureManifest:
    """Load and verify a capture manifest by ID or via latest_capture.json."""
    manifests_file = _manifests_path(capture_dir)
    if not manifests_file.is_file():
        raise FileNotFoundError(f"Capture manifest ledger not found: {manifests_file}")

    manifests = _load_manifests(capture_dir)
    by_id = {m.capture_id: m for m in manifests}

    if capture_id is None:
        latest_file = _latest_path(capture_dir)
        if not latest_file.is_file():
            raise FileNotFoundError(f"Latest capture pointer not found: {latest_file}")
        try:
            pointer = LatestCapturePointer.model_validate_json(
                latest_file.read_text(encoding="utf-8")
            )
        except Exception as exc:
            raise CaptureConsistencyError(
                "corrupted_capture_ledger",
                f"Invalid latest_capture.json: {exc}",
            ) from exc
        manifest = by_id.get(pointer.capture_id)
        if manifest is None:
            raise CaptureConsistencyError(
                "corrupted_capture_ledger",
                f"latest_capture.json references unknown capture_id {pointer.capture_id}",
            )
        if manifest.capture_sha256() != pointer.capture_sha256:
            raise CaptureConsistencyError(
                "capture_hash_mismatch",
                f"Capture manifest {pointer.capture_id} failed capture_sha256 verification",
            )
        return manifest

    manifest = by_id.get(capture_id)
    if manifest is None:
        raise FileNotFoundError(f"Capture manifest not found for capture_id={capture_id}")
    return manifest


def load_capture_products(
    capture_dir: Path = DEFAULT_CAPTURE_DIR,
    *,
    capture_id: str | None = None,
) -> tuple[CaptureManifest, list[CohortProduct]]:
    """Load a verified capture manifest and reconstruct its exact CohortProduct records."""
    manifest = load_capture_manifest(capture_dir, capture_id=capture_id)
    versions_file = _versions_path(capture_dir)
    if not versions_file.is_file():
        raise FileNotFoundError(f"Capture product versions ledger not found: {versions_file}")

    versions = _load_versions(capture_dir)
    by_key = {v.version_key(): v for v in versions}

    if _canonical_sha256(list(manifest.product_version_keys)) != manifest.cohort_content_sha256:
        raise CaptureConsistencyError(
            "corrupted_capture_ledger",
            f"Manifest {manifest.capture_id} cohort_content_sha256 does not match its keys",
        )

    products: list[CohortProduct] = []
    for key in manifest.product_version_keys:
        ver = by_key.get(key)
        if ver is None:
            raise CaptureConsistencyError(
                "missing_captured_version",
                f"Manifest {manifest.capture_id} references missing product version {key}",
            )
        products.append(ver.to_cohort_product())
    return manifest, products


def list_quantity_change_candidates(
    capture_dir: Path = DEFAULT_CAPTURE_DIR,
) -> list[QuantityMetadataChangeCandidate]:
    """List retained product quantity metadata changes across capture versions."""
    if not _versions_path(capture_dir).is_file():
        return []
    versions = _load_versions(capture_dir)
    return _detect_quantity_changes(versions)
