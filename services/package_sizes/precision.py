"""Score completed stratified owner sheets against a frozen sampling manifest."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from math import comb
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from services.package_sizes.events import PackageSizeEvent
from services.package_sizes.verification import VERIFICATION_COLUMNS, verification_strata

IMMUTABLE_COLUMNS = tuple(
    c
    for c in VERIFICATION_COLUMNS
    if c
    not in {
        "owner_verdict",
        "owner_notes",
    }
)
DEFAULT_MANIFEST = Path(__file__).with_name("verification_manifest.json")
_FORBIDDEN_EXPORT_ROOTS = ("apps/web", "services", "docs", ".github", "scripts", "tests", "e2e")


def _assert_private_output_path(path: Path) -> None:
    resolved = path.resolve()
    repo_root = Path(__file__).resolve().parents[2]
    for rel in _FORBIDDEN_EXPORT_ROOTS:
        forbidden = (repo_root / rel).resolve()
        if resolved.is_relative_to(forbidden):
            raise ValueError(
                f"Private verification sheets and reports cannot live inside tracked path: {rel}"
            )


def _write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w", dir=path.parent, delete=False, encoding="utf-8", newline=""
        ) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def export_blank_verification_sheet(
    output_path: Path,
    *,
    manifest_path: Path = DEFAULT_MANIFEST,
) -> int:
    """Reconstruct an ungraded 60-event CSV copy from the frozen manifest."""
    _assert_private_output_path(output_path)
    if output_path.exists():
        raise ValueError(
            f"Refusing to overwrite existing sheet {output_path}; write to a new copy instead"
        )
    manifest = json.loads(manifest_path.read_text("utf-8"))
    sample = manifest.get("sample")
    populations = manifest.get("stratum_populations")
    if (
        manifest.get("schema_version") != 1
        or not isinstance(sample, list)
        or not isinstance(populations, dict)
        or len(sample) != manifest.get("sample_size")
        or sum(populations.values()) != manifest.get("population_size")
    ):
        raise ValueError("Invalid precision manifest")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w", dir=output_path.parent, delete=False, encoding="utf-8", newline=""
        ) as handle:
            temporary = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=VERIFICATION_COLUMNS)
            writer.writeheader()
            for row in sample:
                if not isinstance(row, dict) or any(
                    col not in row for col in IMMUTABLE_COLUMNS
                ):
                    raise ValueError("Manifest sample row is missing required metadata columns")
                out_row = {col: str(row[col]) for col in IMMUTABLE_COLUMNS}
                out_row["owner_verdict"] = ""
                out_row["owner_notes"] = ""
                writer.writerow(out_row)
        temporary.replace(output_path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return len(sample)


def read_sheet(path: Path) -> list[dict[str, str]]:
    """Read CSV without logging any owner notes or row contents."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or (
            len(reader.fieldnames) != len(VERIFICATION_COLUMNS)
            or set(reader.fieldnames) != set(VERIFICATION_COLUMNS)
        ):
            raise ValueError("Sheet columns do not match the verification contract")
        rows = list(reader)
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError("Malformed verification CSV")
    return rows


def build_precision_manifest(
    events: list[PackageSizeEvent],
    reference_rows: list[dict[str, str]],
    *,
    zip_sha256: str,
) -> dict[str, Any]:
    """Freeze sample metadata and stratum populations, excluding all owner annotations."""
    strata = verification_strata(events)
    lookup = {event.event_id: (name, event) for name, bucket in strata.items() for event in bucket}
    ids = [row["event_id"] for row in reference_rows]
    if not ids or len(ids) != len(set(ids)) or not set(ids) <= lookup.keys():
        raise ValueError("Reference sample is empty, duplicated or outside the population")
    for row in reference_rows:
        stratum, event = lookup[row["event_id"]]
        if (
            row["stratum"] != stratum
            or row["parsed_before"] != f"{event.before_value:.4f}"
            or row["parsed_after"] != f"{event.after_value:.4f}"
            or row["change_pct"] != f"{event.pct_change * 100:.2f}"
            or row["package_weight_before"] != event.package_weight_before
            or row["package_weight_after"] != event.package_weight_after
            or row["unit"] != event.base_unit
            or row["direction"] != event.direction
        ):
            raise ValueError("Reference sheet does not match the population")
    if set(row["stratum"] for row in reference_rows) != set(strata):
        raise ValueError("Reference sample must cover every populated stratum")
    population = sorted(
        (
            e.event_id,
            e.before_value,
            e.after_value,
            e.base_unit,
            e.direction,
            e.category,
            e.modified_year,
        )
        for e in events
    )
    return {
        "schema_version": 1,
        "zip_sha256": zip_sha256,
        "population_sha256": hashlib.sha256(json.dumps(population).encode()).hexdigest(),
        "population_size": len(events),
        "sample_size": len(reference_rows),
        "stratum_populations": {name: len(bucket) for name, bucket in sorted(strata.items())},
        "sample": [{key: row[key] for key in IMMUTABLE_COLUMNS} for row in reference_rows],
    }


