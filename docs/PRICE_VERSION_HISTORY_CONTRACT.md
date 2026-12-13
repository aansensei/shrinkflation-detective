# Point-in-Time Price Version History Contract

## Purpose and forecasting boundary

This contract defines append-only bitemporal storage and read-only as-of queries
for Open Prices `prices` records (`services/ingestion/open_prices.py` and
`services/ingestion/price_version_history.py`).

Recording when each price version became known does **not** authorize or unlock
real-data price forecasting. Forecasting remains `NO GO` until observed daily
coverage, normalized unit-price windows, 130-day screening runs and independent
temporal evaluations all pass in `services/ml/readiness.py`.

## Separate bitemporal clocks

Every stored price version maintains two strictly independent clocks:

1. `observed_date`: the calendar date string (`YYYY-MM-DD`) reported on the
   provider price record (`record["date"]`). It describes when the shelf price
   was observed, not when our collector first observed or revised that record.
2. `available_at`: the timezone-aware UTC timestamp (`downloaded_at`) of the
   collection export snapshot in which this exact record version (`upsert` fact
   hash or `retire` transition) was first recorded by the collector.

An old `observed_date` is never copied into `available_at`. Missing or
timezone-naive `available_at` metadata is rejected rather than synthesized.

Legacy active rows without outbox receipts may use the recorded snapshot
download clock as a conservative availability bound. Inactive rows without a
retirement receipt are omitted from this fallback: their snapshot identifies
last presence and cannot establish when retirement became known. No retirement
clock is inferred from that snapshot.

## Storage model and retirement preservation

`OpenPricesLedger` adds an append-only `price_record_versions` table to
`state.sqlite3`:

- `record_key`: provider price record ID as text.
- `version_seq`: monotonically increasing integer (`1, 2, ...`) per `record_key`.
- `operation`: `"upsert"` (initial capture, fact correction, or reactivation)
  or `"retire"` (record absent from a valid non-empty export snapshot).
- `fact_hash`: canonical SHA-256 of analytical facts excluding refresh clocks
  (`updated`, `source_last_synced`) for `"upsert"`, or `NULL` for `"retire"`.
- `payload`: projected analytical JSON for `"upsert"`, or `NULL` for `"retire"`.
- `observed_date`: `record["date"]` when present, preserved on `"retire"` from
  the prior version when available.
- `available_at`: UTC ISO-8601 timestamp from snapshot `downloaded_at`.
- `snapshot_sha256`: SHA-256 of the export snapshot that introduced the version.

`current_records.snapshot` and `current_records.active` keep their exact
existing behavior for retirement detection (`WHERE kind='prices' AND active=1
AND snapshot!=?`). Re-importing an identical fact hash updates
`current_records.snapshot` without appending a duplicate row to
`price_record_versions`.

## Read-only capture, as-of semantics, and privacy

`services/ingestion/price_version_history.py` opens SQLite strictly with
`?mode=ro` inside a read transaction and checks `state.sqlite3` SHA-256 before
and after reading (`PriceHistoryConsistencyError` on mutation).

- **As-of query (`query_price_versions_as_of`)**: requires a timezone-aware
  `as_of` cutoff and selects, for each `record_key`, the latest version with
  `available_at <= as_of`. Versions with `available_at > as_of` are excluded so
  future revisions or future retirements never leak into earlier evaluations.
- **Late-arriving corrections**: a revision downloaded at `T2` for an earlier
  `observed_date` is invisible for `as_of < T2` and replaces the prior version
  only for `as_of >= T2`.
- **Retirements**: retired records (`operation = "retire"`) remain visible for
  `as_of` strictly before retirement, and are excluded by default once retired
  (`include_retired=True` surfaces the retirement tombstone).
- **Idempotent capture**: `capture_price_version_history` skips writing a
  duplicate capture when the latest manifest matches `versions_sha256` and
  `source_state_sha256`.
- **No quantity backfill or private fields**: `PriceVersionRecord` sets
  `historical_quantity_verified = False`, never joins current product
  `quantity` metadata onto historical prices, and omits `proof_id`, contributor
  handles, comments and credentials.

## Retention and storage limits

- `open-prices-state` (`state.sqlite3`) is retained for 7 days in GitHub
  Actions and restored across daily runs so `price_record_versions` accumulates
  deltas incrementally without re-storing unchanged daily full snapshots.
- `open-prices-changes-<run_id>` is retained for 90 days with compressed delta
  outbox batches and `price_version_summary.json`.
- GitHub Actions storage remains subject to repository artifact allowances. No
  paid database service or external storage is added.
