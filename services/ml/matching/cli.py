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

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
