"""Train a diagnostic matching candidate only when reviewed labels change."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from services.ml.macro_bridge.interface import ensure_utc
from services.ml.matching.cohort import (
    _write_text_atomic,
    extract_us_beverages_cohort,
    load_cohort_products,
    write_cohort_artifacts,
)
from services.ml.matching.experiment import extract_pair_features
from services.ml.matching.frozen_scoring import (
    DEFAULT_FROZEN_BUNDLE_PATH,
    load_and_verify_frozen_bundle,
)
from services.ml.matching.labeling import build_group_disjoint_splits, load_labeled_pairs
from services.ml.matching.model_bundle import train_and_export_logistic_bundle
from services.ml.matching.prospective_eval import DEFAULT_PILOT_LABELS_PATH


class CandidatePlan(BaseModel):
    """Input identity and an explicit gate, without promotion authority."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    status: Literal["train", "unchanged", "blocked"]
    reasons: tuple[str, ...]
    fingerprint: str = ""
    labels_sha256: str
    frozen_bundle_sha256: str
    state_sha256: str


def _sha(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def plan_candidate(
    *,
    cohort_path: Path,
    labels_path: Path,
    frozen_path: Path,
    state_sha256: str,
    as_of: datetime | None = None,
    verify_code_digests: bool = True,
) -> CandidatePlan:
    """Require changed reviewed labels, matching facts and viable disjoint splits."""
    now = ensure_utc(as_of or datetime.now(UTC))
    if len(state_sha256) != 64 or any(c not in "0123456789abcdef" for c in state_sha256):
        raise ValueError("State digest must be a lowercase SHA-256")
    frozen = load_and_verify_frozen_bundle(frozen_path, verify_code_digests=verify_code_digests)
    labels_sha = _sha(labels_path)
    identity = dict(
        labels_sha256=labels_sha,
        frozen_bundle_sha256=frozen.bundle_file_sha256,
        state_sha256=state_sha256,
    )
    if labels_sha == frozen.bundle.provenance.labels_sha256:
        return CandidatePlan(status="unchanged", reasons=("reviewed_labels_unchanged",), **identity)
    labels = load_labeled_pairs(labels_path)
    products = {p.product_id: p for p in load_cohort_products(cohort_path)}
    reasons = []
    features = []
    for pair in labels:
        if pair.is_comparable is None:
            continue
        try:
            if ensure_utc(datetime.fromisoformat(pair.reviewed_at)) > now:
                reasons.append("future_reviewed_label")
        except ValueError:
            reasons.append("invalid_reviewed_label_clock")
        left, right = products.get(pair.left_product_id), products.get(pair.right_product_id)
        if left is None or right is None:
            reasons.append("reviewed_product_missing")
            continue
        for side, product in (("left", left), ("right", right)):
            if (
                product.code != getattr(pair, f"{side}_code")
                or product.product_name != getattr(pair, f"{side}_name")
                or product.brands != getattr(pair, f"{side}_brand")
                or product.quantity_raw != getattr(pair, f"{side}_quantity")
            ):
                reasons.append("reviewed_product_facts_changed")
        if pair.uncertain or pair.disagreement_note or pair.is_confirmed_successor:
            reasons.append("label_needs_independent_resolution")
        features.append((pair.pair_id, extract_pair_features(left, right)))
    split = build_group_disjoint_splits(labels)
    if any(
        not items or len({p.is_comparable for p in items}) < 2
        for items in (split.train_tune, split.calibration, split.final_test)
    ):
        reasons.append("insufficient_disjoint_binary_splits")
    if len({p.family_id for p in split.train_tune}) < 2:
        reasons.append("insufficient_training_families")
    payload = {
        "labels": labels_sha,
        "frozen": frozen.bundle_file_sha256,
        "feature_implementation": frozen.bundle.provenance.feature_implementation_sha256,
        "features": sorted(features),
        "recipe": "existing-logistic-group-cv-seed42-v1",
    }
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return CandidatePlan(
        status="blocked" if reasons else "train",
        reasons=tuple(dict.fromkeys(reasons)),
        fingerprint=fingerprint,
        **identity,
    )


def run_candidate(
    *,
    cohort_path: Path,
    labels_path: Path,
    frozen_path: Path,
    state_sha256: str,
    output_dir: Path,
    as_of: datetime | None = None,
    verify_code_digests: bool = True,
) -> dict:
    """Create or verify an isolated candidate. The public frozen bundle is read-only."""
    root = output_dir.resolve()
    if any(p.resolve().is_relative_to(root) for p in (cohort_path, labels_path, frozen_path)):
        raise ValueError("Candidate output cannot overlap frozen inputs")
    plan = plan_candidate(
        cohort_path=cohort_path,
        labels_path=labels_path,
        frozen_path=frozen_path,
        state_sha256=state_sha256,
        as_of=as_of,
        verify_code_digests=verify_code_digests,
    )
    report = {
        **plan.model_dump(mode="json"),
        "promotion_allowed": False,
        "evaluation_kind": "inspected_pilot_diagnostic",
        "is_synthetic": False,
    }
    if plan.status == "train":
        folder = root / "models" / plan.fingerprint
        model_path, identity_path = folder / "model.json", folder / "training-input.json"
        if model_path.exists() or identity_path.exists():
            if not model_path.is_file() or not identity_path.is_file():
                raise ValueError("Incomplete candidate cache")
            identity = json.loads(identity_path.read_text(encoding="utf-8"))
            if (
                not isinstance(identity, dict)
                or identity.get("fingerprint") != plan.fingerprint
                or identity.get("labels_sha256") != plan.labels_sha256
                or identity.get("frozen_bundle_sha256") != plan.frozen_bundle_sha256
            ):
                raise ValueError("Candidate cache input mismatch")
            if identity.get("model_sha256") != _sha(model_path):
                raise ValueError("Candidate cache model digest mismatch")
            status = "reused"
        else:
            folder.mkdir(parents=True, exist_ok=True)
            train_and_export_logistic_bundle(
                cohort_path=cohort_path,
                labels_path=labels_path,
                state_sha256=state_sha256,
                out_path=model_path,
                seed=42,
                as_of=as_of,
            )
            identity = {**plan.model_dump(mode="json"), "model_sha256": _sha(model_path)}
            _write_text_atomic(identity_path, json.dumps(identity, indent=2) + "\n")
            status = "trained"
        candidate = load_and_verify_frozen_bundle(
            model_path,
            verify_code_digests=verify_code_digests,
        )
        if candidate.bundle.provenance.labels_sha256 != plan.labels_sha256:
            raise ValueError("Candidate labels differ from planned inputs")
        report.update(
            status=status,
            candidate_path=model_path.as_posix(),
            candidate_sha256=candidate.bundle_file_sha256,
            candidate_source_state_sha256=candidate.bundle.provenance.source_state_sha256,
            diagnostics=candidate.bundle.provenance.pilot_diagnostics.model_dump(mode="json"),
            gate_status=candidate.bundle.gate_status,
        )
    _write_text_atomic(root / "candidate-report.json", json.dumps(report, indent=2) + "\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "train"))
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("data/automation/candidate"))
    parser.add_argument("--labels", type=Path, default=DEFAULT_PILOT_LABELS_PATH)
    parser.add_argument("--frozen", type=Path, default=DEFAULT_FROZEN_BUNDLE_PATH)
    parser.add_argument("--expected-state-sha256", default=None)
    args = parser.parse_args()
    state_sha = _sha(args.state)
    if args.expected_state_sha256 is not None and args.expected_state_sha256 != state_sha:
        raise ValueError("Candidate state differs from the restored collection")
    cohort = args.output_dir.resolve().parent / "training-input/us_beverages_cohort.jsonl"
    frozen = load_and_verify_frozen_bundle(args.frozen, verify_code_digests=True)
    if _sha(args.labels) != frozen.bundle.provenance.labels_sha256:
        products, coverage = extract_us_beverages_cohort(args.state)
        if coverage.state_sha256 != state_sha or _sha(args.state) != state_sha:
            raise ValueError("Candidate source changed during extraction")
        cohort, _ = write_cohort_artifacts(products, coverage, cohort.parent)
    kwargs = dict(
        cohort_path=cohort,
        labels_path=args.labels,
        frozen_path=args.frozen,
        state_sha256=state_sha,
    )
    if args.action == "plan":
        plan = plan_candidate(**kwargs)
        _write_text_atomic(args.output_dir / "plan.json", plan.model_dump_json(indent=2) + "\n")
        print(plan.model_dump_json())
    else:
        print(json.dumps(run_candidate(**kwargs, output_dir=args.output_dir)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
