"""Release gate for the two wave precision aggregate.

Both private sheets are scored again against their frozen manifests, and only aggregates are
written. The first wave artifact is read by nothing here and stays as published.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from services.package_sizes.precision import (
    DEFAULT_MANIFEST,
    IMMUTABLE_COLUMNS,
    _write_text_atomic,
    manifest_sha256,
    read_sheet,
)
from services.package_sizes.precision_wave2 import WAVE2_MANIFEST, score_combined
from services.package_sizes.publish_precision import README, ROOT, replace_claims

PUBLIC_COMBINED = ROOT / "apps/web/public/data/package-size-precision-combined.json"


def apply_regrade(
    second_rows: list[dict[str, str]], regrade_rows: list[dict[str, str]]
) -> list[dict[str, str]]:
    """Replace second wave verdicts with a later pass over the same, unaltered events."""
    original = {row["event_id"]: row for row in second_rows}
    later = {row["event_id"]: row for row in regrade_rows}
    if len(later) != len(regrade_rows) or not set(later) <= set(original):
        raise ValueError("Regraded rows must be distinct second wave events")
    for event, row in later.items():
        if any(row.get(key) != original[event].get(key) for key in IMMUTABLE_COLUMNS):
            raise ValueError("Regraded rows altered immutable columns")
    return [later.get(row["event_id"], row) for row in second_rows]


def public_combined(
    score: dict[str, Any],
    first_rows: list[dict[str, str]],
    second_rows: list[dict[str, str]],
    wave1: dict[str, Any],
    wave2: dict[str, Any],
    *,
    records_opened: int,
    regrade_rows: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Return the aggregate artifact, or raise if the score does not replay from both sheets.

    records_opened is the number of second wave events whose USDA record page the grader opened.
    regrade_rows are second wave events graded again after the results were seen. The artifact
    states how many there were and how many verdicts they changed.
    """
    original = {row["event_id"]: row.get("owner_verdict") for row in second_rows}
    second_rows = apply_regrade(second_rows, regrade_rows or [])
    changed = sum(row.get("owner_verdict") != original[row["event_id"]] for row in second_rows)
    expected = score_combined(first_rows, second_rows, wave1, wave2)
    if score != expected:
        raise ValueError("Score does not match both complete sheets and frozen manifests")
    if not 0 <= records_opened <= len(second_rows):
        raise ValueError("records_opened must lie within the second wave sample")

    def wave(rows: list[dict[str, str]]) -> dict[str, int]:
        unsure = sum(row["owner_verdict"] == "unsure" for row in rows)
        return {"sample_size": len(rows), "unsure": unsure}

    return {
        "schema_version": 1,
        "wave1_manifest_sha256": manifest_sha256(wave1),
        "wave2_manifest_sha256": manifest_sha256(wave2),
        "manifest_sha256": expected["manifest_sha256"],
        "zip_sha256": wave1["zip_sha256"],
        "population_size": expected["population_size"],
        "sample_size": expected["sample_size"],
        "waves": {
            "first": wave(first_rows),
            "second": {
                **wave(second_rows),
                "records_opened": records_opened,
                "regraded": len(regrade_rows or []),
                "regrade_changed": changed,
            },
        },
        "scenarios": {
            name: {key: scenario[key] for key in ("precision_pct", "ci_low", "ci_high")}
            for name, scenario in expected["scenarios"].items()
        },
    }


def combined_sentence(artifact: dict[str, Any]) -> str:
    """State both unsure treatments together with how the two waves differ."""
    wrong = artifact["scenarios"]["unsure_wrong"]
    correct = artifact["scenarios"]["unsure_correct"]
    first, second = artifact["waves"]["first"], artifact["waves"]["second"]
    regrade = (
        f" {second['regraded']} second wave events were graded again after the results were "
        f"seen, changing {second['regrade_changed']}."
        if second["regraded"] else ""
    )
    return (
        f"Event precision from {artifact['sample_size']} frozen stratified events graded by "
        "the project owner in two waves is "
        f"{wrong['precision_pct']:.2f}% (95% interval {wrong['ci_low']:.2f}% to "
        f"{wrong['ci_high']:.2f}%) counting unsure as wrong, or "
        f"{correct['precision_pct']:.2f}% (95% interval {correct['ci_low']:.2f}% to "
        f"{correct['ci_high']:.2f}%) counting unsure as correct, conditional on random "
        f"sampling within strata. Unsure verdicts were {first['unsure']} of "
        f"{first['sample_size']} in the first wave and {second['unsure']} of "
        f"{second['sample_size']} in the second, where the grader opened the USDA record for "
        f"{second['records_opened']} events.{regrade}"
    )


def publish_combined(
    score_path: Path,
    wave1_sheet: Path,
    wave2_sheet: Path,
    *,
    records_opened: int,
    wave2_regrade: Path | None = None,
    wave1_manifest: Path,
    wave2_manifest: Path,
    output: Path,
    readme: Path,
) -> dict[str, Any]:
    """Validate every input and render both outputs before replacing either file."""
    artifact = public_combined(
        json.loads(score_path.read_text("utf-8")),
        read_sheet(wave1_sheet),
        read_sheet(wave2_sheet),
        json.loads(wave1_manifest.read_text("utf-8")),
        json.loads(wave2_manifest.read_text("utf-8")),
        records_opened=records_opened,
        regrade_rows=read_sheet(wave2_regrade) if wave2_regrade else None,
    )
    rendered = replace_claims(readme.read_text("utf-8"), combined_sentence(artifact))
    _write_text_atomic(output, json.dumps(artifact, indent=2) + "\n")
    _write_text_atomic(readme, rendered)
    return artifact


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wave1-sheet", type=Path, required=True)
    parser.add_argument("--wave2-sheet", type=Path, required=True)
    parser.add_argument("--score", type=Path, required=True)
    parser.add_argument("--records-opened", type=int, required=True)
    parser.add_argument("--wave2-regrade", type=Path)
    args = parser.parse_args(argv)
    try:
        publish_combined(
            args.score, args.wave1_sheet, args.wave2_sheet,
            records_opened=args.records_opened, wave2_regrade=args.wave2_regrade,
            wave1_manifest=DEFAULT_MANIFEST, wave2_manifest=WAVE2_MANIFEST,
            output=PUBLIC_COMBINED, readme=README,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print("Validated combined precision aggregate and updated README. No private rows published.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
