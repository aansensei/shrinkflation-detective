"""Prepare blinded reviewer artifacts against the unchanged prospective manifest."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from services.ml.matching.cohort import _write_text_atomic
from services.ml.matching.prospective_eval import (
    DEFAULT_PILOT_LABELS_PATH,
    ProspectiveEvaluationError,
    load_prospective_manifest,
    verify_prospective_manifest,
)
from services.ml.matching.review_study import assess_study_readiness, build_blind_review_study

FROZEN_MANIFEST = Path("services/ml/matching/prospective_manifest.v2.json")


def prepare_study(
    *,
    capture_dir: Path,
    output_dir: Path,
    state_sha256: str,
    manifest_path: Path = FROZEN_MANIFEST,
) -> dict:
    """Produce a fixed-budget pack only when the existing prospective gates pass."""
    manifest = load_prospective_manifest(manifest_path)
    try:
        verify_prospective_manifest(
            manifest,
            pilot_labels_path=DEFAULT_PILOT_LABELS_PATH,
            bundle_path=Path("services/ml/matching/pilot_logreg_bundle.v1.json"),
            verify_code_digests=True,
        )
    except ProspectiveEvaluationError as exc:
        if exc.code != "pilot_labels_hash_mismatch":
            raise
        report = {
            "status": "blocked",
            "reasons": ["frozen_manifest_requires_review"],
            "promotion_allowed": False,
        }
        _write_text_atomic(output_dir / "study-summary.json", json.dumps(report, indent=2) + "\n")
        return report
    kwargs: dict[str, Any] = dict(
        study_mode="prospective",
        capture_dir=capture_dir,
        prospective_manifest=manifest,
        expected_source_state_sha256=state_sha256,
        verify_code_digests=True,
        budget_per_arm=12,
    )
    readiness = assess_study_readiness(**kwargs)
    _write_text_atomic(output_dir / "study-readiness.json", readiness.model_dump_json(indent=2))
    report = {"status": "blocked", "reasons": readiness.reasons, "promotion_allowed": False}
    if readiness.ready:
        result = build_blind_review_study(
            study_id=f"prospective-{readiness.capture_id}",
            **kwargs,
            out_dir=output_dir / "study",
        )
        report.update(status="prepared", reasons=(), study_id=result.pack.study_id)
    _write_text_atomic(output_dir / "study-summary.json", json.dumps(report, indent=2) + "\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-dir", type=Path, required=True)
    parser.add_argument("--state-sha256", required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("data/automation/matching"))
    args = parser.parse_args()
    print(
        json.dumps(
            prepare_study(
                capture_dir=args.capture_dir,
                output_dir=args.output_dir,
                state_sha256=args.state_sha256,
            )
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
