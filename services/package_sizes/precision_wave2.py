"""Freeze an independent second verification wave and score both frozen samples."""

from __future__ import annotations

import argparse
import json
import random
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import fields
from pathlib import Path
from typing import Any

from services.package_sizes.events import PackageSizeEvent
from services.package_sizes.precision import (
    DEFAULT_MANIFEST,
    IMMUTABLE_COLUMNS,
    build_precision_manifest,
    export_blank_verification_sheet,
    finite_population_interval,
    manifest_sha256,
    read_sheet,
    score_precision,
)
from services.package_sizes.verification import (
    build_verification_sample,
    verification_row,
    verification_strata,
)

WAVE2_MANIFEST = DEFAULT_MANIFEST.with_name("verification_wave2_manifest.json")
WAVE2_SEED = 20261219
RECOMMENDED_TOTAL = 180


def allocate_total(wave1: dict[str, Any], target: int) -> dict[str, int]:
    """Fill the least sampled population fraction first, without grading information."""
    populations = wave1["stratum_populations"]
    counts = Counter(row["stratum"] for row in wave1["sample"])
    if (
        set(counts) != set(populations)
        or sum(counts.values()) != wave1["sample_size"]
        or not wave1["sample_size"] < target <= sum(populations.values())
        or any(not 0 < counts[k] <= n for k, n in populations.items())
    ):
        raise ValueError("Invalid wave allocation")
    while sum(counts.values()) < target:
        key = min(
            (k for k in populations if counts[k] < populations[k]),
            key=lambda k: (counts[k] / populations[k], k),
        )
        counts[key] += 1
    return dict(sorted(counts.items()))


def planning_width(wave1: dict[str, Any], target: int, assumed_precision: float) -> float:
    """Return width in percentage points for rounded hypothetical successes per stratum."""
    if not 0 <= assumed_precision <= 1:
        raise ValueError("Invalid assumed precision")
    populations = wave1["stratum_populations"]
    counts = allocate_total(wave1, target)
    width = 0
    for key, n in counts.items():
        lo, hi = finite_population_interval(
            int(assumed_precision * n + 0.5),
            n,
            populations[key],
            tail_alpha=0.05 / (2 * len(populations)),
        )
        width += hi - lo
    return 100 * width / sum(populations.values())


def load_retained_events(path: Path, wave1: dict[str, Any]) -> list[PackageSizeEvent]:
    """Read the stored primary population in extraction order, with the frozen archive hash."""
    columns = ", ".join(field.name for field in fields(PackageSizeEvent))
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            f"SELECT {columns} FROM fdc_package_size_events "
            "WHERE zip_sha256 = ? ORDER BY id",
            (wave1["zip_sha256"],),
        )
        events = [PackageSizeEvent(**dict(row)) for row in rows]
    if len(events) != wave1["population_size"]:
        raise ValueError("Stored population does not match the frozen population size")
    return events


def build_wave2(
    events: list[PackageSizeEvent], wave1: dict[str, Any], target: int
) -> dict[str, Any]:
    """Replay wave 1 exactly, then sample uniformly from each remaining stratum."""
    replay_rows = [
        verification_row(key, event)
        for key, event in build_verification_sample(events, sample_size=wave1["sample_size"])
    ]
    replay = build_precision_manifest(events, replay_rows, zip_sha256=wave1["zip_sha256"])
    if replay != wave1:
        raise ValueError("Wave 1 does not replay exactly against the retained population")
    counts = allocate_total(wave1, target)
    first_ids = {row["event_id"] for row in wave1["sample"]}
    first_counts = Counter(row["stratum"] for row in wave1["sample"])
    rng = random.Random(WAVE2_SEED)
    sample = []
    for key, bucket in sorted(verification_strata(events).items()):
        remaining = [event for event in bucket if event.event_id not in first_ids]
        chosen = rng.sample(remaining, counts[key] - first_counts[key])
        for event in sorted(chosen, key=lambda ev: (ev.modified_date_after, ev.event_id)):
            row = verification_row(key, event)
            sample.append({col: row[col] for col in IMMUTABLE_COLUMNS})
    return {
        **{key: wave1[key] for key in (
            "schema_version", "zip_sha256", "population_sha256",
            "population_size", "stratum_populations",
        )},
        "sample_size": len(sample),
        "wave1_sha256": manifest_sha256(wave1),
        "seed": WAVE2_SEED,
        "total_sample_size": target,
        "sample": sample,
    }


