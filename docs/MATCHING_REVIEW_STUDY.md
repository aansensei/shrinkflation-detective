# Blinded Two-Arm Matching Review Study

This document defines the backend workflow, split-artifact contracts, and statistical inference gates for comparing deterministic matching rules (`arm_a_rules`) against the frozen logistic scoring pipeline (`arm_b_frozen_model`) under equal review budget (`services/ml/matching/review_study.py` and `services/ml/matching/review_study_metrics.py`).

## 1. Study Modes and Readiness Gates

`assess_study_readiness` checks immutable capture freshness, frozen bundle integrity, pilot exclusions, and connected-component support before any pair pack is built.

- `prospective`: Excludes all pairs referencing inspected pilot products (`inspected_product_ids`) or inspected pilot families across `pair.family_id`, `left.family_id`, and `right.family_id`. When `cutoff_at` or a `ProspectiveManifest` is provided, requires `captured_at >= cutoff_at`, excludes products with `available_at <= cutoff_at`, and rejects pilot `source_state_sha256` reuse (`pilot_state_reuse`).
- `practice`: Uses real frozen capture products and baseline candidates for operator workflow dry runs and active-timing practice while excluding `train_tune` and `calibration` pilot pairs. Analysis always marks `study_mode = "practice"`, `can_support_inference = False`, and `promotion_gate_status = "shadow_only"`.

Prospective readiness requires an explicit `cutoff_at` or a frozen manifest that
provides it. A missing or future cutoff blocks pack generation. Eligible products
need timezone-aware availability strictly after the cutoff, no later than capture
or assessment. Unknown availability is excluded, not inferred from a later local
capture. Future capture and source-download clocks block readiness even when
freshness checks are relaxed. Practice mode does not require a cutoff and remains
non-inferential.

Readiness requires at least 2 disjoint connected components across arms (default `min_components_per_arm = 3` for inference readiness) and non-zero `max_equal_budget_per_arm`. Insufficient support yields `StudyReadinessReport(ready=False, reasons=...)` and `build_blind_review_study` raises `ReviewStudyError` without padding or relaxing criteria.

## 2. Connected-Component Clustering and Pre-Outcome Randomization

Eligible candidate pairs are clustered via Union-Find across `left_product_id`, `right_product_id`, `pair.family_id`, `left.family_id`, and `right.family_id`. Connected components are sorted by `(-pair_count, -max_baseline_score, component_id)` and assigned via size-stratified paired randomization seeded deterministically from SHA-256 of `(seed, study_id, candidate_pool_sha256)`.

Hard cross-arm invariants enforced at build and analysis time:

- Disjoint `product_ids` across `arm_a_rules` and `arm_b_frozen_model`.
- Disjoint `family_ids` across `arm_a_rules` and `arm_b_frozen_model`.
- Disjoint `component_id` sets across `arm_a_rules` and `arm_b_frozen_model`.

Under equal budget `budget_per_arm`:

- `arm_a_rules` ranks candidates solely by `(-round(baseline_score, 6), pair_id)` without inspecting model scores.
- `arm_b_frozen_model` scores only Arm B pairs with `load_and_verify_frozen_bundle` and `score_cohort_pairs`, routing pairs via `queue_builder._route_pair` in priority order (`priority_review`, `review_needed`, `low_priority`, `abstain_unresolved`), then `-round(model_score, 6)`, then `pair_id`.
- Selected items (`2 * budget_per_arm`) are pooled and shuffled deterministically for blinded presentation (`item-001` onward).

## 3. Split Artifacts and Cross-Language Canonical Hashing

Building a study writes three files atomically when `out_dir` is provided:

1. `blind_review_pack.json` (`BlindReviewPack`, `kind = "matching_blind_review_pack"`): Publicly readable blind pack passed to the browser UI. `assert_pack_is_blinded` recursively rejects arm labels, scores, decision states, reasons, family IDs, seeds, and component IDs.
2. `evaluator_manifest.json` (`EvaluatorAssignmentManifest`, `kind = "matching_study_evaluator_manifest"`): Private evaluator manifest storing component assignments, item-to-arm mappings, baseline/model scores, and frozen bundle provenance.
3. `study_readiness.json` (`StudyReadinessReport`): Pre-build readiness summary.

`pack_content_sha256` uses cross-language UTF-8 SHA-256 over the pack JSON with `pack_content_sha256` omitted, whole-number floats normalized to integers (`0.0 -> 0`), and all object keys sorted recursively with compact separators (`ensure_ascii=False`). `evaluator_manifest_sha256` hashes `EvaluatorAssignmentManifest` excluding `reviewer_pack_sha256`, while `reviewer_pack_sha256` equals `pack_content_sha256`.

## 4. Session Validation, Estimands, and Non-Overclaim Gates

`analyze_blind_review_study` loads the `BlindReviewPack`, `EvaluatorAssignmentManifest`, one or more `BlindReviewSessionExport` (`kind = "matching_blind_study_session"`) or `ReviewEventBundle` JSON files, and optional independent adjudications (`load_review_log_jsonl` or JSON bundles).

- **Hash and pair validation**: Rejects mismatched `study_id`, `study_mode`, `cohort`, `pack_content_sha256`, `evaluator_manifest_sha256`, `source_state_sha256`, unassigned `pair_id`s, or mismatched Open Food Facts product codes.
- **Temporal binding**: Pack and evaluator manifest cutoffs must agree. A legacy
  prospective pack without a cutoff remains readable but cannot support inference.
  A cutoff after pack creation, a future pack, future review events or reviews
  preceding pack creation also block inference. Descriptive counts remain
  available; confidence intervals and p-values stay absent. These clock checks do
  not independently prove preregistration or reviewer independence.
- **Single-decision resolution**: Uses `ReviewLog.resolve_all` so superseding revisions (`supersedes_event_id`) never double-count yields or timings. Operator and independent adjudicator logs are validated independently when no cross-role `supersedes_event_id` link is present, with `independent_adjudication` taking outcome precedence and operator active duration preserved for timing metrics.
- **Primary estimands per arm** (denominator `budget_per_arm`):
  - `usable_comparable_yield`: resolved `is_comparable is True` pairs divided by `budget_per_arm` (requiring verified dated evidence for `confirmed_successor`).
  - `adjudicated_precision_among_reviewed`: `usable_positive_pairs / (usable_positive_pairs + comparable_false_pairs)`, or `None` when binary denominator is zero.
  - `unresolved_or_skip_rate`: `(unknown + skip + disagreement + unreviewed) / budget_per_arm`.
  - `median_active_duration_ms`, `mean_active_duration_ms`, and `timed_coverage_rate`.
- **Cluster inference and gates**:
  - `promotion_gate_status` always stays `"shadow_only"`.
  - `can_support_inference` is `True` only when `study_mode == "prospective"`, `independent_adjudication_complete` is `True`, all assigned items are non-stale and reviewed, and each arm has at least `min_components_per_arm` (default `3`) represented components.
  - When `can_support_inference` is `False`, all p-values and 95% confidence intervals remain `None` (`permutation_method = "unavailable"`).
  - When `can_support_inference` is `True`, computes connected-component cluster permutation two-sided p-values (exact combinations when total represented components `<= 16` and `C(n, k) <= 12870`, deterministic Monte Carlo `n_permutations = 2000` otherwise) and cluster bootstrap 95% CIs (`n_bootstrap = 2000`). Duration p-values and CIs remain `None` unless both arms have at least 3 timed components.
