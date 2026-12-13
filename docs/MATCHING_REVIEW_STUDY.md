# Blinded Two-Arm Matching Review Study

This document defines the backend workflow, split-artifact contracts, and statistical inference gates for comparing deterministic matching rules (`arm_a_rules`) against the frozen logistic scoring pipeline (`arm_b_frozen_model`) under equal review budget (`services/ml/matching/review_study.py` and `services/ml/matching/review_study_metrics.py`).

## 1. Study Modes and Readiness Gates

`assess_study_readiness` checks immutable capture freshness, frozen bundle integrity, pilot exclusions, and connected-component support before any pair pack is built.

- `prospective`: Requires a verified `ProspectiveManifest` (`schema_version = 2`) with non-null `cutoff_at` (`verify_prospective_manifest` checks model parameters, bundle hashes, feature schema, frozen threshold, feature code digests when requested, and pilot pair exclusions). Enforces `captured_at >= cutoff_at` and non-future capture/manifest clocks against `as_of`, excludes products with missing (`available_at is None`) or pre/at-cutoff `available_at <= cutoff_at`, and rejects pilot `source_state_sha256` reuse (`pilot_state_reuse`).
- `practice`: Uses real frozen capture products and baseline candidates for operator workflow dry runs and active-timing practice while excluding `train_tune` and `calibration` pilot pairs. Analysis always marks `study_mode = "practice"`, `can_support_inference = False`, and `promotion_gate_status = "shadow_only"`.

Prospective readiness requires a frozen manifest that provides `cutoff_at`; an
explicit `cutoff_at` argument alone is not enough and, when both are given, the two
must agree. A missing or future cutoff blocks pack generation. Eligible products
need timezone-aware availability strictly after the cutoff, no later than capture
or assessment. Unknown availability is excluded, not inferred from a later local
capture. Future capture and source-download clocks block readiness even when
freshness checks are relaxed. Practice mode does not require a cutoff and remains
non-inferential.

Readiness requires at least 2 disjoint connected components across arms (default `min_components_per_arm = 3` for inference readiness) and non-zero `max_equal_budget_per_arm`. Insufficient support yields `StudyReadinessReport(ready=False, reasons=...)` and `build_blind_review_study` raises `ReviewStudyError` without padding or relaxing criteria.

## 2. Connected-Component Clustering and Pre-Outcome Randomization

Eligible candidate pairs are clustered via Union-Find across `left_product_id`, `right_product_id`, `pair.family_id`, `left.family_id`, and `right.family_id`. Connected components are sorted by `(-pair_count, -max_baseline_score, component_id)` and assigned via size-stratified paired-block randomization (`randomization_block_id` per pair, with any trailing single component tagged `odd_unpaired`) seeded deterministically from SHA-256 of `(seed, study_id, candidate_pool_sha256)`.

Hard cross-arm invariants enforced at build and analysis time:

- Disjoint `product_ids` across `arm_a_rules` and `arm_b_frozen_model`.
- Disjoint `family_ids` across `arm_a_rules` and `arm_b_frozen_model`.
- Disjoint `component_id` sets across `arm_a_rules` and `arm_b_frozen_model`.

Under equal budget `budget_per_arm`:

- `arm_a_rules` ranks candidates solely by `(-round(baseline_score, 6), pair_id)` without inspecting model scores.
- `arm_b_frozen_model` scores only Arm B pairs with `load_and_verify_frozen_bundle` and `score_cohort_pairs`, routing pairs via `queue_builder._route_pair` in priority order (`priority_review`, `review_needed`, `low_priority`, `abstain_unresolved`), then `-round(model_score, 6)`, then `pair_id`.
- Selected items (`2 * budget_per_arm`) are pooled and shuffled deterministically for blinded presentation (`item-001` onward). In the browser UI, no outcome is preselected (`decision` starts `null`), forward navigation past the first unreviewed item is locked to enforce fixed first-review order while allowing revisions on earlier items, and browser storage (`schema_version = 2` under `sd-matching-blind-study-v1`, migrating `v1`) checkpoints item index, manual pause state, and bounded active in-flight timers without charging offline wall-clock elapsed time.

## 3. Split Artifacts and Cross-Language Canonical Hashing

Building a study writes three files atomically (stage, verify all three, publish cleanly) when `out_dir` is provided:

1. `blind_review_pack.json` (`BlindReviewPack`, `kind = "matching_blind_review_pack"`): Publicly readable blind pack passed to the browser UI. `assert_pack_is_blinded` recursively rejects arm labels, scores, decision states, reasons, family IDs, seeds, and component IDs.
2. `evaluator_manifest.json` (`EvaluatorAssignmentManifest`, `kind = "matching_study_evaluator_manifest"`): Private evaluator manifest storing component assignments (`randomization_block_id`, `randomization_role`), item-to-arm mappings, baseline/model scores, verified `prospective_manifest_id`/`prospective_manifest_sha256`, `selection_truncation_active`, and frozen bundle provenance.
3. `study_readiness.json` (`StudyReadinessReport`): Pre-build readiness summary including `unknown_availability_excluded_count`.

