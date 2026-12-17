"""Export only the aggregate allocation of the frozen verification sample."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from services.package_sizes.precision import DEFAULT_MANIFEST, manifest_sha256

DEFAULT_OUTPUT = Path("apps/web/public/data/package-size-sample-design.json")


def build_sample_design(manifest: dict[str, Any]) -> dict[str, Any]:
    """Retain stratum counts and the canonical digest, never individual sample rows."""
    populations = manifest["stratum_populations"]
    sample = Counter(row["stratum"] for row in manifest["sample"])
    if (
        manifest["schema_version"] != 1
        or set(populations) != set(sample)
        or sum(populations.values()) != manifest["population_size"]
        or sum(sample.values()) != manifest["sample_size"]
        or any(type(n) is not int or not 0 < sample[key] <= n for key, n in populations.items())
    ):
        raise ValueError("Invalid sample allocation")
    return {
        "schema_version": 1,
        "manifest_sha256": manifest_sha256(manifest),
        "population_size": manifest["population_size"],
        "sample_size": manifest["sample_size"],
        "strata": [
            {"label": label, "population": n, "sample": sample[label]}
            for label, n in sorted(populations.items())
        ],
    }


def export_sample_design(manifest_path: Path, output_path: Path) -> None:
    """Write aggregate counts from the specified immutable manifest."""
    design = build_sample_design(json.loads(manifest_path.read_text("utf-8")))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(design, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    export_sample_design(args.manifest, args.output)


if __name__ == "__main__":
    main()
