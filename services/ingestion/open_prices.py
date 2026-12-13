"""Archive licensed Open Prices exports and preserve changes in a local outbox."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from services.ingestion.bronze_sink import BronzeSink, Connection
from services.ingestion.raw_landing import RawLandingRecord
from services.ml.macro_bridge.interface import ensure_utc

BASE_URL = "https://prices.openfoodfacts.org/data"
LICENSE_URL = "https://openfoodfacts.github.io/open-prices/guides/data/"
FIELDS = {
    "prices": (
        "id",
        "type",
        "product_id",
        "product_code",
        "product_name",
        "category_tag",
        "price",
        "price_is_discounted",
        "price_without_discount",
        "discount_type",
        "price_per",
        "currency",
        "location_id",
        "date",
        "duplicate_of",
        "proof_id",
        "receipt_quantity",
        "created",
        "updated",
    ),
    "products": (
        "id",
        "code",
        "source",
        "source_last_synced",
        "product_name",
        "image_url",
        "product_quantity",
        "product_quantity_unit",
        "quantity",
        "categories_tags",
        "brands",
        "brands_tags",
        "labels_tags",
        "nutriscore_grade",
        "ecoscore_grade",
        "nova_group",
    ),
    "locations": (
        "id",
        "type",
        "osm_id",
        "osm_type",
        "osm_name",
        "osm_brand",
        "osm_address_city",
        "osm_address_country",
        "osm_address_country_code",
        "website_url",
    ),
}


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def enforce_export_request(request: httpx.Request) -> None:
    allowed = {f"{BASE_URL}/{kind}.jsonl.gz" for kind in FIELDS}
    if request.method != "GET" or str(request.url) not in allowed:
        raise ValueError("Only the three public Open Prices export URLs are allowed")


def project_record(kind: str, record: dict[str, Any]) -> tuple[str, dict[str, Any], str]:
    identity = record.get("id")
    if kind not in FIELDS or type(identity) is not int or identity < 1:
        raise ValueError("Export kind or record identity is invalid")
    projected = {key: record.get(key) for key in FIELDS[kind]}
    # Provider refresh clocks do not establish a change to price or package facts.
    facts = {
        key: value
        for key, value in projected.items()
        if key
        not in {
            "updated",
            "source_last_synced",
        }
    }
    return str(record["id"]), projected, hashlib.sha256(canonical(facts)).hexdigest()


def download_export(
    client: httpx.Client,
    kind: str,
    folder: Path,
    now: datetime,
) -> dict[str, Any]:
    if kind not in FIELDS or now.tzinfo is None:
        raise ValueError("A supported export and aware timestamp are required")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{kind}-{now.strftime('%Y%m%dT%H%M%S%f')}.jsonl.gz"
    url = f"{BASE_URL}/{kind}.jsonl.gz"
    size = 0
    digest = hashlib.sha256()
    with client.stream("GET", url) as response:
        response.raise_for_status()
        modified = response.headers.get("last-modified")
        with path.open("wb") as output:
            for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                size += len(chunk)
                if size > 128 * 1024 * 1024:
                    raise ValueError("Export exceeded the configured compressed size budget")
                digest.update(chunk)
                output.write(chunk)
    return {
        "kind": kind,
        "path": str(path),
        "url": url,
        "sha256": digest.hexdigest(),
        "bytes": size,
        "downloaded_at": now.astimezone(UTC).isoformat(),
        "provider_last_modified": modified,
        "license": "ODbL-1.0",
        "license_url": LICENSE_URL,
    }


class OpenPricesLedger:
    """SQLite state and outbox commit together so failed remote writes remain retryable."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS current_records (
                kind TEXT NOT NULL, record_key TEXT NOT NULL, fact_hash TEXT NOT NULL,
                payload TEXT NOT NULL, snapshot TEXT NOT NULL, active INTEGER NOT NULL,
                PRIMARY KEY (kind,record_key)
            );
            CREATE TABLE IF NOT EXISTS outbox (
                sha256 TEXT PRIMARY KEY, kind TEXT NOT NULL, fetched_at TEXT NOT NULL,
                body_gz BLOB NOT NULL, byte_size INTEGER NOT NULL,
                record_count INTEGER NOT NULL, sent INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS source_snapshots (
                kind TEXT NOT NULL, sha256 TEXT NOT NULL, metadata TEXT NOT NULL,
                PRIMARY KEY(kind,sha256)
            );
            CREATE TABLE IF NOT EXISTS price_record_versions (
                record_key TEXT NOT NULL,
                version_seq INTEGER NOT NULL,
                operation TEXT NOT NULL,
                fact_hash TEXT,
                payload TEXT,
                observed_date TEXT,
                available_at TEXT NOT NULL,
                snapshot_sha256 TEXT NOT NULL,
                PRIMARY KEY (record_key, version_seq)
            );
            CREATE INDEX IF NOT EXISTS idx_price_versions_available
                ON price_record_versions (record_key, available_at, version_seq);
            CREATE INDEX IF NOT EXISTS idx_price_versions_snapshot
                ON price_record_versions (snapshot_sha256);
        """)
        self._backfill_price_versions_if_empty()

    def close(self) -> None:
        self.connection.close()

    @staticmethod
    def _parse_available_at(raw_clock: Any) -> str:
        if not isinstance(raw_clock, str) or not raw_clock.strip():
            raise ValueError("Price snapshot metadata requires an aware downloaded_at timestamp")
        return ensure_utc(datetime.fromisoformat(raw_clock)).isoformat()

    def _append_price_version(
        self,
        record_key: str,
        operation: str,
        fact_hash: str | None,
        payload_json: str | None,
        observed_date: str | None,
        available_at_iso: str,
        snapshot_sha256: str,
    ) -> None:
        latest = self.connection.execute(
            "SELECT version_seq, available_at FROM price_record_versions "
            "WHERE record_key=? ORDER BY version_seq DESC LIMIT 1",
            (record_key,),
        ).fetchone()
        if latest is not None:
            prev_seq, prev_avail = int(latest[0]), str(latest[1])
            if ensure_utc(datetime.fromisoformat(available_at_iso)) < ensure_utc(
                datetime.fromisoformat(prev_avail)
            ):
                raise ValueError(
                    f"Out-of-order price version clock for {record_key}: "
                    f"{available_at_iso} precedes {prev_avail}"
                )
            next_seq = prev_seq + 1
        else:
            next_seq = 1
        self.connection.execute(
            "INSERT INTO price_record_versions "
            "(record_key,version_seq,operation,fact_hash,payload,"
            "observed_date,available_at,snapshot_sha256) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                record_key,
                next_seq,
                operation,
                fact_hash,
                payload_json,
                observed_date,
                available_at_iso,
                snapshot_sha256,
            ),
        )

    def _backfill_price_versions_if_empty(self) -> None:
        """Seed point-in-time versions from existing outbox and snapshot clocks once."""
        has_versions = self.connection.execute(
            "SELECT 1 FROM price_record_versions LIMIT 1"
        ).fetchone()
        if has_versions is not None:
            return
        has_legacy_prices = (
            self.connection.execute("SELECT 1 FROM outbox WHERE kind='prices' LIMIT 1").fetchone()
            is not None
            or self.connection.execute(
                "SELECT 1 FROM current_records WHERE kind='prices' LIMIT 1"
            ).fetchone()
            is not None
        )
        if not has_legacy_prices:
            return

        with self.connection:
            last_state: dict[str, tuple[str, str | None, str | None]] = {}
            seq_by_key: dict[str, int] = {}
            outbox_rows = self.connection.execute(
                "SELECT sha256, fetched_at, body_gz FROM outbox "
                "WHERE kind='prices' ORDER BY fetched_at, sha256"
            ).fetchall()
            for batch_sha, fetched_at, compressed in outbox_rows:
                try:
                    avail_iso = self._parse_available_at(fetched_at)
                except ValueError:
                    continue
                envelope = json.loads(gzip.decompress(compressed))
                snap_sha = str(envelope.get("source_snapshot_sha256") or batch_sha)
                for change in envelope.get("records", []):
                    key = str(change["key"])
                    op = change.get("operation")
                    if op == "upsert":
                        _, projected, digest = project_record("prices", change["data"])
                        raw_date = projected.get("date")
                        obs_date = raw_date if isinstance(raw_date, str) else None
                        prev = last_state.get(key)
                        if prev is not None and prev[0] == "upsert" and prev[1] == digest:
                            continue
                        seq = seq_by_key.get(key, 0) + 1
                        seq_by_key[key] = seq
                        last_state[key] = ("upsert", digest, obs_date)
                        self.connection.execute(
                            "INSERT INTO price_record_versions VALUES (?,?,?,?,?,?,?,?)",
                            (
                                key,
                                seq,
                                "upsert",
                                digest,
                                canonical(projected).decode(),
                                obs_date,
                                avail_iso,
                                snap_sha,
                            ),
                        )
                    elif op == "retire":
                        prev = last_state.get(key)
                        if prev is not None and prev[0] == "retire":
                            continue
                        obs_date = prev[2] if prev is not None else None
                        seq = seq_by_key.get(key, 0) + 1
                        seq_by_key[key] = seq
                        last_state[key] = ("retire", None, obs_date)
                        self.connection.execute(
                            "INSERT INTO price_record_versions VALUES (?,?,?,?,?,?,?,?)",
                            (key, seq, "retire", None, None, obs_date, avail_iso, snap_sha),
                        )

            snap_clocks: dict[str, str] = {}
            for snap_sha, raw_meta in self.connection.execute(
                "SELECT sha256, metadata FROM source_snapshots WHERE kind='prices'"
            ).fetchall():
                try:
                    meta = json.loads(raw_meta)
                    if isinstance(meta, dict):
                        snap_clocks[snap_sha] = self._parse_available_at(meta.get("downloaded_at"))
                except (ValueError, TypeError):
                    continue

            for key, fact_hash, payload_json, snap_sha, active in self.connection.execute(
                "SELECT record_key, fact_hash, payload, snapshot, active "
                "FROM current_records WHERE kind='prices' ORDER BY CAST(record_key AS INTEGER)"
            ).fetchall():
                # An inactive row's snapshot records last presence, not retirement time.
                if key in last_state or snap_sha not in snap_clocks or active != 1:
                    continue
                record = json.loads(payload_json)
                obs_date = record.get("date") if isinstance(record.get("date"), str) else None
                self.connection.execute(
                    "INSERT INTO price_record_versions VALUES (?,?,?,?,?,?,?,?)",
                    (
                        key,
                        1,
                        "upsert",
                        fact_hash,
                        payload_json,
                        obs_date,
                        snap_clocks[snap_sha],
                        snap_sha,
                    ),
                )

    def _queue(self, changes: list[dict[str, Any]], metadata: dict[str, Any]) -> None:
        if not changes:
            return
        body = canonical(
            {
                "source": "open_prices",
                "kind": metadata["kind"],
                "fetched_at": metadata["downloaded_at"],
                "license": "ODbL-1.0",
                "source_url": metadata["url"],
                "source_snapshot_sha256": metadata["sha256"],
                "projection": "analytical fields; contributor information and proof images omitted",
                "records": changes,
            }
        )
        digest = hashlib.sha256(body).hexdigest()
        self.connection.execute(
            "INSERT OR IGNORE INTO outbox "
            "(sha256,kind,fetched_at,body_gz,byte_size,record_count) VALUES (?,?,?,?,?,?)",
            (
                digest,
                metadata["kind"],
                metadata["downloaded_at"],
                gzip.compress(body),
                len(body),
                len(changes),
            ),
        )

    def import_export(self, metadata: dict[str, Any], batch_size: int = 1000) -> dict[str, int]:
        kind, snapshot = metadata["kind"], metadata["sha256"]
        if kind not in FIELDS or batch_size < 1:
            raise ValueError("Invalid import configuration")
        available_at_iso = (
            self._parse_available_at(metadata.get("downloaded_at")) if kind == "prices" else ""
        )
        path = Path(metadata["path"])
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != snapshot:
                raise ValueError("Downloaded export checksum mismatch")
        counts = {"rows": 0, "changed": 0, "removed": 0}
        changes: list[dict[str, Any]] = []
        with self.connection:
            with gzip.open(path, "rt", encoding="utf-8") as source:
                for line in source:
                    if not line.strip():
                        continue
                    key, record, digest = project_record(kind, json.loads(line))
                    previous = self.connection.execute(
                        "SELECT fact_hash,active FROM current_records "
                        "WHERE kind=? AND record_key=?",
                        (kind, key),
                    ).fetchone()
                    if previous is None or previous != (digest, 1):
                        payload_json = canonical(record).decode()
                        changes.append({"key": key, "operation": "upsert", "data": record})
                        counts["changed"] += 1
                        if kind == "prices":
                            obs_date = (
                                record.get("date")
                                if isinstance(record.get("date"), str)
                                else None
                            )
                            self._append_price_version(
                                key,
                                "upsert",
                                digest,
                                payload_json,
                                obs_date,
                                available_at_iso,
                                snapshot,
                            )
                    else:
                        payload_json = canonical(record).decode()
                    self.connection.execute(
                        "INSERT INTO current_records VALUES (?,?,?,?,?,1) "
                        "ON CONFLICT(kind,record_key) DO UPDATE SET "
                        "fact_hash=excluded.fact_hash,payload=excluded.payload,"
                        "snapshot=excluded.snapshot,active=1",
                        (kind, key, digest, payload_json, snapshot),
                    )
                    counts["rows"] += 1
                    if len(changes) >= batch_size:
                        self._queue(changes, metadata)
                        changes = []
            if counts["rows"] == 0:
                raise ValueError("An empty export cannot retire an existing catalog")
            missing = self.connection.execute(
                "SELECT record_key, payload FROM current_records "
                "WHERE kind=? AND active=1 AND snapshot!=?",
                (kind, snapshot),
            ).fetchall()
            for key, prev_payload in missing:
                changes.append({"key": key, "operation": "retire", "data": None})
                counts["removed"] += 1
                if kind == "prices":
                    prev_obj = json.loads(prev_payload)
                    obs_date = (
                        prev_obj.get("date") if isinstance(prev_obj.get("date"), str) else None
                    )
                    self._append_price_version(
                        key,
                        "retire",
                        None,
                        None,
                        obs_date,
                        available_at_iso,
                        snapshot,
                    )
                if len(changes) >= batch_size:
                    self._queue(changes, metadata)
                    changes = []
            self._queue(changes, metadata)
            self.connection.execute(
                "UPDATE current_records SET active=0 WHERE kind=? AND snapshot!=?",
                (kind, snapshot),
            )
            self.connection.execute(
                "INSERT OR IGNORE INTO source_snapshots VALUES (?,?,?)",
                (kind, snapshot, canonical(metadata).decode()),
            )
        return counts

    def persist_pending(self, sink: BronzeSink | None, raw_dir: Path) -> dict[str, Any]:
        raw_dir.mkdir(parents=True, exist_ok=True)
        run_id = sink.start_run() if sink is not None else None
        saved = failed = batches = records = 0
        for digest, kind, fetched, compressed, _byte_size, count in self.connection.execute(
            "SELECT sha256,kind,fetched_at,body_gz,byte_size,record_count "
            "FROM outbox WHERE sent=0 ORDER BY fetched_at,sha256"
        ).fetchall():
            relative = Path("open_prices") / fetched[:10] / f"{digest}.json.gz"
            path = raw_dir / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(compressed)
            batches += 1
            records += count
            if sink is None or run_id is None:
                continue
            landing = RawLandingRecord(
                "open_prices",
                BASE_URL + f"/{kind}.jsonl.gz",
                {},
                fetched,
                digest,
                relative.as_posix(),
                {"region": "global", "category": kind},
            )
            try:
                sink.write_batch(run_id, landing, raw_dir, count)
            except Exception:
                failed += 1
                continue
            with self.connection:
                self.connection.execute("UPDATE outbox SET sent=1 WHERE sha256=?", (digest,))
            saved += 1
            if saved % 25 == 0:
                print(f"Database delivery: {saved} batches committed", flush=True)
        if sink is not None and run_id is not None:
            sink.finish_run(run_id, "partial" if failed else "success", failed, 0)
        pending = self.connection.execute("SELECT count(*) FROM outbox WHERE sent=0").fetchone()[0]
        return {
            "queued_batches": batches,
            "queued_records": records,
            "database_batches": saved,
            "database_failures": failed,
            "pending_batches": pending,
            "storage": "database_and_local" if sink is not None and not failed else "local_outbox",
        }

    def quality_report(self) -> dict[str, Any]:
        db = self.connection
        for kind in FIELDS:
            db.execute(
                f"CREATE TEMP VIEW IF NOT EXISTS {kind}_view AS "
                f"SELECT record_key,payload FROM current_records "
                f"WHERE kind='{kind}' AND active=1"
            )
        rows = db.execute("""
            SELECT count(*),
                sum(CASE WHEN CAST(json_extract(payload,'$.price') AS REAL)>0 THEN 1 ELSE 0 END),
                sum(CASE WHEN json_extract(payload,'$.product_code') IS NOT NULL THEN 1 ELSE 0 END),
                min(json_extract(payload,'$.date')),max(json_extract(payload,'$.date')),
                sum(CASE WHEN date(json_extract(payload,'$.date')) IS NULL OR
                    date(json_extract(payload,'$.date'))!=json_extract(payload,'$.date') OR
                    date(json_extract(payload,'$.date')) NOT BETWEEN '2000-01-01' AND date('now')
                    THEN 1 ELSE 0 END)
            FROM prices_view
        """).fetchone()
        currencies = db.execute("""
            SELECT json_extract(payload,'$.currency'),count(*) FROM prices_view GROUP BY 1
        """).fetchall()
        countries = db.execute("""
            SELECT coalesce(upper(json_extract(l.payload,'$.osm_address_country_code')),'unknown'),
                count(*) FROM prices_view p LEFT JOIN locations_view l
                ON l.record_key=CAST(json_extract(p.payload,'$.location_id') AS TEXT) GROUP BY 1
        """).fetchall()
        quantity = db.execute("""
            SELECT count(*),sum(CASE WHEN CAST(json_extract(payload,'$.product_quantity') AS REAL)>0
                AND json_extract(payload,'$.product_quantity_unit') IS NOT NULL THEN 1 ELSE 0 END)
            FROM products_view
        """).fetchone()
        repeated = db.execute("""
            SELECT count(*) FROM (SELECT json_extract(payload,'$.product_code'),
                json_extract(payload,'$.location_id'),json_extract(payload,'$.currency')
                FROM prices_view WHERE json_extract(payload,'$.product_code') IS NOT NULL
                AND json_extract(payload,'$.location_id') IS NOT NULL
                AND json_extract(payload,'$.duplicate_of') IS NULL
                AND CAST(json_extract(payload,'$.price') AS REAL)>0
                AND date(json_extract(payload,'$.date'))=json_extract(payload,'$.date')
                AND date(json_extract(payload,'$.date')) BETWEEN '2000-01-01' AND date('now')
                GROUP BY 1,2,3 HAVING count(DISTINCT json_extract(payload,'$.date'))>=2)
        """).fetchone()[0]
        return {
            "source": "Open Prices / Open Food Facts",
            "license": "ODbL-1.0",
            "license_url": LICENSE_URL,
            "price_rows": rows[0],
            "positive_price_rows": rows[1] or 0,
            "barcode_price_rows": rows[2] or 0,
            "first_price_date": rows[3],
            "last_price_date": rows[4],
            "flagged_price_dates": rows[5] or 0,
            "product_rows": quantity[0],
            "products_with_quantity_metadata": quantity[1] or 0,
            "barcode_store_currency_series_with_2_dates": repeated,
            "currency_counts": dict(currencies),
            "country_price_counts": dict(countries),
            "quantity_time_basis": "Current metadata, not historical package measurements",
            "shrinkflation_claims": "Current metadata is not evidence of historical shrinkage",
        }

    def verify_database(self, connection: Connection) -> dict[str, int]:
        """Read back archived batches and compare them with the complete local ledger."""
        expected = {
            digest: (size, kind)
            for digest, size, kind in self.connection.execute(
                "SELECT sha256,byte_size,kind FROM outbox"
            )
        }
        rows = connection.execute(
            "SELECT sha256,byte_size,category FROM bronze_raw_payloads "
            "WHERE source = %s AND sha256 = ANY(%s)",
            ("open_prices", list(expected)),
        ).fetchall()
        matching = sum(expected.get(digest) == (size, kind) for digest, size, kind in rows)
        verified = {
            digest for digest, size, kind in rows if expected.get(digest) == (size, kind)
        }
        # A remotely missing batch must be deliverable again even if acknowledged locally.
        with self.connection:
            self.connection.executemany(
                "UPDATE outbox SET sent=0 WHERE sha256=?",
                [(digest,) for digest in expected.keys() - verified],
            )
        return {
            "expected_batches": len(expected),
            "verified_batches": matching,
            "missing_or_mismatched_batches": len(expected) - matching,
        }

    def export_pending_prices(self, path: Path) -> int:
        path.parent.mkdir(parents=True, exist_ok=True)
        columns = FIELDS["prices"]
        count = 0
        with gzip.open(path, "wt", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=columns)
            writer.writeheader()
            for (body,) in self.connection.execute(
                "SELECT body_gz FROM outbox WHERE kind='prices' AND sent=0 "
                "ORDER BY fetched_at,sha256"
            ):
                for change in json.loads(gzip.decompress(body))["records"]:
                    if change["operation"] == "upsert":
                        writer.writerow(change["data"])
                        count += 1
        return count
