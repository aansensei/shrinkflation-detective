"""Measure retrospective forecast support without filling unobserved daily prices."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Any

from services.ingestion.open_prices_silver import PriceObservation, iter_silver_observations

SERIES_FIELDS = (
    "barcode", "store", "currency", "basis", "observed_days", "conflicting_days",
    "longest_streak", "latest_streak", "missing_days_best_streak",
    "additional_days_after_latest_observation", "last_date", "complete_windows",
)


def _summary(values: list[int]) -> dict[str, int | float | None]:
    ordered = sorted(values)
    return {
        "min": ordered[0] if ordered else None,
        "median": median(ordered) if ordered else None,
        "p90": ordered[math.ceil(0.9 * len(ordered)) - 1] if ordered else None,
        "max": ordered[-1] if ordered else None,
    }


RUN_BINS: tuple[tuple[int, int | None], ...] = (
    (0, 0), (1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, None),
)
GAP_BINS: tuple[tuple[int, int | None], ...] = (
    (1, 1), (2, 7), (8, 14), (15, 30), (31, 60), (61, 90), (91, 365), (366, None),
)


def _bin_counts(
    values: list[int], bounds: tuple[tuple[int, int | None], ...],
) -> list[dict[str, int | None]]:
    counts = Counter(values)
    return [
        {"min_days": low, "max_days": high,
         "count": sum(count for value, count in counts.items()
                      if value >= low and (high is None or value <= high))}
        for low, high in bounds
    ]


def audit_observations(
    rows: Iterable[PriceObservation], *,
    write_series: Callable[[dict[str, Any]], object] | None = None,
) -> dict[str, Any]:
    """Count same-barcode/store/currency/basis histories using unambiguous observed days.

    A complete window is 45 consecutive dates: origin minus 30 through origin
    plus 14. Conflicting same-day prices are excluded, never averaged or filled.
    Availability days describe snapshots, not a reconstructed vintage history.
    """
    series: dict[tuple[str, int, str, str], dict[date, set[Decimal]]] = defaultdict(
        lambda: defaultdict(set)
    )
    input_rows = eligible_rows = 0
    availability: set[date] = set()
    for row in rows:
        input_rows += 1
        if not row.eligible_for_price_history or not row.product_code:
            continue
        if row.price_date is None or row.price is None or row.location_id is None:
            continue
        if row.currency is None:
            continue
        key = (row.product_code, row.location_id, row.currency, row.price_basis)
        series[key][row.price_date].add(row.price)
        eligible_rows += 1
        if row.available_at is not None:
            availability.add(row.available_at.date())
    counts: list[int] = []
    gaps: list[int] = []
    longest_runs: list[int] = []
    histogram: Counter[int] = Counter()
    observed = ambiguous = pairs = spans = windows = window_series = pair_series = 0
    first: date | None = None
    last: date | None = None
    normalized_windows = 0
    series_items = sorted(series.items()) if write_series is not None else series.items()
    for series_key, days in series_items:
        observed += len(days)
        conflicts = sum(len(prices) > 1 for prices in days.values())
        ambiguous += conflicts
        dates = sorted(day for day, prices in days.items() if len(prices) == 1)
        counts.append(len(dates))
        histogram[len(dates)] += 1
        if dates:
            first = min(first, dates[0]) if first else dates[0]
            last = max(last, dates[-1]) if last else dates[-1]
            spans += (dates[-1] - dates[0]).days >= 14
        date_set = set(dates)
        exact_pairs = sum(day + timedelta(days=14) in date_set for day in dates)
        pairs += exact_pairs
        pair_series += exact_pairs > 0
        run = longest = int(bool(dates))
        series_windows = 0
        for previous, current in zip(dates, dates[1:], strict=False):
            gap = (current - previous).days
            gaps.append(gap)
            run = run + 1 if gap == 1 else 1
            longest = max(longest, run)
            series_windows += run >= 45
        windows += series_windows
        if series_key[3] in {"kg", "l", "unit"}:
            normalized_windows += series_windows
        window_series += series_windows > 0
        longest_runs.append(longest)
        if write_series is not None:
            write_series(dict(zip(SERIES_FIELDS, (
                *series_key, len(dates), conflicts, longest, run, max(0, 45 - longest),
                max(0, 45 - run), dates[-1].isoformat() if dates else None, series_windows,
            ), strict=True)))
    readiness_reasons = []
    if normalized_windows == 0:
        readiness_reasons.append("no_complete_normalized_45_day_window")
    if not any(run >= 130 for run in longest_runs):
        readiness_reasons.append("no_130_day_screening_streak")
    readiness_reasons.append("historical_revision_availability_unverified")
    return {
        "input_rows": input_rows, "eligible_barcode_rows": eligible_rows,
        "series": len(series), "observed_series_dates": observed,
        "conflicting_series_dates": ambiguous,
        "unambiguous_series_dates": sum(counts),
        "first_price_date": first.isoformat() if first else None,
        "last_price_date": last.isoformat() if last else None,
        "snapshot_availability_days": len(availability),
        "date_counts": _summary(counts), "date_count_histogram": dict(sorted(histogram.items())),
        "series_at_least_dates": {str(n): sum(value >= n for value in counts)
                                  for n in (2, 14, 30, 60, 90)},
        "gaps_days": _summary(gaps), "gap_pairs": len(gaps),
        "consecutive_day_pairs": sum(gap == 1 for gap in gaps),
        "series_with_14_day_span": spans, "exact_14_day_pairs": pairs,
        "series_with_exact_14_day_pair": pair_series,
        "complete_45_day_windows": windows, "series_with_complete_45_day_window": window_series,
        "longest_daily_run": _summary(longest_runs),
        "longest_run_bins": _bin_counts(longest_runs, RUN_BINS),
        "gap_bins": _bin_counts(gaps, GAP_BINS),
        "series_with_130_day_run": sum(run >= 130 for run in longest_runs),
        "real_training_gate": {"decision": "NO GO", "reasons": readiness_reasons,
                               "complete_normalized_windows": normalized_windows},
    }



def build_distribution_artifact(state: Path, as_of: datetime) -> dict[str, Any]:
    """Export only aggregate bins from the same read-only feasibility audit."""
    with state.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    audit = audit_observations(iter_silver_observations(state, as_of))
    with state.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != digest:
            raise ValueError("Source state changed during feasibility audit")
    return {
        "schema_version": 1,
        "as_of": as_of.isoformat(),
        "computed_at": datetime.now(UTC).isoformat(),
        "state_sha256": digest,
        "required_run_days": 45,
        "series": audit["series"],
        "unambiguous_series_dates": audit["unambiguous_series_dates"],
        "conflicting_series_dates": audit["conflicting_series_dates"],
        "snapshot_availability_days": audit["snapshot_availability_days"],
        "gap_pairs": audit["gap_pairs"],
        "observed_max_run_days": audit["longest_daily_run"]["max"],
        "median_gap_days": audit["gaps_days"]["median"],
        "longest_run_bins": audit["longest_run_bins"],
        "gap_bins": audit["gap_bins"],
    }

def render_report(result: dict[str, Any], as_of: datetime, state_sha256: str) -> str:
    """Render computed audit numbers and the explicit training eligibility rule."""
    lines = [
        "# Forecast feasibility", "",
        f"Computed at {as_of.isoformat()} from the local Open Prices state.",
        f"Source state SHA-256: `{state_sha256}`.", "",
        "## Measured retrospective histories", "",
        "Series keys are barcode, store, currency and price basis. Category-only rows",
        "are excluded. Invalid and duplicate observations are excluded. Conflicting",
        "same-day prices remain counted as conflicts but cannot supply a training date.", "",
        "| Metric | Computed value |", "| --- | --- |",
    ]
    for key in (
        "input_rows", "eligible_barcode_rows", "series", "observed_series_dates",
        "conflicting_series_dates", "unambiguous_series_dates", "first_price_date",
        "last_price_date", "snapshot_availability_days", "gap_pairs", "consecutive_day_pairs",
        "series_with_14_day_span", "exact_14_day_pairs", "series_with_exact_14_day_pair",
        "complete_45_day_windows", "series_with_complete_45_day_window", "series_with_130_day_run",
    ):
        lines.append(f"| {key} | {result[key]} |")
    for family in ("date_counts", "gaps_days", "longest_daily_run"):
        for statistic, value in result[family].items():
            lines.append(f"| {family}.{statistic} | {value} |")
    for threshold, count in result["series_at_least_dates"].items():
        lines.append(f"| Series with at least {threshold} unambiguous dates | {count} |")
    lines.extend([
        "", "## Training interpretation", "",
        f"Real model training: **{result['real_training_gate']['decision']}**.",
        "Gate reasons: " + ", ".join(result["real_training_gate"]["reasons"]) + ".", "",
        "A long span is not a daily series. Exact 14-day pairs require an actually",
        "observed target date. A complete feature-target window requires every date",
        "from origin minus 30 through origin plus 14, including the origin. No forward",
        "fill, interpolation or current package size is used in these counts.", "",
        "The stricter retrospective screening threshold is a 130-day consecutive run:",
        "30 initial labeled origins, a 14-day purge and three 14-origin validation blocks,",
        "plus 44 days for feature and target endpoints. This is a feasibility screen,",
        "not a fitted model result, and does not reserve a calibration or final test fold.", "",
        "Real package shelf-price data may support descriptive analysis and sparse",
        "last-observation benchmarks, evaluated only on observed targets. Retrospective",
        "research must label snapshot availability limits. Current product metadata",
        "cannot establish historical unit prices or shrinkage.", "",
        f"The audit finds {result['series_with_complete_45_day_window']} series with at least",
        "one complete daily window and",
        f"{result['series_with_130_day_run']} series passing the stricter run threshold.",
        "These counts alone do not establish independent series or valid coverage.", "",
        "Do not train or advertise the production 14-day normalized-price model from",
        "these package histories. Daily quantity evidence, point-in-time price revisions,",
        "separate temporal calibration and holdout data are still required. Use explicitly",
        "labeled synthetic data to exercise dense feature engineering, quantile training,",
        "calibration, attribution and shrinkage decisions until those requirements are met.",
        "No model was fitted and no predictive accuracy or coverage is claimed here.", "",
        "## Reproduction", "", "```powershell",
        ".venv/Scripts/python.exe -m services.ml.forecast_feasibility", "```", "",
        "The command reads SQLite with mode=ro and writes this report plus the complete",
        "computed histogram to data/open_prices/silver/feasibility.json. It also writes",
        "feasibility-series.csv next to the JSON. Each barcode/store/currency/basis row",
        "gives the historical best deficit and the days required to extend the latest",
        "streak from its last observed date without a further gap. None of these outputs",
        "triggers collection, training, remote database writes or workflow changes.", "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path("data/open_prices/state.sqlite3"))
    parser.add_argument("--report", type=Path, default=Path("docs/FORECAST_FEASIBILITY.md"))
    parser.add_argument(
        "--output", type=Path, default=Path("data/open_prices/silver/feasibility.json")
    )
    parser.add_argument("--as-of", type=datetime.fromisoformat, default=datetime.now(UTC))
    parser.add_argument("--distribution-output", type=Path, default=None,
                        help="Write aggregate-only public distribution instead of row-level report")
    args = parser.parse_args()
    if args.distribution_output is not None:
        artifact = build_distribution_artifact(args.state, args.as_of)
        args.distribution_output.parent.mkdir(parents=True, exist_ok=True)
        args.distribution_output.write_text(
            json.dumps(artifact, indent=2) + "\n", encoding="utf-8",
        )
        return 0
    with args.state.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    series_output = args.output.with_name(args.output.stem + "-series.csv")
    with series_output.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=SERIES_FIELDS)
        writer.writeheader()
        result = audit_observations(
            iter_silver_observations(args.state, args.as_of), write_series=writer.writerow,
        )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(result, args.as_of, digest), encoding="utf-8")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({
        "as_of": args.as_of.isoformat(), "state_sha256": digest, "is_synthetic": False, **result,
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Real model training: {result['real_training_gate']['decision']}")
    print(json.dumps({key: value for key, value in result.items()
                      if key != "date_count_histogram"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
