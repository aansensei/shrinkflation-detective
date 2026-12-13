"""Reproducible CLI for bounded product-matching extraction, baseline, review, and evaluation."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from services.ml.macro_bridge.interface import ensure_utc
from services.ml.matching.adjudication_intake import (
    export_adjudication_sheet,
    import_adjudication_sheet,
)
from services.ml.matching.baseline import generate_baseline_candidates
from services.ml.matching.captures import (
    DEFAULT_CAPTURE_DIR,
    capture_cohort_snapshot,
    load_capture_products,
)
from services.ml.matching.cohort import (
    DEFAULT_COHORT_DIR,
    DEFAULT_STATE_PATH,
    extract_us_beverages_cohort,
    load_cohort_products,
    write_cohort_artifacts,
)
from services.ml.matching.experiment import run_matching_experiment, write_experiment_outputs
from services.ml.matching.frozen_scoring import DEFAULT_FROZEN_BUNDLE_PATH
from services.ml.matching.labeling import load_labeled_pairs, summarize_labels
from services.ml.matching.model_bundle import train_and_export_logistic_bundle
from services.ml.matching.prospective_eval import (
    DEFAULT_PILOT_LABELS_PATH,
    build_prospective_manifest,
    load_prospective_manifest,
    run_prospective_evaluation,
    save_prospective_manifest,
)
from services.ml.matching.queue_builder import build_matching_queue, write_queue_build_result
from services.ml.matching.review_events import load_review_log_jsonl
from services.ml.matching.review_study import (
    ReviewStudyError,
    assess_study_readiness,
    build_blind_review_study,
)
from services.ml.matching.review_study_metrics import analyze_blind_review_study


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

    p_bundle = sub.add_parser(
        "export-model-bundle",
        help="Train logistic pipeline in ML env and export verified JSON bundle",
    )
    p_bundle.add_argument(
        "--cohort", type=Path, default=DEFAULT_COHORT_DIR / "us_beverages_cohort.jsonl"
    )
    p_bundle.add_argument("--labels", type=Path, default=DEFAULT_PILOT_LABELS_PATH)
    p_bundle.add_argument("--state-sha256", required=True)
    p_bundle.add_argument("--out", type=Path, default=DEFAULT_FROZEN_BUNDLE_PATH)
    p_bundle.add_argument("--seed", type=int, default=42)

    p_cap = sub.add_parser(
        "capture-cohort",
        help="Capture read-only bounded cohort into content-addressed capture store",
    )
    p_cap.add_argument("--state", type=Path, default=DEFAULT_STATE_PATH)
    p_cap.add_argument("--capture-dir", type=Path, default=DEFAULT_CAPTURE_DIR)

    p_queue = sub.add_parser(
        "build-queue",
        help="Build bounded review queue from captured snapshot and frozen bundle",
    )
    p_queue.add_argument("--capture-dir", type=Path, default=DEFAULT_CAPTURE_DIR)
    p_queue.add_argument("--bundle", type=Path, default=DEFAULT_FROZEN_BUNDLE_PATH)
    p_queue.add_argument("--pilot-labels", type=Path, default=DEFAULT_PILOT_LABELS_PATH)
    p_queue.add_argument(
        "--out", type=Path, default=DEFAULT_COHORT_DIR / "matching-queue.json"
    )
    p_queue.add_argument("--max-capture-age-days", type=int, default=30)
    p_queue.add_argument("--expiry-days", type=int, default=14)
    p_queue.add_argument("--expected-state-sha256", default=None)
    p_queue.add_argument("--verify-code-digests", action="store_true")
    p_queue.add_argument("--exclude-inspected-pilot", action="store_true")

    p_freeze = sub.add_parser(
        "freeze-prospective-manifest",
        help="Freeze prospective evaluation exclusions and bundle bindings before inspection",
    )
    p_freeze.add_argument("--manifest-id", required=True)
    p_freeze.add_argument("--state-sha256", required=True)
    p_freeze.add_argument("--bundle", type=Path, default=DEFAULT_FROZEN_BUNDLE_PATH)
    p_freeze.add_argument("--model-version", default=None)
    p_freeze.add_argument("--threshold", type=float, default=None)
    p_freeze.add_argument("--label-version", default=None)
    p_freeze.add_argument("--capture-id", default=None)
    p_freeze.add_argument("--capture-sha256", default=None)
    p_freeze.add_argument("--pilot-labels", type=Path, default=DEFAULT_PILOT_LABELS_PATH)
    p_freeze.add_argument("--verify-code-digests", action="store_true")
    p_freeze.add_argument(
        "--out", type=Path, default=DEFAULT_COHORT_DIR / "prospective_manifest.json"
    )

    p_prosp = sub.add_parser(
        "evaluate-prospective",
        help="Run prospective matching evaluation with frozen bundle or return blocked result",
    )
    p_prosp.add_argument(
        "--manifest", type=Path, default=DEFAULT_COHORT_DIR / "prospective_manifest.json"
    )
    p_prosp.add_argument("--bundle", type=Path, default=DEFAULT_FROZEN_BUNDLE_PATH)
    p_prosp.add_argument("--capture-dir", type=Path, default=None)
    p_prosp.add_argument("--cohort", type=Path, default=None)
    p_prosp.add_argument("--events", type=Path, default=None)
    p_prosp.add_argument("--state-sha256", default=None)
    p_prosp.add_argument("--verify-code-digests", action="store_true")
    p_prosp.add_argument("--out", type=Path, default=None)

    def _add_common_study_args(cmd: argparse.ArgumentParser) -> None:
        cmd.add_argument("--study-id", default="study-v1")
        cmd.add_argument("--study-mode", choices=("prospective", "practice"), default="prospective")
        cmd.add_argument("--capture-dir", type=Path, default=DEFAULT_CAPTURE_DIR)
        cmd.add_argument("--bundle", type=Path, default=DEFAULT_FROZEN_BUNDLE_PATH)
        cmd.add_argument("--pilot-labels", type=Path, default=DEFAULT_PILOT_LABELS_PATH)
        cmd.add_argument("--prospective-manifest", type=Path, default=None)
        cmd.add_argument("--cutoff-at", default=None)
        cmd.add_argument("--max-capture-age-days", type=int, default=30)
        cmd.add_argument("--allow-stale-capture", action="store_true")
        cmd.add_argument("--expected-state-sha256", default=None)
        cmd.add_argument("--verify-code-digests", action="store_true")
        cmd.add_argument("--min-candidate-score", type=float, default=0.05)
        cmd.add_argument("--min-components-per-arm", type=int, default=3)
        cmd.add_argument("--seed", type=int, default=42)

    p_study_ready = sub.add_parser(
        "study-readiness",
        help="Assess capture and component readiness for a blinded two-arm review study",
    )
    _add_common_study_args(p_study_ready)
    p_study_ready.add_argument("--budget-per-arm", type=int, default=None)
    p_study_ready.add_argument("--out", type=Path, default=None)

    p_study_build = sub.add_parser(
        "build-review-study",
        help="Build blinded two-arm study pack and private evaluator manifest",
    )
    _add_common_study_args(p_study_build)
    p_study_build.add_argument("--budget-per-arm", type=int, default=12)
    p_study_build.add_argument(
        "--out-dir", type=Path, default=DEFAULT_COHORT_DIR / "blind_review_study"
    )

    p_study_analyze = sub.add_parser(
        "analyze-review-study",
        help="Analyze exported blind review study sessions and adjudications",
    )
    p_study_analyze.add_argument("--pack", type=Path, required=True)
    p_study_analyze.add_argument("--manifest", type=Path, required=True)
    p_study_analyze.add_argument("--session", type=Path, action="append", default=[])
    p_study_analyze.add_argument("--adjudication", type=Path, action="append", default=[])
    p_study_analyze.add_argument("--min-components-per-arm", type=int, default=3)
    p_study_analyze.add_argument("--permutations", type=int, default=2000)
    p_study_analyze.add_argument("--bootstrap", type=int, default=2000)
    p_study_analyze.add_argument("--out", type=Path, default=None)

    p_adj_export = sub.add_parser(
        "export-adjudication-sheet",
        help="Export a blinded adjudication CSV worksheet strictly from blind_review_pack.json",
    )
    p_adj_export.add_argument("--pack", type=Path, required=True)
    p_adj_export.add_argument("--out", type=Path, required=True)

    p_adj_import = sub.add_parser(
        "import-adjudication-sheet",
        help="Validate a blinded adjudication CSV into a ReviewEventBundle",
    )
    p_adj_import.add_argument("--pack", type=Path, required=True)
    p_adj_import.add_argument("--sheet", type=Path, required=True)
    p_adj_import.add_argument("--out", type=Path, required=True)
    p_adj_import.add_argument("--allow-partial", action="store_true")
    p_adj_import.add_argument("--as-of", default=None)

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

    if args.command == "export-model-bundle":
        verified = train_and_export_logistic_bundle(
            cohort_path=args.cohort,
            labels_path=args.labels,
            state_sha256=args.state_sha256,
            out_path=args.out,
            seed=args.seed,
        )
        print(
            f"Exported frozen bundle {verified.bundle.bundle_id} "
            f"(model={verified.bundle.model_version}, "
            f"file_sha256={verified.bundle_file_sha256[:12]}) "
            f"to {args.out}."
        )
        return 0

    if args.command == "capture-cohort":
        cap_result = capture_cohort_snapshot(args.state, capture_dir=args.capture_dir)
        print(
            f"Capture {cap_result.manifest.capture_id} "
            f"(idempotent={cap_result.idempotent_replay}, "
            f"products={cap_result.manifest.cohort_products_named_branded}, "
            f"new_versions={cap_result.new_versions_added}, "
            f"retained_versions={cap_result.total_retained_versions})."
        )
        return 0

    if args.command == "build-queue":
        pilot_path = args.pilot_labels if args.pilot_labels.is_file() else None
        q_result = build_matching_queue(
            capture_dir=args.capture_dir,
            bundle_path=args.bundle,
            pilot_labels_path=pilot_path,
            expiry_days=args.expiry_days,
            max_capture_age_days=args.max_capture_age_days,
            expected_source_state_sha256=args.expected_state_sha256,
            verify_code_digests=args.verify_code_digests,
            include_inspected_pilot=not args.exclude_inspected_pilot,
        )
        written = write_queue_build_result(q_result, args.out)
        if q_result.status == "ready" and q_result.artifact is not None:
            print(
                f"Built ready queue ({len(q_result.artifact.items)} items, "
                f"model={q_result.artifact.model_version}, capture={q_result.artifact.capture_id}) "
                f"to {written}."
            )
        elif q_result.unavailable is not None:
            print(f"Queue unavailable ({q_result.unavailable.reason}) written to {written}.")
        return 0

    if args.command == "freeze-prospective-manifest":
        manifest = build_prospective_manifest(
            manifest_id=args.manifest_id,
            source_state_sha256=args.state_sha256,
            model_version=args.model_version,
            frozen_threshold=args.threshold,
            label_version=args.label_version,
            pilot_labels_path=args.pilot_labels,
            bundle_path=args.bundle,
            capture_id=args.capture_id,
            capture_sha256=args.capture_sha256,
            verify_code_digests=args.verify_code_digests,
        )
        save_prospective_manifest(args.out, manifest)
        print(
            f"Frozen prospective manifest {manifest.manifest_id} "
            f"(schema=v{manifest.schema_version}, sha256={manifest.manifest_sha256()[:12]}, "
            f"bundle={manifest.bundle_id}, "
            f"excluded_products={len(manifest.inspected_product_ids)}, "
            f"excluded_families={len(manifest.inspected_family_ids)})."
        )
        return 0

    if args.command == "evaluate-prospective":
        manifest = load_prospective_manifest(args.manifest)
        state_sha = args.state_sha256
        if args.capture_dir is not None and args.capture_dir.is_dir():
            cap_manifest, products = load_capture_products(args.capture_dir)
            if state_sha is None:
                state_sha = cap_manifest.source_state_sha256
        elif args.cohort and args.cohort.is_file():
            products = load_cohort_products(args.cohort)
        else:
            products = []
        events = (
            load_review_log_jsonl(args.events).events
            if args.events and args.events.is_file()
            else ()
        )
        prosp_result = run_prospective_evaluation(
            manifest,
            post_cutoff_products=products,
            post_cutoff_events=events,
            prospective_state_sha256=state_sha,
            bundle_path=args.bundle if manifest.schema_version == 2 else None,
            verify_code_digests=args.verify_code_digests,
        )
        payload = prosp_result.model_dump_json(indent=2)
        if args.out is not None:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(payload + "\n", encoding="utf-8")
        print(payload)
        return 0

    if args.command == "study-readiness":
        cutoff_dt = (
            ensure_utc(datetime.fromisoformat(args.cutoff_at))
            if args.cutoff_at is not None
            else None
        )
        pilot_path = args.pilot_labels if args.pilot_labels.is_file() else None
        try:
            readiness = assess_study_readiness(
                study_id=args.study_id,
                study_mode=args.study_mode,
                capture_dir=args.capture_dir,
                bundle_path=args.bundle,
                pilot_labels_path=pilot_path,
                prospective_manifest_path=args.prospective_manifest,
                cutoff_at=cutoff_dt,
                max_capture_age_days=args.max_capture_age_days,
                require_fresh_capture=not args.allow_stale_capture,
                expected_source_state_sha256=args.expected_state_sha256,
                verify_code_digests=args.verify_code_digests,
                min_candidate_score=args.min_candidate_score,
                budget_per_arm=args.budget_per_arm,
                min_components_per_arm=args.min_components_per_arm,
                seed=args.seed,
            )
        except ReviewStudyError as exc:
            print(json.dumps({"error": exc.code, "message": str(exc)}, indent=2))
            return 1
        payload = readiness.model_dump_json(indent=2)
        if args.out is not None:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(payload + "\n", encoding="utf-8")
        print(payload)
        return 0 if readiness.ready else 1

    if args.command == "build-review-study":
        cutoff_dt = (
            ensure_utc(datetime.fromisoformat(args.cutoff_at))
            if args.cutoff_at is not None
            else None
        )
        pilot_path = args.pilot_labels if args.pilot_labels.is_file() else None
        try:
            built = build_blind_review_study(
                study_id=args.study_id,
                study_mode=args.study_mode,
                budget_per_arm=args.budget_per_arm,
                capture_dir=args.capture_dir,
                bundle_path=args.bundle,
                pilot_labels_path=pilot_path,
                prospective_manifest_path=args.prospective_manifest,
                cutoff_at=cutoff_dt,
                max_capture_age_days=args.max_capture_age_days,
                require_fresh_capture=not args.allow_stale_capture,
                expected_source_state_sha256=args.expected_state_sha256,
                verify_code_digests=args.verify_code_digests,
                min_candidate_score=args.min_candidate_score,
                min_components_per_arm=args.min_components_per_arm,
                seed=args.seed,
                out_dir=args.out_dir,
            )
        except ReviewStudyError as exc:
            print(json.dumps({"error": exc.code, "message": str(exc)}, indent=2))
            return 1
        print(
            f"Built {built.pack.study_mode} study {built.pack.study_id!r} "
            f"({built.pack.total_assigned_items} items, {built.pack.budget_per_arm} per arm, "
            f"pack_sha256={built.pack.pack_content_sha256[:12]}) under {args.out_dir}."
        )
        return 0

    if args.command == "analyze-review-study":
        try:
            analysis = analyze_blind_review_study(
                pack_path=args.pack,
                manifest_path=args.manifest,
                session_paths=args.session,
                adjudication_paths=args.adjudication,
                min_components_per_arm=args.min_components_per_arm,
                n_permutations=args.permutations,
                n_bootstrap=args.bootstrap,
                out_path=args.out,
            )
        except ReviewStudyError as exc:
            print(json.dumps({"error": exc.code, "message": str(exc)}, indent=2))
            return 1
        print(analysis.model_dump_json(indent=2))
        return 0

    if args.command == "export-adjudication-sheet":
        try:
            count = export_adjudication_sheet(pack_path=args.pack, out_path=args.out)
        except ReviewStudyError as exc:
            print(json.dumps({"error": exc.code, "message": str(exc)}, indent=2))
            return 1
        print(json.dumps({"exported_rows": count, "out": str(args.out)}, indent=2))
        return 0

    if args.command == "import-adjudication-sheet":
        as_of_dt = (
            ensure_utc(datetime.fromisoformat(args.as_of)) if args.as_of is not None else None
        )
        try:
            bundle = import_adjudication_sheet(
                pack_path=args.pack,
                sheet_path=args.sheet,
                out_path=args.out,
                allow_partial=args.allow_partial,
                as_of=as_of_dt,
            )
        except ReviewStudyError as exc:
            print(json.dumps({"error": exc.code, "message": str(exc)}, indent=2))
            return 1
        print(
            json.dumps(
                {
                    "status": "imported",
                    "events": len(bundle.events),
                    "exported_at": bundle.exported_at.isoformat(),
                    "out": str(args.out),
                },
                indent=2,
            )
        )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
