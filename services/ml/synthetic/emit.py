"""Write reproducible simulation artifacts without publishing to live services."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from services.ml.synthetic.truth import evaluate_baseline

if TYPE_CHECKING:
    from services.ml.synthetic.generator import SyntheticDataset


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def write_dataset(dataset: SyntheticDataset, output_dir: Path) -> dict[str, int]:
    """Materialize labeled events, truth, source payloads and reproducibility metadata."""
    diagnostics = evaluate_baseline(dataset.events, dataset.truth)
    output_dir.mkdir(parents=True, exist_ok=True)
    with (
        (output_dir / "events.jsonl").open("w", encoding="utf-8", newline="\n") as events_file,
        (output_dir / "source_payloads.jsonl").open(
            "w", encoding="utf-8", newline="\n"
        ) as sources_file,
    ):
        for event in dataset.events:
            events_file.write(canonical_json(event) + "\n")
            payload = {key: value for key, value in event.items() if key != "source_sha256"}
            sources_file.write(
                canonical_json(
                    {
                        "source_sha256": event["source_sha256"],
                        "payload": payload,
                        "is_synthetic": True,
                        "region": "synthetic",
                    }
                )
                + "\n"
            )
    with (output_dir / "ground_truth.jsonl").open(
        "w", encoding="utf-8", newline="\n"
    ) as truth_file:
        for label in dataset.truth:
            truth_file.write(canonical_json(label.to_record()) + "\n")
    manifest = {
        "is_synthetic": True,
        "region": "synthetic",
        "usage": "Simulation only. Never include in real retailer metrics.",
        "config": dataset.config.model_dump(mode="json"),
        "sku_profiles": [asdict(profile) for profile in dataset.profiles],
        "event_count": len(dataset.events),
        "truth_count": len(dataset.truth),
        "diagnostics": asdict(diagnostics),
    }
    (output_dir / "manifest.json").write_text(
        canonical_json(manifest) + "\n", encoding="utf-8", newline="\n"
    )
    return {
        "skus": len(dataset.profiles),
        "events": len(dataset.events),
        "truth": len(dataset.truth),
    }
