"""Explain collected-series shortfalls without weakening readiness gates."""

from __future__ import annotations

import argparse
import csv
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from services.ml.readiness import assess_readiness


def series_shortfall(row: dict[str, Any], as_of: date) -> dict[str, Any]:
    """Separate daily observation gaps from unavailable historical package quantities."""
    normalized = row["basis"] in {"kg", "l", "unit"}
    longest = int(row["longest_streak"])
    latest = int(row["latest_streak"]) if row["last_date"] == as_of.isoformat() else 0
    result = dict(row)
    result["quantity_evidence_missing"] = not normalized
    for target in (45, 130):
        missing = max(0, target - longest)
        additional = max(0, target - latest) if missing else 0
        result[f"missing_best_{target}"] = missing
        result[f"additional_daily_observations_{target}"] = additional
        # A daily download does not guarantee a new daily product observation.
        result[f"conditional_projection_{target}"] = (
            (as_of + timedelta(days=additional)).isoformat() if normalized and missing else None
        )
    return result


def summarize(rows: list[dict[str, Any]], as_of: date) -> dict[str, Any]:
    shortfalls = [series_shortfall(row, as_of) for row in rows]
    return {
        "series": len(rows),
        "quantity_evidence_missing": sum(row["quantity_evidence_missing"] for row in shortfalls),
        "gates": {str(target): {
            "series_short": sum(row[f"missing_best_{target}"] > 0 for row in shortfalls),
            "missing_days_total": sum(row[f"missing_best_{target}"] for row in shortfalls),
            "maximum_missing_days": max(
                (row[f"missing_best_{target}"] for row in shortfalls), default=0),
        } for target in (45, 130)},
        "series_shortfalls": shortfalls,
        "projection_assumption": (
            "Projection only: one unambiguous observation per product/store/currency/basis "
            "on every future date, with uninterrupted collection. Stale streaks restart. "
            "Package-basis series have no normalized completion date without dated quantity "
            "evidence. These dates do not establish revision availability or authorize training."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path("data/open_prices/state.sqlite3"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/readiness-blockers"))
    parser.add_argument("--as-of", type=datetime.fromisoformat,
                        default=datetime.now(UTC))
    args = parser.parse_args(argv)
    if args.output_dir.resolve() == args.state.resolve() or args.state.resolve().is_relative_to(
        args.output_dir.resolve()
    ):
        parser.error("Output directory must not contain the source database")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    series_file = args.output_dir / "series.csv"
    report = assess_readiness(args.state, as_of=args.as_of, series_output_path=series_file)
    with series_file.open(encoding="utf-8", newline="") as source:
        result = summarize(list(csv.DictReader(source)), report.as_of.date())
    result.update({"as_of": report.as_of.isoformat(), "state_sha256": report.state_sha256,
                   "decision": report.decision, "reasons": report.reasons,
                   "collection": report.collection.model_dump(mode="json")
                   if report.collection else None})
    (args.output_dir / "blockers.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "series_shortfalls"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