def finite_population_interval(
    successes: int,
    sample_size: int,
    population_size: int,
    *,
    tail_alpha: float,
) -> tuple[int, int]:
    """Invert hypergeometric tails for exact integer population-success limits."""
    if not (0 <= successes <= sample_size <= population_size and sample_size > 0):
        raise ValueError("Invalid finite population counts")
    if not 0 < tail_alpha < 0.5:
        raise ValueError("Invalid tail probability")
    denominator = comb(population_size, sample_size)

    def tail(k: int, upper: bool) -> float:
        low = max(0, sample_size - (population_size - k))
        high = min(sample_size, k)
        values = (
            range(max(low, successes), high + 1)
            if upper
            else range(
                low,
                min(high, successes) + 1,
            )
        )
        return (
            sum(comb(k, x) * comb(population_size - k, sample_size - x) for x in values)
            / denominator
        )

    low, high = successes, population_size - sample_size + successes
    left, right = low, high
    while left < right:
        mid = (left + right) // 2
        if tail(mid, True) >= tail_alpha:
            right = mid
        else:
            left = mid + 1
    lower = left
    left, right = low, high
    while left < right:
        mid = (left + right + 1) // 2
        if tail(mid, False) >= tail_alpha:
            left = mid
        else:
            right = mid - 1
    return lower, left


def manifest_sha256(manifest: dict[str, Any]) -> str:
    """Bind the score to canonical frozen manifest content, independent of line endings."""
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def score_precision(rows: list[dict[str, str]], manifest: dict[str, Any]) -> dict[str, Any]:
    """Require the complete frozen sample and report both treatments of unsure verdicts."""
    expected = {row["event_id"]: row for row in manifest["sample"]}
    populations = manifest["stratum_populations"]
    if (
        manifest["schema_version"] != 1
        or not populations
        or any(type(n) is not int or n <= 0 for n in populations.values())
        or sum(populations.values()) != manifest["population_size"]
        or len(expected) != manifest["sample_size"]
    ):
        raise ValueError("Invalid precision manifest")
    ids = [row.get("event_id") for row in rows]
    if len(ids) != len(set(ids)) or set(ids) != expected.keys():
        raise ValueError("Incomplete or mismatched sample IDs")
    by_stratum: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        if any(row.get(key) != expected[row["event_id"]][key] for key in IMMUTABLE_COLUMNS):
            raise ValueError("Sheet metadata differs from the frozen sample")
        verdict = row.get("owner_verdict", "").strip()
        if verdict not in {"real", "false", "unsure"}:
            raise ValueError("Every owner verdict must be real, false or unsure")
        by_stratum[row["stratum"]].append(verdict)
    if set(by_stratum) != set(populations):
        raise ValueError("Sheet must cover every populated stratum")
    total = manifest["population_size"]
    scenarios = {}
    for unsure_correct in (False, True):
        estimate = 0.0
        lower = upper = 0
        strata = []
        for name, verdicts in sorted(by_stratum.items()):
            n, population = len(verdicts), populations[name]
            correct = sum(v == "real" or (unsure_correct and v == "unsure") for v in verdicts)
            lo, hi = finite_population_interval(
                correct,
                n,
                population,
                tail_alpha=0.05 / (2 * len(populations)),
            )
            estimate += population * correct / n
            lower += lo
            upper += hi
            strata.append(
                {
                    "stratum": name,
                    "population": population,
                    "sample": n,
                    "correct": correct,
                    "weight": population / total,
                }
            )
        scenarios["unsure_correct" if unsure_correct else "unsure_wrong"] = {
            "precision_pct": round(100 * estimate / total, 4),
            "ci_low": round(100 * lower / total, 4),
            "ci_high": round(100 * upper / total, 4),
            "strata": strata,
        }
    return {
        "manifest_sha256": manifest_sha256(manifest),
        "population_size": total,
        "sample_size": len(rows),
        "verdict_counts": dict(Counter(row["owner_verdict"].strip() for row in rows)),
        "interval_method": "95% simultaneous Bonferroni hypergeometric stratum bounds",
        "interval_scope": "Conditional on random sampling within each frozen stratum",
        "scenarios": scenarios,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export a blank copy or score a completed owner verification CSV."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--sheet", type=Path, help="Completed verification CSV copy to score")
    mode.add_argument(
        "--export-blank-sheet",
        type=Path,
        help="Write a blank ungraded verification CSV copy from the frozen manifest",
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional private JSON path for scoring output",
    )
    args = parser.parse_args(argv)
    if args.export_blank_sheet is not None:
        if args.output is not None:
            parser.error("--output applies only when scoring --sheet")
        try:
            count = export_blank_verification_sheet(
                args.export_blank_sheet, manifest_path=args.manifest
            )
        except (OSError, ValueError, KeyError) as error:
            parser.error(str(error))
        print(
            json.dumps(
                {
                    "exported_rows": count,
                    "manifest": str(args.manifest),
                    "sheet_path": str(args.export_blank_sheet),
                },
                indent=2,
            )
        )
        return 0

    try:
        if args.output is not None:
            _assert_private_output_path(args.output)
        result = score_precision(
            read_sheet(args.sheet), json.loads(args.manifest.read_text("utf-8"))
        )
        if args.output is not None:
            _write_text_atomic(args.output, json.dumps(result, indent=2) + "\n")
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
