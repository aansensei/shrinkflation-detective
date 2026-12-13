"""Read-only point-in-time price version capture and as-of query helpers."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from services.ingestion.open_prices import project_record
from services.ml.macro_bridge.interface import ensure_utc


class PriceHistoryConsistencyError(ValueError):
    """Raised when SQLite mutates during capture or recorded version invariants fail."""


class PriceVersionRecord(BaseModel):
    """Single bitemporal version of an Open Prices price record."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    record_key: str = Field(min_length=1)
    version_seq: int = Field(ge=1)
    operation: Literal["upsert", "retire"]
    fact_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    observed_date: date | None = None
    available_at: datetime
    snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    product_id: int | None = None
    product_code: str | None = None
    location_id: int | None = None
    currency: str | None = None
    price: Decimal | None = None
    price_without_discount: Decimal | None = None
    price_is_discounted: bool | None = None
    price_per: str | None = None
    category_tag: str | None = None
    record_type: str | None = None
    duplicate_of: int | None = None
    historical_quantity_verified: Literal[False] = False
    is_synthetic: Literal[False] = False

    @field_validator("available_at")
    @classmethod
    def _require_aware_utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)


class PriceHistoryCaptureManifest(BaseModel):
    """Immutable manifest describing a point-in-time price version capture."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    capture_id: str = Field(min_length=4, max_length=120)
    captured_at: datetime
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    versions_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    version_count: int = Field(ge=0)
    distinct_records: int = Field(ge=0)
    upsert_versions: int = Field(ge=0)
    retire_versions: int = Field(ge=0)
    correction_versions: int = Field(ge=0)
    first_available_at: datetime | None = None
    last_available_at: datetime | None = None
    forecast_gate_status: Literal["NO GO"] = "NO GO"
    is_synthetic: Literal[False] = False
    versions_file: str

    @field_validator("captured_at", "first_available_at", "last_available_at")
    @classmethod
    def _require_aware(cls, value: datetime | None) -> datetime | None:
        return ensure_utc(value) if value is not None else None


def _sha256_file(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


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


def _write_bytes_atomic(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _decimal_or_none(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        dec = Decimal(str(value))
    except InvalidOperation:
        return None
    return dec if dec.is_finite() else None


def _int_or_none(value: Any) -> int | None:
    return value if type(value) is int and value > 0 else None


def _date_or_none(raw: Any) -> date | None:
    if not isinstance(raw, str):
        return None
    try:
        parsed = date.fromisoformat(raw)
        return parsed if parsed.isoformat() == raw else None
    except ValueError:
        return None


def _to_version_record(
    *,
    record_key: str,
    version_seq: int,
    operation: Literal["upsert", "retire"],
    fact_hash: str | None,
    payload: dict[str, Any] | None,
    observed_date: str | None,
    available_at: datetime,
    snapshot_sha256: str,
) -> PriceVersionRecord:
    data = payload or {}
    raw_date = observed_date if observed_date is not None else data.get("date")
    return PriceVersionRecord(
        record_key=record_key,
        version_seq=version_seq,
        operation=operation,
        fact_hash=fact_hash,
        observed_date=_date_or_none(raw_date),
        available_at=ensure_utc(available_at),
        snapshot_sha256=snapshot_sha256,
        product_id=_int_or_none(data.get("product_id")),
        product_code=str(data["product_code"]) if data.get("product_code") else None,
        location_id=_int_or_none(data.get("location_id")),
        currency=str(data["currency"]) if isinstance(data.get("currency"), str) else None,
        price=_decimal_or_none(data.get("price")),
        price_without_discount=_decimal_or_none(data.get("price_without_discount")),
        price_is_discounted=(
            data["price_is_discounted"]
            if isinstance(data.get("price_is_discounted"), bool)
            else None
        ),
        price_per=str(data["price_per"]) if isinstance(data.get("price_per"), str) else None,
        category_tag=(
            str(data["category_tag"]) if isinstance(data.get("category_tag"), str) else None
        ),
        record_type=str(data["type"]) if isinstance(data.get("type"), str) else None,
        duplicate_of=_int_or_none(data.get("duplicate_of")),
    )


def _derive_versions_from_legacy_ro(connection: sqlite3.Connection) -> list[PriceVersionRecord]:
    versions: list[PriceVersionRecord] = []
    last_state: dict[str, tuple[str, str | None, str | None]] = {}
    seq_by_key: dict[str, int] = {}

    for batch_sha, fetched_at, compressed in connection.execute(
        "SELECT sha256, fetched_at, body_gz FROM outbox "
        "WHERE kind='prices' ORDER BY fetched_at, sha256"
    ):
        try:
            avail = ensure_utc(datetime.fromisoformat(fetched_at))
        except (TypeError, ValueError):
            continue
        envelope = json.loads(gzip.decompress(compressed))
        snap_sha = str(envelope.get("source_snapshot_sha256") or batch_sha)
        for change in envelope.get("records", []):
            key = str(change["key"])
            op = change.get("operation")
            if op == "upsert":
                _, projected, digest = project_record("prices", change["data"])
                obs = projected.get("date") if isinstance(projected.get("date"), str) else None
                prev = last_state.get(key)
                if prev is not None and prev[0] == "upsert" and prev[1] == digest:
                    continue
                seq = seq_by_key.get(key, 0) + 1
                seq_by_key[key] = seq
                last_state[key] = ("upsert", digest, obs)
                versions.append(
                    _to_version_record(
                        record_key=key,
                        version_seq=seq,
                        operation="upsert",
                        fact_hash=digest,
                        payload=projected,
                        observed_date=obs,
                        available_at=avail,
                        snapshot_sha256=snap_sha,
                    )
                )
            elif op == "retire":
                prev = last_state.get(key)
                if prev is not None and prev[0] == "retire":
                    continue
                obs = prev[2] if prev is not None else None
                seq = seq_by_key.get(key, 0) + 1
                seq_by_key[key] = seq
                last_state[key] = ("retire", None, obs)
                versions.append(
                    _to_version_record(
                        record_key=key,
                        version_seq=seq,
                        operation="retire",
                        fact_hash=None,
                        payload=None,
                        observed_date=obs,
                        available_at=avail,
                        snapshot_sha256=snap_sha,
                    )
                )

    snap_clocks: dict[str, datetime] = {}
    for snap_sha, raw_meta in connection.execute(
        "SELECT sha256, metadata FROM source_snapshots WHERE kind='prices'"
    ):
        try:
            meta = json.loads(raw_meta)
            if isinstance(meta, dict) and isinstance(meta.get("downloaded_at"), str):
                snap_clocks[snap_sha] = ensure_utc(datetime.fromisoformat(meta["downloaded_at"]))
        except (TypeError, ValueError):
            continue

    for key, fact_hash, payload_json, snap_sha, active in connection.execute(
        "SELECT record_key, fact_hash, payload, snapshot, active "
        "FROM current_records WHERE kind='prices' ORDER BY CAST(record_key AS INTEGER)"
    ):
        # An inactive row's snapshot records last presence, not retirement time.
        if key in last_state or snap_sha not in snap_clocks or active != 1:
            continue
        payload_obj = json.loads(payload_json)
        obs = payload_obj.get("date") if isinstance(payload_obj.get("date"), str) else None
        versions.append(
            _to_version_record(
                record_key=key,
                version_seq=1,
                operation="upsert",
                fact_hash=fact_hash,
                payload=payload_obj,
                observed_date=obs,
                available_at=snap_clocks[snap_sha],
                snapshot_sha256=snap_sha,
            )
        )
    return versions


def read_price_versions_ro(state_path: Path) -> tuple[str, list[PriceVersionRecord]]:
    """Read price versions strictly in SQLite read-only mode with hash consistency."""
    if not state_path.is_file():
        raise FileNotFoundError(f"State database not found: {state_path}")
    before_sha = _sha256_file(state_path)
    versions: list[PriceVersionRecord] = []
    with closing(
        sqlite3.connect(state_path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as connection:
        connection.execute("BEGIN")
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "price_record_versions" in tables:
            rows = connection.execute(
                "SELECT record_key, version_seq, operation, fact_hash, payload, "
                "observed_date, available_at, snapshot_sha256 "
                "FROM price_record_versions "
                "ORDER BY available_at, CAST(record_key AS INTEGER), version_seq"
            ).fetchall()
            for (
                key,
                seq,
                op,
                fact_hash,
                payload_json,
                obs_date,
                avail_raw,
                snap_sha,
            ) in rows:
                avail_dt = ensure_utc(datetime.fromisoformat(avail_raw))
                payload_obj = json.loads(payload_json) if payload_json else None
                versions.append(
                    _to_version_record(
                        record_key=key,
                        version_seq=int(seq),
                        operation="upsert" if op == "upsert" else "retire",
                        fact_hash=fact_hash,
                        payload=payload_obj,
                        observed_date=obs_date,
                        available_at=avail_dt,
                        snapshot_sha256=snap_sha,
                    )
                )
        else:
            versions = _derive_versions_from_legacy_ro(connection)
    after_sha = _sha256_file(state_path)
    if after_sha != before_sha:
        raise PriceHistoryConsistencyError("Source SQLite state changed during read-only capture")
    return before_sha, versions


def iter_capture_versions(capture_versions_path: Path) -> Iterator[PriceVersionRecord]:
    """Stream validated PriceVersionRecord rows from an immutable gzipped JSONL capture."""
    with gzip.open(capture_versions_path, "rt", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped:
                yield PriceVersionRecord.model_validate_json(stripped)


def capture_price_version_history(
    state_path: Path,
    capture_dir: Path,
    *,
    as_of: datetime | None = None,
    summary_out: Path | None = None,
) -> tuple[PriceHistoryCaptureManifest, bool]:
    """Capture immutable point-in-time price versions idempotently from read-only SQLite."""
    captured_at = ensure_utc(as_of or datetime.now(UTC))
    state_sha, versions = read_price_versions_ro(state_path)

    serialized_lines = [row.model_dump_json() for row in versions]
    content_bytes = ("\n".join(serialized_lines) + ("\n" if serialized_lines else "")).encode(
        "utf-8"
    )
    versions_sha = hashlib.sha256(content_bytes).hexdigest()

    latest_path = capture_dir / "latest.json"
    if latest_path.is_file():
        existing = PriceHistoryCaptureManifest.model_validate_json(
            latest_path.read_text(encoding="utf-8")
        )
        existing_file = capture_dir / existing.versions_file
        if (
            existing.source_state_sha256 == state_sha
            and existing.versions_sha256 == versions_sha
            and existing_file.is_file()
        ):
            if summary_out is not None:
                _write_text_atomic(summary_out, existing.model_dump_json(indent=2) + "\n")
            return existing, True

    capture_id = f"cap-prices-{captured_at.strftime('%Y%m%dT%H%M%SZ')}-{versions_sha[:12]}"
    versions_filename = f"{capture_id}.jsonl.gz"
    manifest_filename = f"{capture_id}.manifest.json"
    upserts = sum(1 for v in versions if v.operation == "upsert")
    retires = sum(1 for v in versions if v.operation == "retire")
    corrections = sum(1 for v in versions if v.operation == "upsert" and v.version_seq > 1)
    clocks = [v.available_at for v in versions]

    manifest = PriceHistoryCaptureManifest(
        capture_id=capture_id,
        captured_at=captured_at,
        source_state_sha256=state_sha,
        versions_sha256=versions_sha,
        version_count=len(versions),
        distinct_records=len({v.record_key for v in versions}),
        upsert_versions=upserts,
        retire_versions=retires,
        correction_versions=corrections,
        first_available_at=min(clocks) if clocks else None,
        last_available_at=max(clocks) if clocks else None,
        versions_file=versions_filename,
    )
    _write_bytes_atomic(capture_dir / versions_filename, gzip.compress(content_bytes))
    manifest_json = manifest.model_dump_json(indent=2) + "\n"
    _write_text_atomic(capture_dir / manifest_filename, manifest_json)
    _write_text_atomic(latest_path, manifest_json)
    if summary_out is not None:
        _write_text_atomic(summary_out, manifest_json)
    return manifest, False


def query_price_versions_as_of(
    source_path: Path,
    *,
    as_of: datetime,
    record_key: str | None = None,
    include_retired: bool = False,
) -> list[PriceVersionRecord]:
    """Return latest known price versions with available_at <= as_of without future leakage."""
    cutoff = ensure_utc(as_of)
    if source_path.suffix == ".gz":
        versions = list(iter_capture_versions(source_path))
    else:
        _, versions = read_price_versions_ro(source_path)

    latest_by_key: dict[str, PriceVersionRecord] = {}
    for row in versions:
        if record_key is not None and row.record_key != record_key:
            continue
        if row.available_at > cutoff:
            continue
        prev = latest_by_key.get(row.record_key)
        if prev is None or (row.available_at, row.version_seq) > (
            prev.available_at,
            prev.version_seq,
        ):
            latest_by_key[row.record_key] = row

    ordered = sorted(
        latest_by_key.values(),
        key=lambda r: (int(r.record_key) if r.record_key.isdigit() else 0, r.record_key),
    )
    if include_retired:
        return ordered
    return [row for row in ordered if row.operation != "retire"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    cap_parser = subparsers.add_parser("capture")
    cap_parser.add_argument("--state", type=Path, default=Path("data/open_prices/state.sqlite3"))
    cap_parser.add_argument(
        "--capture-dir", type=Path, default=Path("data/open_prices/price_versions")
    )
    cap_parser.add_argument("--summary-out", type=Path, default=None)

    query_parser = subparsers.add_parser("query")
    query_parser.add_argument("--source", type=Path, default=Path("data/open_prices/state.sqlite3"))
    query_parser.add_argument("--as-of", type=datetime.fromisoformat, required=True)
    query_parser.add_argument("--record-key", default=None)
    query_parser.add_argument("--include-retired", action="store_true")

    args = parser.parse_args()
    if args.command == "capture":
        manifest, idempotent = capture_price_version_history(
            args.state, args.capture_dir, summary_out=args.summary_out
        )
        print(
            json.dumps(
                {
                    "capture_id": manifest.capture_id,
                    "idempotent": idempotent,
                    "version_count": manifest.version_count,
                    "distinct_records": manifest.distinct_records,
                    "correction_versions": manifest.correction_versions,
                    "retire_versions": manifest.retire_versions,
                    "forecast_gate_status": manifest.forecast_gate_status,
                }
            )
        )
        return 0

    rows = query_price_versions_as_of(
        args.source,
        as_of=args.as_of,
        record_key=args.record_key,
        include_retired=args.include_retired,
    )
    print(json.dumps([json.loads(r.model_dump_json()) for r in rows], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
