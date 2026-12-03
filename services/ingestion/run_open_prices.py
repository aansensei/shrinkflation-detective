"""Collect the complete licensed catalog and archive only changed analytical records."""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import httpx

from services.database import application_database_url, database_url
from services.ingestion.bronze_sink import BronzeSink, Connection, connect_database
from services.ingestion.open_prices import (
    FIELDS,
    OpenPricesLedger,
    download_export,
    enforce_export_request,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path("data/open_prices/state.sqlite3"))
    parser.add_argument("--raw-dir", type=Path, default=Path("raw_data/open_data"))
    parser.add_argument("--output", type=Path, default=Path("data/exports/open_prices"))
    parser.add_argument("--archive-only", action="store_true")
    parser.add_argument(
        "--deliver-only", action="store_true", help="Deliver existing batches without downloading"
    )
    parser.add_argument("--require-database", action="store_true")
    args = parser.parse_args()
    if args.archive_only and (args.deliver_only or args.require_database):
        parser.error("--archive-only cannot require or perform database delivery")
    if args.deliver_only and not args.state.is_file():
        parser.error("The existing collection state was not found")
    url = application_database_url()
    if url:
        os.environ["DATABASE_URL"] = url
    args.output.mkdir(parents=True, exist_ok=True)
    ledger = OpenPricesLedger(args.state)
    connection: Connection | None = None
    now = datetime.now(UTC)
    report: dict = {"status": "running", "collected_at": now.isoformat(), "exports": {}}
    try:
        if not args.deliver_only:
            with httpx.Client(
                timeout=60,
                follow_redirects=False,
                event_hooks={"request": [enforce_export_request]},
                headers={
                    "User-Agent": "shrinkflation-detective/0.1 (open data research)",
                },
            ) as client:
                for kind in FIELDS:
                    print(f"Downloading public {kind} export", flush=True)
                    metadata = download_export(client, kind, args.raw_dir / "source_exports", now)
                    counts = ledger.import_export(metadata)
                    report["exports"][kind] = {
                        **counts,
                        "source_sha256": metadata["sha256"],
                        "compressed_bytes": metadata["bytes"],
                    }
                    print(f"{kind}: {json.dumps(counts)}", flush=True)
        else:
            print("Delivering existing outbox. No source download is performed.", flush=True)
        report["quality"] = ledger.quality_report()
        if not report["quality"]["positive_price_rows"]:
            raise ValueError("No usable positive prices were collected")
        report["exported_price_changes"] = ledger.export_pending_prices(
            args.output / "price_changes.csv.gz"
        )
        sink = None
        if not args.archive_only and database_url():
            try:
                connection = connect_database()
                sink = BronzeSink(connection)
                storage = ledger.persist_pending(sink, args.raw_dir)
            except Exception:
                print(
                    "Database delivery incomplete. The local outbox remains available.", flush=True
                )
                storage = ledger.persist_pending(None, args.raw_dir)
        else:
            storage = ledger.persist_pending(None, args.raw_dir)
        report["storage"] = storage
        report["status"] = "success" if not storage["pending_batches"] else "archived_locally"
        report["is_synthetic"] = False
        if (args.require_database or args.deliver_only) and (
            storage["pending_batches"] or sink is None
        ):
            report["status"] = "database_delivery_failed"
            return 1
        if args.require_database or args.deliver_only:
            assert connection is not None
            report["verification"] = ledger.verify_database(connection)
            if report["verification"]["missing_or_mismatched_batches"]:
                report["status"] = "database_verification_failed"
                return 1
        return 0
    except Exception as exc:
        report.update(status="failed", error_type=type(exc).__name__)
        print(f"Open data collection failed ({type(exc).__name__}). No credentials were printed.")
        return 1
    finally:
        if connection is not None:
            connection.close()
        ledger.close()
        (args.output / "collection_report.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as output:
                output.write("## Open data collection\n\n")
                output.write(f"Status: {report['status']}\n\n")
                quality = report.get("quality", {})
                for field in (
                    "price_rows",
                    "positive_price_rows",
                    "product_rows",
                    "products_with_quantity_metadata",
                    "barcode_store_currency_series_with_2_dates",
                ):
                    output.write(f"* {field}: {quality.get(field, 'unavailable')}\n")
                output.write(
                    "\nQuantity metadata is current, not a historical package measurement.\n"
                )
        print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
