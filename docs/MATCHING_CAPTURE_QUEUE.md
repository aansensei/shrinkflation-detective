# Matching Capture Ledger and Review Queue Builder

This document describes the immutable cohort capture store (`services/ml/matching/captures.py`) and bounded candidate queue builder (`services/ml/matching/queue_builder.py`) for the `US:en:beverages` product-matching workflow.

## 1. Immutable Read-Only Capture Ledger (`captures.py`)

`capture_cohort_snapshot` extracts active `US:en:beverages` products from Open Prices SQLite (`state.sqlite3`) without mutating the source database.

### Consistency and Read-Only Guarantees

- The source file SHA-256 is computed before opening SQLite and again after the read transaction closes.
- SQLite is opened strictly with `?mode=ro` URI mode inside `closing(...)`.
- If the file digest changes during the read transaction, `CaptureConsistencyError("inconsistent_source_read")` is raised and nothing is written to the ledger.
- Product barcodes (`code`) are preserved as raw strings with leading zeros intact (for example, `0012000504051`), alongside `source_url` (`https://world.openfoodfacts.org/product/<code>`) and `license="ODbL-1.0"`.

### Distinct Clocks and Non-Fabricated Availability

Each `CaptureManifest` and `CapturedProductVersion` separates five timestamps:

1. `captured_at`: UTC timestamp when `capture_cohort_snapshot` ran locally.
2. `source_fetched_at`: UTC timestamp parsed from `source_snapshots.metadata["downloaded_at"]` for `kind='products'`, or `None` when absent.
3. `source_provider_last_modified`: upstream `provider_last_modified` string from `source_snapshots.metadata`, or `None`.
4. `source_last_synced`: per-product Open Food Facts sync string (`source_last_synced`).
5. `first_known_available_at`: earliest `source_fetched_at` observed in `product_versions.jsonl` for that `(product_id, content_sha256)` pair.

Rules enforced on `first_known_available_at` and `CohortProduct.available_at`:

- When `source_fetched_at` is `None`, `first_known_available_at` remains `None`.
- Repackaging or re-capturing an older snapshot (such as the December 2 state) at a later `captured_at` never fabricates prospective availability; `first_known_available_at` retains the earliest `source_fetched_at`.
- `content_sha256` hashes product facts only, excluding volatile clocks (`captured_at`, `source_fetched_at`, `source_provider_last_modified`, `source_last_synced`, `first_known_available_at`, and `snapshot_sha256`).

### Storage Layout and Retention

Under `capture_dir` (default `data/open_prices/matching/captures`, gitignored):

- `product_versions.jsonl`: deduplicated content-addressed `CapturedProductVersion` records keyed by `(product_id, content_sha256)`.
- `capture_manifests.jsonl`: append-only `CaptureManifest` log binding `source_state_sha256`, `cohort_content_sha256`, and `product_version_keys`.
- `latest_capture.json`: `LatestCapturePointer` referencing the latest verified `capture_id` and `capture_sha256`.

Re-capturing an unchanged `(source_state_sha256, cohort_content_sha256)` returns `CaptureResult(idempotent_replay=True, new_versions_added=0)` without appending duplicate rows. `RetentionPolicy` bounds storage (`max_capture_manifests=90`, `max_versions_per_product=16`, `max_total_versions=50000`, optional `coverage_start_at`).

Scheduled collection includes both `state.sqlite3` and `matching/captures/` in the
`open-prices-state` artifact. Their common archive root is `data/open_prices`, so
the existing restore destination recovers the ledger beside the database before
the next capture. State artifacts expire after seven days; the analytical changes
artifact also retains captures for 90 days. Legacy state-only artifacts start a
new capture coverage interval without inventing missing history.

### Quantity Metadata Change Tracking

When a `product_id` has multiple retained versions whose `quantity_raw`, `normalized_quantity`, or `base_unit` differ across captures, all versions are retained and `list_quantity_change_candidates` emits a `QuantityMetadataChangeCandidate` with `status="metadata_change_candidate"` and `is_verified_shrinkflation=False`. A metadata change is a review signal only, never a verified shrinkflation claim.

## 2. Bounded Review Queue Builder (`queue_builder.py`)

`build_matching_queue` combines a verified capture snapshot, deterministic blocking (`generate_baseline_candidates`), and pure-Python frozen logistic scoring (`services/ml/matching/frozen_scoring.py`) into a `QueueBuildResult`.

### Provenance and Calibration Contract

Every ready `QueueArtifactV2` (maximum 48 items) records:

- Capture provenance: `capture_id`, `capture_sha256`, `source_state_sha256`, `source_fetched_at`, and `cohort_coverage`.
- Model provenance: `model_version`, `bundle_id`, `bundle_sha256`, `model_parameters_sha256`, `feature_version`, `feature_schema_sha256`, `feature_implementation_sha256`.
- Scoring contract: `score_kind="uncalibrated_logistic_score"`, `threshold_scale="uncalibrated_logistic_score"`, `probability_calibrated=False`, and `gate_status="shadow_only"` (or `"blocked"`).

Every `QueueItemV2` carries `pilot_pair_status` (`"unreviewed_candidate"` vs `"inspected_pilot"`) and prioritizes unreviewed candidates for public operator triage while keeping bounded representation across `priority_review`, `abstain_unresolved`, `review_needed`, and `low_priority`.

### Unit Compatibility and Abstention Routing

- If `left.base_unit` and `right.base_unit` are both known and unequal (`left.base_unit != right.base_unit`), the pair routes to `decision_state="abstain_unresolved"` with `unresolved_reason="incompatible_package_units"` and `"incompatible_package_units"` in `reasons`.
- Generic single-brand titles and weak cross-brand pairs continue to route to `abstain_unresolved`.

### Explicit Unavailability (No Fallbacks)

`build_matching_queue` emits `QueueBuildResult(status="unavailable", unavailable=QueueUnavailablePayload(...))` and never falls back to synthetic fixtures, `sample_queue_preview.v1.json`, or rule scores when:

- capture files are missing or fail integrity verification,
- `expected_source_state_sha256` mismatches,
- `source_fetched_at` is `None` when `require_fresh_capture=True`,
- `as_of - source_fetched_at > max_capture_age_days`,
- the frozen logistic bundle fails `load_and_verify_frozen_bundle` or `verify_frozen_bundle`, or
- zero eligible candidate pairs remain.
