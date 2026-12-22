"""Publish only aggregate precision after replaying the private frozen-sheet score."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from services.package_sizes.precision import (
    DEFAULT_MANIFEST,
    _write_text_atomic,
    read_sheet,
    score_precision,
)

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_PRECISION = ROOT / "apps/web/public/data/package-size-precision.json"
README = ROOT / "README.md"


def public_precision(
    score: dict[str, Any], sheet: Path, manifest: dict[str, Any]
) -> dict[str, Any]:
    """Recompute the score from the complete sheet; expose only aggregate scenario bounds."""
    expected = score_precision(read_sheet(sheet), manifest)
    if score != expected:
        raise ValueError("Score does not match the complete frozen sheet and manifest")
    return {
        "schema_version": 1,
        "manifest_sha256": expected["manifest_sha256"],
        "zip_sha256": manifest["zip_sha256"],
        "population_size": expected["population_size"],
        "sample_size": expected["sample_size"],
        "scenarios": {
            name: {key: scenario[key] for key in ("precision_pct", "ci_low", "ci_high")}
            for name, scenario in expected["scenarios"].items()
        },
    }


def precision_sentence(artifact: dict[str, Any]) -> str:
    """Describe both treatments of unsure, without publishing individual annotations."""
    wrong = artifact["scenarios"]["unsure_wrong"]
    correct = artifact["scenarios"]["unsure_correct"]
    return (
        f"Event precision from {artifact['sample_size']} frozen stratified events graded by "
        "the project owner is "
        f"{wrong['precision_pct']:.2f}% (95% interval {wrong['ci_low']:.2f}% to "
        f"{wrong['ci_high']:.2f}%) counting unsure as wrong, or "
        f"{correct['precision_pct']:.2f}% (95% interval {correct['ci_low']:.2f}% to "
        f"{correct['ci_high']:.2f}%) counting unsure as correct, conditional on random "
        "sampling within strata."
    )


def render_readme(readme: str, artifact: dict[str, Any]) -> str:
    """Update the two bounded precision claims without touching unrelated README prose."""
    return replace_claims(readme, precision_sentence(artifact))


def replace_claims(readme: str, sentence: str) -> str:
    """Put one sentence inside each of the two README precision markers."""

    def replace_claim(match: re.Match[str]) -> str:
        return match.group(1) + sentence + match.group(2)

    for marker in ("precision-summary", "precision-study"):
        pattern = rf"(<!-- {marker} -->).*?(<!-- /{marker} -->)"
        readme, count = re.subn(pattern, replace_claim, readme, flags=re.S)
        if count != 1:
            raise ValueError(f"Expected exactly one README {marker} marker")
    return readme


def publish_precision(
    score_path: Path, sheet: Path, *, manifest_path: Path, output: Path, readme: Path
) -> dict[str, Any]:
    """Validate both inputs and prepare both outputs before replacing either file."""
    score = json.loads(score_path.read_text("utf-8"))
    manifest = json.loads(manifest_path.read_text("utf-8"))
    artifact = public_precision(score, sheet, manifest)
    rendered = render_readme(readme.read_text("utf-8"), artifact)
    _write_text_atomic(output, json.dumps(artifact, indent=2) + "\n")
    _write_text_atomic(readme, rendered)
    return artifact


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sheet", type=Path, required=True)
    parser.add_argument("--score", type=Path, required=True)
    args = parser.parse_args()
    try:
        publish_precision(
            args.score, args.sheet, manifest_path=DEFAULT_MANIFEST,
            output=PUBLIC_PRECISION, readme=README,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print("Validated precision aggregate and updated README. No private rows published.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
