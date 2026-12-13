# Product-Matching Review and Prospective Evaluation Protocol

This protocol governs human review events, local workbench instrumentation, pilot comparison under equal review budget, and prospective holdout gates for product-matching experiments (`services/ml/matching/review_events.py`, `services/ml/matching/prospective_eval.py`, `apps/web/src/lib/matchingReview.ts`, and `apps/web/src/components/matching/ReviewWorkbench.tsx`).

## 1. Append-Only Review Event Schema (`schema_version: 1`)

Successor evidence must identify the reviewed products, not merely name a dated
case. The current registry supports one verified GTIN per case; it cannot verify
a transition between different GTINs. All six published cases have unconfirmed
GTIN mappings, so the browser's successor action remains disabled. A checkbox or
an unrelated case ID cannot establish lineage. Python requires a confirmed case
barcode matching both product references; browser validation requires a trusted
dated-evidence lookup bound to both exact source URLs. Ordinary local comparisons,
unknown decisions and corrections remain available.

Every review decision is recorded as an immutable JSON object (`ReviewEvent`) rather than an in-place row mutation.

Required and optional fields:

- `schema_version`: `1`.
- `event_id`: unique safe identifier string (2 to 120 characters).
- `pair_id`: canonical `"{left_product_id}::{right_product_id}"` with `left_product_id < right_product_id`.
- `left_product_id`, `right_product_id`: positive integer product identifiers.
- `source_artifact_id`: identifier of the queue artifact inspected during review.
- `source_artifact_sha256`: 64-character lowercase hex SHA-256 of the queue artifact.
- `source_state_sha256`: 64-character lowercase hex SHA-256 of the backing SQLite snapshot.
- `source_links`: two Open Food Facts HTTPS URLs (`https://world.openfoodfacts.org/product/<code>`) matching the left and right product codes.
- `decision`: one of `comparable_variant`, `coexisting_package_size`, `different_variant`, `confirmed_successor`, `unknown`, `skip`, or `disagreement`.
- `reviewer_id`: non-empty operator or adjudicator handle.
- `reviewer_role`: `operator`, `adjudicator`, or `agent_suggestion`.
- `rationale`: non-empty justification (5 to 1000 characters).
- `recorded_at`: timezone-aware ISO-8601 timestamp.
- `supersedes_event_id`: `null` for an initial decision, or the `event_id` of the prior event on the same `pair_id` being corrected.
- `provenance`: `local_operator_review`, `independent_adjudication`, or `source_metadata_suggestion`.
- `active_duration_ms`: optional non-negative integer active inspection milliseconds.
- `evidence_case_id`, `evidence_confirmed`: optional transition-evidence reference fields, mandatory when `decision == "confirmed_successor"`.

### Contract invariants

1. **Non-binary first-class outcomes**: `unknown`, `skip`, and `disagreement` map to `is_comparable = null`. They are never coerced to binary truth in training, calibration, or evaluation denominators.
2. **Idempotent replay and conflict rejection**: Re-importing an identical event with the same `event_id` is an idempotent no-op. Any payload mismatch on an existing `event_id`, missing `supersedes_event_id`, forked correction chain, or second unlinked decision without `supersedes_event_id` is rejected.
3. **Immutable hash binding and staleness**: Appending or strictly importing against mismatched `source_artifact_sha256` or `source_state_sha256` is rejected. When viewing historical local logs against a newer queue artifact, prior events remain untouched and are surfaced as stale (`artifact_sha256_mismatch` or `state_sha256_mismatch`) until superseded by a new event.
4. **No model-score promotion**: Model scores, calibrated probabilities, and rule baseline scores never write into `decision`, and `agent_suggestion` events never supersede human decisions or count as ground truth.
5. **Successor evidence guard**: `comparable_variant` and `coexisting_package_size` establish unit-price comparability only, never historical shrinkage. Claiming `confirmed_successor` requires `evidence_confirmed = true` and a valid `evidence_case_id` backed by non-synthetic, reviewed, dated transition evidence in `services.ingestion.quantity_evidence` (or an explicit confirmed dated reference in TypeScript).

## 2. Operator Review vs Independent Adjudication Boundary

The schema strictly separates authority levels via `(reviewer_role, provenance)` into `review_authority`:

- `local_operator`: `reviewer_role = "operator"` with `provenance = "local_operator_review"`.
- `independent_adjudication`: `reviewer_role = "adjudicator"` with `provenance = "independent_adjudication"`.
- `agent_suggestion`: `reviewer_role = "agent_suggestion"` with `provenance = "source_metadata_suggestion"`.

Entering two or more `reviewer_id` strings inside the same browser workbench session never creates independent second-human adjudication. `review_authority` remains `local_operator`, `has_independent_adjudication` remains `false`, and inter-annotator `kappa` remains unmeasured until an external second human independently labels pairs without seeing the first reviewer's decision.

Local browser storage uses `sd-matching-review-v1` (strictly isolated from `sd-price-book-v1` and `sd-basket-config-v1`), handles denied storage safely in memory, supports explicit JSON bundle import/export only, and never transmits private annotations to any public endpoint.

## 3. Active Review Timing and Idle Protocol

`ReviewWorkbench` instruments `active_duration_ms` locally per pair to support empirical clerical-effort measurement:

