"""Synthetic practice pack for the isolated browser and CLI evidence dry run."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

from services.ml.matching.review_study import build_blind_review_study
from tests.test_matching_review_study import (
    _build_multi_component_products,
    _make_bundle_file,
    _make_capture_manifest,
    _make_pilot_labels,
)


def main() -> None:
    root = Path(sys.argv[1])
    now = datetime.now(UTC)
    products = _build_multi_component_products(available_at=now)
    build_blind_review_study(
        study_id="fixture-practice-browser", study_mode="practice", budget_per_arm=3,
        capture_manifest=_make_capture_manifest(products, captured_at=now, source_fetched_at=now),
        products=products, bundle_path=_make_bundle_file(root / "fixture-bundle.json"),
        pilot_labels_path=_make_pilot_labels(root / "fixture-pilot.jsonl", [(1, 2, "fixture")]),
        out_dir=root / "fixture-study", as_of=now,
    )


if __name__ == "__main__":
    main()