Re-building the identical study directory with matching content hashes reuses the existing freeze idempotently; differing packs/manifests fail with `immutable_study_freeze_conflict`, and missing companion files fail with `partial_existing_study_freeze` without overwriting originals.

`pack_content_sha256` uses cross-language UTF-8 SHA-256 over the pack JSON with `pack_content_sha256` omitted, whole-number floats normalized to integers (`0.0 -> 0`), and all object keys sorted recursively with compact separators (`ensure_ascii=False`). `evaluator_manifest_sha256` hashes `EvaluatorAssignmentManifest` excluding `reviewer_pack_sha256`, while `reviewer_pack_sha256` equals `pack_content_sha256`.

## 4. Session Validation, Estimands, and Non-Overclaim Gates

`analyze_blind_review_study` loads the `BlindReviewPack`, `EvaluatorAssignmentManifest`, one or more `BlindReviewSessionExport` (`kind = "matching_blind_study_session"`) inputs, and optional independent adjudications (authenticated via `adjudication_events`/`adjudication_paths`; generic `ReviewEventBundle` cannot smuggle local operator events into adjudication or vice versa).

- **Hash, authority, and chronology validation**: Rejects mismatched `study_id`, `study_mode`, `cohort`, `pack_content_sha256`, `evaluator_manifest_sha256`, `source_state_sha256`, unassigned `pair_id`s, mismatched Open Food Facts product codes, cross-authority `supersedes_event_id`, out-of-order correction chains, `completed` sessions missing pairs (`incomplete_session_marked_completed`), future exports/events (`> as_of`), events outside `[started_at, exported_at]` or before `pack.created_at`, and implausible active durations (`> 1,800,000 ms` or exceeding session wall elapsed window).
- **Temporal binding**: Pack and evaluator manifest cutoffs and creation times must
  agree. Analysis raises an error for a prospective pack without a cutoff, a pack
  created after `as_of`, and review events after `as_of` or before pack creation.
  A cutoff later than pack creation is reported as `cutoff_after_pack_creation` and
  blocks inference, so confidence intervals and p-values stay absent. These clock
  checks do not independently prove preregistration or reviewer independence.
- **Separated authorities and incremental effort**: `adjudicated_*` yields and precisions derive exclusively from validated `independent_adjudication` events (`adjudicator` role), whereas `local_operator_*` metrics track operator reviews separately so local reviews never masquerade as adjudicated truth. Operator active effort sums deduplicated incremental `active_duration_ms` across initial and correction attempts without ever falling back to adjudicator durations (`0 ms` remains numeric `0`, distinct from `None`).
- **Primary estimands per arm** (denominator `budget_per_arm`):
  - `usable_comparable_yield`, `adjudicated_usable_comparable_yield`, `local_operator_usable_comparable_yield` (requiring verified dated evidence for `confirmed_successor`), plus empty-review `None` suppression on contrasts.
  - `adjudicated_precision_among_reviewed` and `local_operator_precision_among_reviewed`, returning `None` when binary denominator is zero.
  - `unresolved_or_skip_rate`: `(unknown + skip + disagreement + unreviewed) / budget_per_arm`.
  - `total_active_duration_ms`, `median_active_duration_ms`, `mean_active_duration_ms`, and `timed_coverage_rate`.
- **Blocked-design cluster inference and identifiability gates**:
  - `promotion_gate_status` always stays `"shadow_only"`.
  - `can_support_inference` is `True` only when `study_mode == "prospective"`, `independent_adjudication_complete` is `True`, all assigned items are non-stale and reviewed, `first_review_order_follows_protocol` is `True` (`protocol_order_deviation` blocks inference), `selection_truncation_active` is `False` (`ranking_dependent_global_truncation_unidentifiable` blocks inference when top-K truncation depends on unrandomized ranking across more pairs than fit in `budget_per_arm`), and each arm has at least `min_components_per_arm` (default `3`) represented components.
  - When `can_support_inference` is `False` (or zero pairs are reviewed), p-values and 95% confidence intervals remain `None` (`permutation_method = "unavailable"`).
  - When `can_support_inference` is `True`, computes paired-block within-block permutation two-sided p-values (`2^B` exact flips when paired blocks `B <= 13`, deterministic Monte Carlo `n_permutations = 2000` within `randomization_block_id` otherwise) and block-stratified cluster bootstrap 95% CIs (`n_bootstrap = 2000`), suppressing degenerate zero-variance CIs (`hi - lo <= 1e-12 -> None`) and requiring at least 3 timed components per arm for duration inference.
