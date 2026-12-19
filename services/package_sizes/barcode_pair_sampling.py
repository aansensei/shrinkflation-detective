"""Freeze a pooled barcode candidate sample and export a blind blank sheet."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from pathlib import Path
from typing import Any

from services.package_sizes.barcode_pairs import PAIR_TABLE, ROOT
from services.package_sizes.barcode_reference import REFERENCE_TABLE, SCORE_FIELDS

MANIFEST = Path(__file__).with_name("barcode_pairs_manifest.json")
SAMPLE_SIZE = 150
TOP_PER_METHOD = 35
SAMPLE_SEED = 20261219
IMMUTABLE_COLUMNS = (
    "pair_id", "description_older", "description_newer", "raw_older", "raw_newer",
    "modified_date_older", "modified_date_newer", "fdc_url_older", "fdc_url_newer",
)
SHEET_COLUMNS = (*IMMUTABLE_COLUMNS, "owner_label", "owner_notes")


def build_blind_manifest(
    table: dict[str, Any], reference: dict[str, Any], *,
    target: int = SAMPLE_SIZE, top_per_method: int = TOP_PER_METHOD,
) -> dict[str, Any]:
    """Pool fixed top lists, fill from the remainder uniformly and shuffle rows."""
    if table["zip_sha256"] != reference["zip_sha256"]:
        raise ValueError("Pair and score archive provenance differs")
    pairs = {row["pair_id"]: row for row in table["pairs"]}
    scores = {row["pair_id"]: row for row in reference["scores"]}
    if (
        len(pairs) != len(table["pairs"]) or len(scores) != len(reference["scores"])
        or pairs.keys() != scores.keys() or not pairs
        or top_per_method < 1 or target < len(SCORE_FIELDS) * top_per_method
        or any(
            not math.isfinite(row[key]) or not -1 <= row[key] <= 1
            for row in scores.values() for key in SCORE_FIELDS
        )
    ):
        raise ValueError("Invalid pair universe, scores or sample allocation")
    origins: dict[str, list[str]] = {}
    for key in SCORE_FIELDS:
        ranked = sorted(scores, key=lambda ident: (-scores[ident][key], ident))
        for ident in ranked[:top_per_method]:
            origins.setdefault(ident, []).append(f"top_{key}")
    rng = random.Random(SAMPLE_SEED)
    rest = sorted(pairs.keys() - origins.keys())
    for ident in rng.sample(rest, min(target, len(pairs)) - len(origins)):
        origins[ident] = ["random_rest"]
    selected = sorted(origins)
    rng.shuffle(selected)
    sample = [
        {
            **{key: str(pairs[ident][key]) for key in IMMUTABLE_COLUMNS},
            "gtin_older": pairs[ident]["gtin_older"],
            "gtin_newer": pairs[ident]["gtin_newer"],
            "owner_key": pairs[ident]["owner_key"],
            "category": pairs[ident]["category"],
            "change_pct": pairs[ident]["change_pct"],
            "unit": pairs[ident]["unit"],
            "scores": {key: scores[ident][key] for key in SCORE_FIELDS},
            "origin": origins[ident],
        }
        for ident in selected
    ]
    return {
        "schema_version": 1,
        "zip_sha256": table["zip_sha256"],
        "pair_table_sha256": hashlib.sha256(
            json.dumps(table, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "score_table_sha256": hashlib.sha256(
            json.dumps(reference, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "seed": SAMPLE_SEED,
        "top_per_method": top_per_method,
        "population_size": len(pairs),
        "sample_size": len(sample),
        "sample": sample,
    }


def reserve_sheet_path(path: Path) -> None:
    """Reject existing sheets and paths located inside a Git repository."""
    resolved = path.resolve()
    if resolved.is_relative_to(ROOT) or any(
        (parent / ".git").exists() for parent in resolved.parents
    ):
        raise ValueError("Sheet must live outside a repository")
    if resolved.exists():
        raise ValueError("Refusing to overwrite an existing sheet")


def freeze_blind_sample(
    table: dict[str, Any], reference: dict[str, Any], manifest_path: Path, sheet_path: Path,
) -> dict[str, Any]:
    """Write the frozen manifest first, then the shuffled sheet with empty annotations."""
    reserve_sheet_path(sheet_path)
    if manifest_path.resolve() == sheet_path.resolve() or manifest_path.exists():
        raise ValueError("Refusing to overwrite the manifest")
    manifest = build_blind_manifest(table, reference)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(manifest, indent=2) + "\n")
    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    with sheet_path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SHEET_COLUMNS)
        writer.writeheader()
        for row in manifest["sample"]:
            writer.writerow({
                **{key: row[key] for key in IMMUTABLE_COLUMNS},
                "owner_label": "", "owner_notes": "",
            })
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=Path, default=PAIR_TABLE)
    parser.add_argument("--scores", type=Path, default=REFERENCE_TABLE)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--sheet", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        table = json.loads(args.pairs.read_text("utf-8"))
        scores = json.loads(args.scores.read_text("utf-8"))
        manifest = freeze_blind_sample(table, scores, args.manifest, args.sheet)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(json.dumps({
        "sample_size": manifest["sample_size"],
        "population_size": manifest["population_size"],
        "random_rest": sum(row["origin"] == ["random_rest"] for row in manifest["sample"]),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