- **Active window**: accumulates only while the pair is on screen, the browser tab is visible (`visibilityState === "visible"`), and the timer is neither manually paused nor idle-paused.
- **Idle pause and cap**: 60 seconds without pointer, keyboard, or form activity triggers `isIdlePaused` (`IDLE_PAUSE_MS = 60000`), halting accumulation at the idle deadline until the operator interacts or clicks Resume. Each event is additionally capped at 30 minutes (`MAX_ACTIVE_DURATION_MS = 1800000`).
- **Local metrics**: the workbench reports reviewed pair counts, `unknown` counts, `skip` counts, `disagreement` counts, superseding correction counts, and total active time. No speedup or labor-saving claim is valid from instrumentation alone.

## 4. Frozen Model-Assisted vs Rules/Search Pilot Under Comparable Budget

Before claiming that model-assisted ranking improves clerical throughput or yield, run a controlled two-arm pilot under comparable review budget:

1. **Frozen artifacts**: freeze the candidate generator, feature extractor, model weights, and `frozen_threshold` before the pilot starts.
2. **Equal budget**: allocate the same fixed pair budget (for example, 60 pairs per arm) or fixed active time budget (for example, 30 active minutes per arm) across:
   - Arm A: rules and search baseline ordering (`normalized-brand-block+title-jaccard`).
   - Arm B: frozen model-assisted queue ordering (`priority_review` / `review_needed` / `abstain_unresolved`).
3. **Blinded evaluation**: assign disjoint product families across arms or alternate pair order without revealing model scores during adjudication; measure active duration via the idle-paused timer protocol, completion rate, `unknown` rate, disagreement rate, correction rate, and adjudicated precision per unit of active time.

## 5. Prospective Evaluation Manifest Gates

`services/ml/matching/prospective_eval.py` enforces pre-registration before any post-cutoff outcomes are inspected:

- `ProspectiveManifest` (`schema_version = 2`) freezes `source_state_sha256`, `pilot_labels_sha256`, `inspected_product_ids`, `inspected_family_ids`, `model_version`, `bundle_id`, `model_bundle_sha256`, `model_parameters_sha256`, `feature_version`, `feature_schema_sha256`, `feature_implementation_sha256`, `score_kind`, `threshold_scale`, `frozen_threshold`, `label_version`, `cutoff_at`, and `evaluation_policy` (`allow_pilot_reshuffle = false`). Legacy `schema_version = 1` manifests remain inspectable without automatic migration or fabricated hashes, and stay blocked from certified evaluation.
- **Leakage and unbound-score rejection**: `verify_prospective_manifest`, `validate_prospective_exclusions`, and `run_prospective_evaluation` reject any bundle/parameter/feature/code hash drift, reuse of the inspected pilot `source_state_sha256`, pre-cutoff timestamps (`available_at <= cutoff_at` or `recorded_at <= cutoff_at`), any overlap with `inspected_product_ids` or `inspected_family_ids`, or caller-supplied unbound `pair_scores` dictionaries. Certified evaluation scores pairs directly with `frozen_scoring.py` from the verified frozen bundle. Reshuffling inspected pilot labels is never accepted as a holdout.
- **Explicit blocked state**: `run_prospective_evaluation` never downloads external datasets and returns `status = "blocked"` with explicit `block_reasons` whenever post-cutoff captures, independent adjudications, or minimum pair/family support are absent.

## 6. Blocking Recall Denominator Limits

`compute_blocking_recall_audit` separates the actual boolean blocking predicate (`brand_block`: non-empty equal `normalized_brand`) from candidate `discovery_source` provenance (`brand_block`, `outside_block_upc_prefix`, `outside_block_title_shingle`, `manual_probe`).

- **Conditional recall**: when the denominator (`selected_probe_positives`) consists only of comparable positives surfaced by `brand_block` and bounded outside-block probes, true comparable pairs missed by all probes are absent from the denominator. Conditional recall diagnoses missed coverage among probed candidates, not blind general recall.
- **Blind general recall**: `blind_general_recall_measurable` is `true` only when evaluated against an independent blind sample (`denominator_kind = "blind_independent_sample"`) constructed without conditioning on the candidate generator's probes.

## 7. Blinded Two-Arm Review Study Protocol

`docs/MATCHING_REVIEW_STUDY.md`, `services/ml/matching/review_study.py`, `services/ml/matching/review_study_metrics.py`, `apps/web/src/lib/reviewStudy.ts`, and `apps/web/src/components/matching/BlindReviewStudy.tsx` implement a blinded equal-budget comparison of deterministic rules (`arm_a_rules`) against the frozen logistic scoring pipeline (`arm_b_frozen_model`).

- **Cluster randomization**: eligible candidate pairs are grouped into connected components by product ID and family ID, size-stratified paired (`randomization_block_id`), and randomized pre-outcome into disjoint arms with zero shared products or families across arms.
- **Masking separation**: the browser workspace (`#blind-review-study` under `/macro-health`, stored under isolated key `sd-matching-blind-study-v1` with `schema_version = 2` UI checkpoints) accepts only `BlindReviewPack` JSON bound to `pack_content_sha256`, requires explicit outcome selection (`decision` starts `null`), enforces fixed first-review item order while allowing backward revisions, and rejects evaluator manifests, queue artifacts, or leaked score/arm/family fields.
- **Honest study analysis**: `analyze_blind_review_study` preserves single-decision resolution (`ReviewLog.resolve_all`), separates `adjudicated_*` from `local_operator_*` outcomes and operator incremental active durations, enforces strict capture/manifest/session chronology, runs paired-block cluster inference (`2^B` within-block permutations and block-stratified bootstrap), keeps `promotion_gate_status = "shadow_only"`, and leaves p-values and confidence intervals as `null` when `study_mode = "practice"`, independent adjudication is incomplete, `protocol_order_deviation` or `ranking_dependent_global_truncation_unidentifiable` triggers, or component support is insufficient.