def combine_manifests(wave1: dict[str, Any], wave2: dict[str, Any]) -> dict[str, Any]:
    """Bind the second wave to the first and enforce the frozen allocation and disjoint IDs."""
    if (
        any(wave2[key] != wave1[key] for key in (
            "schema_version", "zip_sha256", "population_sha256",
            "population_size", "stratum_populations",
        ))
        or wave2["wave1_sha256"] != manifest_sha256(wave1)
        or wave2["seed"] != WAVE2_SEED
        or wave2["sample_size"] != len(wave2["sample"])
        or wave1["sample_size"] + wave2["sample_size"] != wave2["total_sample_size"]
    ):
        raise ValueError("Wave 2 manifest does not match wave 1")
    sample = wave1["sample"] + wave2["sample"]
    ids = [row["event_id"] for row in sample]
    if (
        len(ids) != len(set(ids))
        or any(set(row) != set(IMMUTABLE_COLUMNS) for row in sample)
        or Counter(row["stratum"] for row in sample)
        != allocate_total(wave1, wave2["total_sample_size"])
    ):
        raise ValueError("Invalid combined sample IDs, metadata or allocation")
    return {**wave1, "sample_size": len(sample), "sample": sample}


def score_combined(
    first_rows: list[dict[str, str]],
    second_rows: list[dict[str, str]],
    wave1: dict[str, Any],
    wave2: dict[str, Any],
) -> dict[str, Any]:
    """Require both original sheets independently, then apply the existing interval method."""
    combined = combine_manifests(wave1, wave2)
    for rows, manifest in ((first_rows, wave1), (second_rows, wave2)):
        ids = [row.get("event_id") for row in rows]
        if len(ids) != len(set(ids)) or set(ids) != {
            row["event_id"] for row in manifest["sample"]
        }:
            raise ValueError("Incomplete or mismatched wave sample IDs")
    return score_precision(first_rows + second_rows, combined)


def require_external_sheet(path: Path) -> None:
    """Reject outputs within this checkout or any other Git repository."""
    resolved = path.resolve()
    repo = Path(__file__).resolve().parents[2]
    if resolved.is_relative_to(repo) or any(
        (parent / ".git").exists() for parent in resolved.parents
    ):
        raise ValueError("Wave 2 sheet must live outside the repository")
    if resolved.exists():
        raise ValueError("Refusing to overwrite an existing sheet")


def freeze_wave2(
    sqlite_path: Path, sheet_path: Path, manifest_path: Path, wave1: dict[str, Any]
) -> int:
    """Freeze metadata before exporting a blank sheet, without replacing either file."""
    require_external_sheet(sheet_path)
    if manifest_path.resolve() == sheet_path.resolve() or manifest_path.exists():
        raise ValueError("Refusing to overwrite the manifest or use it as a sheet")
    manifest = build_wave2(load_retained_events(sqlite_path, wave1), wave1, RECOMMENDED_TOTAL)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(manifest, indent=2) + "\n")
    return export_blank_verification_sheet(sheet_path, manifest_path=manifest_path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wave1-manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--wave2-manifest", type=Path, default=WAVE2_MANIFEST)
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("generate")
    generate.add_argument("--sqlite", type=Path, required=True)
    generate.add_argument("--sheet", type=Path, required=True)
    score = commands.add_parser("score")
    score.add_argument("--wave1-sheet", type=Path, required=True)
    score.add_argument("--wave2-sheet", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        first = json.loads(args.wave1_manifest.read_text("utf-8"))
        if args.command == "generate":
            count = freeze_wave2(args.sqlite, args.sheet, args.wave2_manifest, first)
            print(json.dumps({"exported_rows": count, "total": count + first["sample_size"]}))
        else:
            second = json.loads(args.wave2_manifest.read_text("utf-8"))
            result = score_combined(
                read_sheet(args.wave1_sheet), read_sheet(args.wave2_sheet), first, second
            )
            print(json.dumps(result, indent=2))
    except (OSError, ValueError, KeyError, sqlite3.Error) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
