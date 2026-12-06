"""Reproducible CLI for bounded product-matching extraction, baseline, review, and evaluation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from services.ml.matching.baseline import generate_baseline_candidates
from services.ml.matching.cohort import (
    DEFAULT_COHORT_DIR,
    DEFAULT_STATE_PATH,
    extract_us_beverages_cohort,
    load_cohort_products,
    write_cohort_artifacts,
)
from services.ml.matching.experiment import run_matching_experiment, write_experiment_outputs
from services.ml.matching.labeling import load_labeled_pairs, summarize_labels
from services.ml.matching.prospective_eval import (
    DEFAULT_PILOT_LABELS_PATH,
    build_prospective_manifest,
    load_prospective_manifest,
    run_prospective_evaluation,
    save_prospective_manifest,
)
from services.ml.matching.review_events import load_review_log_jsonl


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_extract = sub.add_parser("extract-cohort", help="Extract bounded US:en:beverages cohort")
    p_extract.add_argument("--state", type=Path, default=DEFAULT_STATE_PATH)
    p_extract.add_argument("--out-dir", type=Path, default=DEFAULT_COHORT_DIR)

    p_base = sub.add_parser("baseline-candidates", help="Generate deterministic blocked candidates")
    p_base.add_argument(
        "--cohort", type=Path, default=DEFAULT_COHORT_DIR / "us_beverages_cohort.jsonl"
    )
    p_base.add_argument(
        "--out", type=Path, default=DEFAULT_COHORT_DIR / "baseline_candidates.jsonl"
    )
    p_base.add_argument("--min-score", type=float, default=0.05)

    p_review = sub.add_parser("review-summary", help="Summarize reviewed pilot labels")
    p_review.add_argument(
        "--labels", type=Path, default=Path("services/ml/matching/pilot_labels.v1.jsonl")
    )

    p_eval = sub.add_parser("evaluate-experiment", help="Run M2 experiment and export queue")
    p_eval.add_argument(
        "--cohort", type=Path, default=DEFAULT_COHORT_DIR / "us_beverages_cohort.jsonl"
    )
    p_eval.add_argument(
        "--labels", type=Path, default=Path("services/ml/matching/pilot_labels.v1.jsonl")
    )
    p_eval.add_argument(
        "--report", type=Path, default=DEFAULT_COHORT_DIR / "experiment_report.json"
    )
    p_eval.add_argument("--queue", type=Path, default=DEFAULT_COHORT_DIR / "matching-queue.json")
    p_eval.add_argument("--web-queue", type=Path, default=None)

    p_freeze = sub.add_parser(
        "freeze-prospective-manifest",
        help="Freeze prospective evaluation exclusions and thresholds before inspection",
    )
    p_freeze.add_argument("--manifest-id", required=True)
    p_freeze.add_argument("--state-sha256", required=True)
    p_freeze.add_argument("--model-version", required=True)
    p_freeze.add_argument("--threshold", type=float, required=True)
    p_freeze.add_argument("--label-version", required=True)
    p_freeze.add_argument("--pilot-labels", type=Path, default=DEFAULT_PILOT_LABELS_PATH)
    p_freeze.add_argument(
        "--out", type=Path, default=DEFAULT_COHORT_DIR / "prospective_manifest.json"
    )

    p_prosp = sub.add_parser(
        "evaluate-prospective",
        help="Run prospective matching evaluation or return a clear blocked result",
    )
    p_prosp.add_argument(
        "--manifest", type=Path, default=DEFAULT_COHORT_DIR / "prospective_manifest.json"
    )
    p_prosp.add_argument("--cohort", type=Path, default=None)
    p_prosp.add_argument("--events", type=Path, default=None)
    p_prosp.add_argument("--state-sha256", default=None)
    p_prosp.add_argument("--out", type=Path, default=None)

    args = parser.parse_args()

    if args.command == "extract-cohort":
        products, coverage = extract_us_beverages_cohort(args.state)
        cohort_path, cov_path = write_cohort_artifacts(products, coverage, args.out_dir)
        print(
            f"Extracted {coverage.cohort_products_named_branded} products across "
            f"{coverage.distinct_families} families to {cohort_path} ({cov_path})."
        )
        return 0

    if args.command == "baseline-candidates":
        products = load_cohort_products(args.cohort)
        candidates, summary = generate_baseline_candidates(products, min_score=args.min_score)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            "".join(c.model_dump_json() + "\n" for c in candidates), encoding="utf-8"
        )
        print(
            f"Generated {summary.emitted_candidates} candidates in {summary.runtime_seconds}s "
            f"(brand pairs={summary.brand_block_pairs_total}, "
            f"outside probes={summary.outside_probe_pairs_total})."
        )
        return 0

    if args.command == "review-summary":
        pairs = load_labeled_pairs(args.labels)
        print(json.dumps(summarize_labels(pairs), indent=2))
        return 0

    if args.command == "evaluate-experiment":
        output = run_matching_experiment(cohort_path=args.cohort, labels_path=args.labels)
        write_experiment_outputs(
            output,
            report_path=args.report,
            queue_path=args.queue,
            web_queue_path=args.web_queue,
        )
        print(
            f"Experiment complete: model={output.report.selected_model}, "
            f"AP={output.report.model_test.average_precision} vs baseline="
            f"{output.report.baseline_test.average_precision}, "
            f"gate={output.report.gate_status}."
        )
        return 0

    if args.command == "freeze-prospective-manifest":
        manifest = build_prospective_manifest(
            manifest_id=args.manifest_id,
            source_state_sha256=args.state_sha256,
            model_version=args.model_version,
            frozen_threshold=args.threshold,
            label_version=args.label_version,
            pilot_labels_path=args.pilot_labels,
        )
        save_prospective_manifest(args.out, manifest)
        print(
            f"Frozen prospective manifest {manifest.manifest_id} "
            f"(sha256={manifest.manifest_sha256()[:12]}, "
            f"excluded_products={len(manifest.inspected_product_ids)}, "
            f"excluded_families={len(manifest.inspected_family_ids)})."
        )
        return 0

    if args.command == "evaluate-prospective":
        manifest = load_prospective_manifest(args.manifest)
        products = (
            load_cohort_products(args.cohort) if args.cohort and args.cohort.is_file() else []
        )
        events = (
            load_review_log_jsonl(args.events).events
            if args.events and args.events.is_file()
            else ()
        )
        result = run_prospective_evaluation(
            manifest,
            post_cutoff_products=products,
            post_cutoff_events=events,
            prospective_state_sha256=args.state_sha256,
        )
        payload = result.model_dump_json(indent=2)
        if args.out is not None:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(payload + "\n", encoding="utf-8")
        print(payload)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
