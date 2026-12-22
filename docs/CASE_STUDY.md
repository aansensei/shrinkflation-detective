# Grocery package sizes and price integrity

## Question and intended use

Can a reviewer distinguish a grocery shelf-price change from a quantity change,
and understand when the available evidence cannot support forecasting? This
project combines a reproducible descriptive study with a bilingual price
comparison interface and explicit research gates. The intended user is a shopper
or pricing analyst inspecting evidence. No claim of increased revenue, recovered
spending, causal business impact or measured time savings is made.

## Data and provenance

The descriptive study uses the US branded-food records in the USDA FoodData
Central release dated October 29, 2026. The versioned artifact
`apps/web/public/data/package-size-study.json`, under `provenance`, names the
source ZIP and its SHA-256. It records 1,986,471 US rows, 440,259 distinct barcodes,
and 850,305 rows with readable package weights. Another 1,135,504 rows have empty
package weights. The reported empty share is 57.1619 percent. Missingness therefore
limits both coverage and comparisons; it is not a random sample of grocery sales.
These counts describe the frozen release, not the current USDA inventory.

Open Prices supplies a separate public shelf-price history. A read-only audit of
the locally retained SQLite state, identified by digest
`a8caa09b1a2331e2727bae66f198af3b94d766b4e112a638ff31c8b7a61b1313`,
found 261,540 series. The source and original audit are documented in
`docs/FORECAST_FEASIBILITY.md`. The December 15 blocker analysis reproduced that
series count from the same retained state. This local archive is older than some
production artifacts described in `docs/NEXT_STEPS.md`; those sources must not be
combined into an invented current dataset. A source price date and the date this
project downloaded a snapshot represent different clocks.

## Method

The package study compares readable revisions associated with the same barcode,
retains original units, filters incompatible measurements and reports sensitivity
analyses. Publication or database revision dates are not necessarily dates when
customers encountered packages on shelves. The primary study removes reversions;
its artifact records 610 removed reversions, 404 incompatible-unit pairs and
270,273 collapsed republished rows. Each number is a `provenance` field in the
versioned study JSON. The methodology and its limits are exposed on `/method/`.

The price-history audit keys a series by barcode, store, currency and price basis.
It excludes conflicting same-day observations instead of averaging them. Package
prices without dated package quantity remain package prices. Current product
metadata is not used to manufacture historical unit prices. Descriptive
comparisons and a user's own saved prices can still be useful without claiming
that two similar listings prove package continuity.

For infrastructure, Kafka delivers at least once to Spark microbatches. PostgreSQL
keeps observation identities and package history; Cassandra and Redis provide
read paths. Replay and late events require explicit checks against a single-batch
reference. Offline adapters exercise contracts, while the isolated streaming
workflow must establish actual service integration. One cannot substitute for
the other.

## Measured findings and uncertainty

The study artifact's `headline` reports 468 reductions and 251 enlargements, a
65.09 percent reduction share among the retained directional changes. Its reported
interval is 58.91 to 71.48 percent. These are study-specific uncertainty bounds,
not a claim that this share of all supermarket products shrank. The median
reduction is 9.2 percent. The alternative brand-and-size deduplication in
`headline.brand_size_deduplicated` reports 530 events and a 62.64 percent reduction
share, with reported bounds of 56.99 to 68.29 percent. The changed estimate makes
the unit of analysis consequential. The exact interval construction and
sensitivities must be read with the method, rather than treating the interval as
a cure for selection bias.

Event precision is published in `package-size-precision-combined.json` from 180
events graded by the project owner in two waves and replayed against both frozen
sample manifests. Unsure is reported both ways. The waves differ in grading
practice (20 of 60 unsure against 3 of 120, and the USDA record opened for only
13 second wave events), so read the narrower intervals with that limit. No shopper sessions, reviewer timings
or verified matching-performance estimate were created for this case study.

## What failed or returned NO GO

The forecast feasibility audit found zero complete normalized 45-day windows and
zero series with a 130-day consecutive run. Its longest run was five days, despite
some series spanning much longer periods. Only one snapshot availability day was
retained. These values and the NO GO decision are in
`docs/FORECAST_FEASIBILITY.md`; the fresh blocker tool reproduces them from the
identified archive. `docs/READINESS_BLOCKERS.md` separates observation cadence,
quantity evidence and missing revision-availability verification. A daily export
download does not create a daily observation of every product.

The seven original fixture events are in
`tests/fixtures/stream_replay/valid_units_and_multipacks.json`.
The first live streaming run, linked in `docs/STREAMING_VALIDATION.md`, failed
after all seven fixture events reached committed Spark offsets. The run report
recorded Kafka success, followed by an observation-count assertion failure.
Offline reproduction identified seven provenance rejections: the validation
fixture marked events synthetic while retaining non-synthetic retailer and region
labels. Fixture construction now honors the existing provenance contract.
Docker-free regression tests verify persistence through the shared raw-record
boundary. A second live run then passed all ten stages, with 8 of 8 expected
observations in PostgreSQL and Cassandra and no dead letters. The fixtures are
small and fictional, so this shows correctness rather than throughput. A separate
[load run](STREAMING_VALIDATION.md#december-22-2026-load-run) covers 5 to 100 events per second.

The second public quantity-evidence screening admitted no cases. Candidate
archives that could not be opened and reports without two independently dated
package states remain outside the public registry. See
`docs/QUANTITY_EVIDENCE_CANDIDATES.md` and
`docs/QUANTITY_EVIDENCE_REJECTED.md` for the evidence boundary.

## What a reviewer can assess next

A reviewer can inspect the frozen artifact and method, reproduce the read-only
readiness audit, run fixture tests and exercise the comparison tools in either
language. Production forecasting still needs dated quantities, record-level
availability, sufficiently dense observations, temporally separated calibration
and evaluation, and a successful promotion review. Matching evaluation requires
independent adjudication and the predefined blinded sessions. The project
currently demonstrates an auditable workflow and explicit limits. Its predictive
accuracy, shopper benefit and production-scale reliability remain unmeasured.
