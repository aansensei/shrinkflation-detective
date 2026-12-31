# Architectural Decisions and Assumptions

Every decision made without waiting for interactive confirmation is recorded here.

## 1. Repository and Build Assumptions

1. **Monorepo layout:** Adopted the exact layout specified in the handoff brief (`db/`, `services/ingestion/`, `services/streaming/`, `services/ml/`, `services/api/`, `apps/web/`, `brand/`, `docs/`, `tests/`, `scripts/`).
2. **Python packaging:** Consolidated Python dependencies into a single root `pyproject.toml` with optional dependency groups (`dev`, `api`, `ingestion`, `streaming`, `ml`) targeting Python 3.11+, Pydantic v2, ruff (line length 100), and mypy.
3. **Environment variables:** `.env.example` lists every required variable name with an empty value. No default secrets or credentials exist anywhere in the repository or compose files.
4. **Windows WSL2 Docker footprint:** `docker-compose.yml` uses three profiles (`core`, `streaming`, `full`). Cassandra heap is capped at `512M` (`MAX_HEAP_SIZE=512M`, `HEAP_NEWSIZE=128M`), Kafka runs in single-node KRaft mode without Zookeeper, and every container defines memory limits and healthchecks.

## 2. FRED Series Verification

All six macro series identifiers used by `services/ml/macro_bridge/` were verified directly against FRED (`https://fred.stlouisfed.org/series/<ID>`) on 2026-12-02:

| Series ID | Verified FRED Title | Frequency and Units | Source Status |
| --- | --- | --- | --- |
| `CPIAUCSL` | Consumer Price Index for All Urban Consumers: All Items in U.S. City Average | Monthly, Index 1982-1984=100, SA | Present in Macro Event Lab |
| `CPILFESL` | Consumer Price Index for All Urban Consumers: All Items Less Food and Energy in U.S. City Average | Monthly, Index 1982-1984=100, SA | Present in Macro Event Lab |
| `CUSR0000SAH1` | Consumer Price Index for All Urban Consumers: Shelter in U.S. City Average | Monthly, Index 1982-1984=100, SA | Present in Macro Event Lab |
| `CUSR0000SAF11` | Consumer Price Index for All Urban Consumers: Food at Home in U.S. City Average | Monthly, Index 1982-1984=100, SA | Added for retail grocery alignment |
| `PPIACO` | Producer Price Index by Commodity: All Commodities | Monthly, Index 1982=100, NSA | Added for Hypothesis H1 (cost push) |
| `WPSFD49207` | Producer Price Index by Commodity: Final Demand: Finished Goods | Monthly, Index 1982=100, SA | Added for Hypothesis H1 (finished goods) |

## 3. Unit Normalizer Assumptions

1. **Base storage units:** Solid mass is stored in grams (`g`), liquid volume in milliliters (`ml`), and discrete count items in count (`ct`).
2. **Display unit prices:** Derived helpers compute `$/oz` (from `g`), `$/fl oz` and `$/ml` (from `ml`), and `$/count` (from `ct`) for UI and API responses while preserving base `price_per_100_base` for cross-SKU comparisons.
3. **Slash-delimited Kroger strings:** Legacy Kroger fixtures contain strings such as `4 ct / 12 fl oz` and `6 pk / 12 fl oz`. The parser multiplies the pack count by the per-item volume or weight when a count precedes a slash and a mass/volume follows (`4 * 12 fl oz = 48 fl oz`). Strings such as `100 fl oz / 100 loads` prioritize the leading physical measure (`100 fl oz`).
4. **Fractional sizes:** Legacy fixtures contain `1/2 gal`. The parser supports simple fractions (`1/2`, `1/4`, `3/4`) before a unit.
5. **Legacy `quart` anomaly:** In the legacy normalizer, `quart` was accidentally placed in `UNIT_TO_COUNT`. In the ported normalizer, `quart` and `quarts` map to milliliters (`946.353 ml`), matching `qt`.

## 4. Frontend Stack and Pinned Versions

Package versions in `apps/web/package.json` were checked against npm on 2026-12-02 and pinned to exact versions:

- `next`: `16.4.6`
- `react` and `react-dom`: `19.3.1`
- `tailwindcss` and `@tailwindcss/postcss`: `4.3.5`
- `lucide-react`: `1.86.0` (chosen icon family; see `docs/decisions/ADR-002-icon-family.md`)
- `@tanstack/react-table`: `8.21.3` (the table code uses the v8 API: `useReactTable`, `getCoreRowModel`. Version 9 renamed these, so a migration is a separate task)
- `echarts`: `6.1.0`
- `cmdk`: `1.1.1`
- `clsx`: `2.1.1`
- `tailwind-merge`: `3.7.2`
- `typescript`: `7.0.2` (latest tag on the npm registry, checked with `npm view`)
- `@types/react`: `19.3.3`, `@types/react-dom`: `19.3.0`, `@types/node`: `26.6.11`

## 5. Brand and Icon Decisions

1. **Icon family:** Selected **Lucide** (`lucide-react` `1.86.0`) because it is actively maintained (published within hours of this build), MIT-licensed, tree-shakeable as React SVG components, and uses a clean uniform stroke geometry that matches the sharp terminal aesthetic.
2. **Logo concept:** Produced three geometric concepts in `brand/concepts/` (`concept-1-fedora-a.svg`, `concept-2-lens-a.svg`, `concept-3-brim-a.svg`). Selected **Concept 2 (Magnifier Lens A)** because the capital A remains unmistakably legible at 16px while the circular lens ring and diagonal handle frame the letter cleanly without hiding its crossbar.
3. **Favicon rasterization:** `brand/build_icons.py` uses Pillow (`PIL`, verified installed in this environment) with 4x supersampled geometric rendering (and optional CairoSVG support when installed) to generate every PNG, multi-resolution ICO, and OG social image deterministically.

## 6. Sample Data Honesty

All products, brands, and retailers displayed in the initial UI (`apps/web/src/mocks/`) are strictly fictional (for example, Northvale Pantry, Harborlight Dairy, Copperfield Goods, Pinecrest Market, Lakeview Mart). Real Kroger raw fixtures live only in `tests/fixtures/` for parser and baseline-detector verification and are never displayed with fabricated shrinkflation events.

## 7. Sandbox Verification Limits

The current virtual environment uses Python 3.14.3; code remains Python 3.11 compatible.
Ruff, Mypy, focused tests, TypeScript and emoji checks execute locally. Full pytest
is blocked in an existing API TestClient during Windows socketpair initialization.
Next.js Webpack production build passes using local font stacks. Turbopack failed
in CSS child-process communication. The local preview server was unreachable from
the browser, so the 375 px layout is unverified. Package DNS failure leaves actual
datasketch and ML integration remain unverified. No live result is inferred from fakes.

## 8. Open collection scope

The owner delegated source selection for a larger and richer dataset. The daily
collector therefore uses the official Open Prices public exports across countries
and currencies. Stable provider IDs preserve edits and retirements. Product size
metadata describes the collection snapshot and is never used as a historical
size label for an earlier price. The independently downloaded UK dataset remains
a price-history reference, separate from the ODbL archive. See
[open data collection](OPEN_DATA_COLLECTION.md) for provenance and recovery rules.

## 9. Outbox retention scope

Content identity describes analytical payload equality, not event identity. Repeated
transitions require an ordered occurrence manifest. Existing bronze checksums remain
unchanged. Recovery helpers are isolated from the collector until durable recovery,
manifest reconciliation and a schema migration are approved. A local recovery folder
is insufficient for hosted retention. See ADR 005 for the write budget and failure cases.

## 10. Open Prices silver observations

Silver exports read the active catalog in a read-only SQLite transaction. Provider
price dates describe retrospective observations. The corresponding export download
clock supplies a conservative availability bound for the snapshot; it cannot certify
past revision availability. Bad rows remain visible with flags and are excluded from
eligible history. Currency validation checks code shape, not ISO membership. Package
shelf-price histories remain usable as shelf prices, with historical quantity explicitly
unverified. Only an explicit price_per basis supports normalization. No current product
quantity is joined. JSONL with decimal strings avoids requiring another dependency.

## 11. Forecast feasibility screen

Retrospective barcode-store-currency-basis series exclude same-day price conflicts
instead of choosing or averaging a price. Dense feature-target support requires 45
consecutive observed dates, with 30 days of lookback and a 14-day target. A 130-day
run is only a screen for 30 initial labeled origins, a 14-day purge and three blocks
of 14 validation origins. It does not provide separate calibration and final test
sets. Snapshot availability cannot reconstruct historical revision vintages. Sparse
exact-target pairs may support descriptive benchmarks, not production normalized-price
or package-shrinkage claims. No training is triggered by the audit.

## 12. Split conformal scope

CQR uses the exact ceil((n + 1) * (1 - alpha)) score rank with signed corrections.
An unavailable rank returns infinity, rather than silently clipping to a finite
interval. Decimal rank arithmetic avoids binary rounding at integer boundaries.
Coverage depends on exchangeability and independent calibration labels. Neither
arbitrary shift nor temporal dependence receives an unsupported coverage claim.
The synthetic rank test measures only arithmetic coverage, not model accuracy.

## 13. Injectable feature stores

Feature identities must include store, currency and price basis. Daily lags use exact
UTC dates and the latest observed clock, then latest available vintage. Both clocks
are filtered independently. Thirty complete historical dates are required; sparse
histories are not filled. Population standard deviation uses those 30 price levels.
Quantity changes require independently measured same-unit observations. Macro YoY
uses the latest known monthly value and its known year-earlier month. Missing quantity,
sketch, holiday or macro evidence remains None. Holidays are injected rather than
invented or hardcoded. Unversioned live caches cannot satisfy this historical contract.

## 14. Temporal quantile evaluation

Equal origin timestamps remain in the same validation block. Training labels must
have target and availability clocks strictly before the validation start. Fold loss
is weighted by validation row count. The injected estimator must fit a fresh model
for each fold and quantile. Training tables must use one currency and unit basis,
with separate temporal calibration and final test sets reserved before tuning.
The trainer accepts only explicitly synthetic Parquet rows for one currency and
base unit. It reserves 14 resolved calibration origins and 14 later test origins.
The fit and calibration windows exclude labels unavailable at the next cutoff.
The two outer predictions are ordered before interval scoring. Pinball loss measures
raw quantile predictions. MLflow writes locally, and registration is opt-in.
The fakes exercise evaluation and logging contracts without measuring model performance.

## 15. Attribution boundary

Grouping accepts signed exact-explainer outputs, requires every numeric feature and
rejects additivity failures instead of hiding them in a residual group. Driver names
describe associations, not causal identification. Fixture additivity tests validate
grouping and the adapter contract. The adapter uses LightGBM native feature
contributions in booster feature order, including the expected-value column.
The native model calculation remains unverified.

## 16. Decisions and monitoring honesty

A conformal interval does not identify a predictive CDF. Drop probability remains
None. Buy/Wait compares the current price to the median; expected_savings_pct retains
its interface name but reports positive median-implied savings, not an expectation.
P90 breaches are flags, not proof of deception. Quantity-drop labels require independent
measured evidence, never a current metadata edit. Decisions require finite ordered bounds.
The local JSONL ledger has one writer. A trusted external tip is required to detect
truncation or a fully recomputed chain; hashes alone do not make a file immutable.

Monitoring JSONL rows carry forecast, target and availability clocks, model version,
currency, base unit and explicit synthetic status. Unresolved outcomes or mixed cohorts
are rejected. Wilson intervals are binomial-reference diagnostics; dependent forecasts
do not acquire an independent-sample confidence guarantee. Missing drift evaluation
is None. The opt-in Evidently adapter compares columns observed in both windows,
including resolved targets. Its native environment has not been verified.

## 17. Collection operational assumptions

Kroger collection is optional. Store IDs supply filter.locationId. ZIP discovery is
bounded, not a store census. Scopes, numeric quotas, pagination details and permission
to retain history remain unverified in this session. The weekly job stays gated;
daily collection uses Open Prices. Kroger envelopes include unchanged records,
store, category and fetch time. SHA-256 covers uncompressed bytes. Local landing
precedes the category transaction and committed counters. Interrupted runs can remain
running. Kafka replay is at least once. Psycopg is currently in the api extra, not
ingestion alone. Dependency consolidation is proposed in ADR 006 without applying it.

## 18. Synthetic generation operational assumptions

Rates are per-SKU probabilities over the horizon, not daily hazards. Each SKU gets
at most one event of each kind. Events require an earlier observation. Fake sales
require three markup days and an earlier reference; short horizons can have none.
Fake and honest sale windows do not overlap. Shrinks and macro activation may overlap
sales. Counts remain integral and physical quantities use hundredths. Seeded macro
arrays and pass-through values belong to saved configuration, without a live bridge.

Macro labels mark the first nonzero rounded shelf-price response against a same-day
counterfactual. Background noise and January 1, July 4 and December 25 discounts are
simulation choices. Labels retain fractional magnitude and before/after evidence.
Digests identify generated canonical payloads, not real bronze history. Diagnostics
use promo price when present. The LAG baseline can miss a shrink during a discount.
The plain benchmark disables promotions, fake sales and macro activation. Null
precision or recall means a zero denominator. All outputs stay excluded from real
retailer metrics and model-performance claims. No additional dependency is needed.

## 19. Streaming operational assumptions

The local image targets Spark 3.5.3, Scala 2.12 and managed Python 3.11. Runtime checks
enforce Spark and Scala. Downloads and actual container compatibility remain locally
unverified. Host Python 3.14 does not establish pinned Cassandra-driver compatibility.
SCD2 is global to retailer/SKU. Observation identity is product, region and UTC
millisecond. Conflicting payloads go to DLQ. Late prices do not rewind current SCD2.

The durable observation ledger deduplicates exact replays. Cassandra and Redis writes
repeat to repair partial failures. No distributed transaction exists. One writer and
one checkpoint are supported. External failures fail the batch; retry its checkpoint.
The synchronous driver-side design is demo-scale. Repricing uses 30 UTC day buckets
and one prior store anchor, compares stores separately, then aggregates into the
existing product Redis key. That cache is not an ML vintage store.

Redis owns only known weight_delta_pct, cms_reprice_30d and as_of_utc, with an
86400-second TTL. Unknown owned fields are deleted, not zeroed. Atomic writes reject
older times. Synthetic ingestion needs opt-in and a disposable stack with separate
STREAM_DATABASE_URL. MinHash uses seed 42, size-stripped word unigrams/bigrams, stable
SKU order and minimum-SKU union roots. LSH can miss candidates and does not prove
identity. Count-Min tests are empirical; digest collisions are assumed negligible.
Container and pure-test requirements are separate. CI already installs the test
requirements. Local DNS failure leaves two real-datasketch checks unverified.

## 20. Scheduled collection recovery

The daily collector uses one 12:23 UTC cron trigger. A six-minute cron refresh
preserves daily frequency while providing a publishable schedule recovery attempt.
There is no evidence that the missing trigger was caused by collector code or an
unavailable actor. GitHub's scheduler cause remains unverified. No automatic retry
schedule, extra database collection, dependency or external scheduler is added.
Manual success is insufficient: recovery requires a successful run whose event
is schedule on the default branch. The existing state restoration and retention
settings remain the recovery boundary; a missing state can rebuild the catalog.

## 21. Native preview health consistency

The native synthetic runner publishes its measured drift result into the same
health artifact used by the API. Missing evidence stays unknown. Health evaluation
uses the holdout label availability clock and retains synthetic labeling and expiry.
The documented setup installs the existing api and ml extras in a separate compatible
Python environment under ignored data. This avoids changing dependency constraints
or replacing the existing environment to accommodate an unavailable PyArrow wheel.

The verified Windows selection uses the already installed Python 3.12 runtime and
LightGBM 4.6.0 within the declared range. LightGBM 4.7.0 produced a first-fold access
violation on this host; its precise native cause remains unverified. Measured
synthetic results are reported beside the stronger last-value baseline. Historical
artifacts retain their original expiry rather than being relabeled as live output.

## 22. First practical shopping workspace

The owner's current request authorizes building a real-data web workspace. The
initial slice uses an explicitly bounded, country-balanced Open Prices snapshot
generated from the existing archive in a read-only transaction. Static hosting
remains the deployment target; no new public API host or database write is added.
The shopper can compare compatible offers immediately through unit arithmetic.
Only an observation's explicit basis permits automatic normalization. Package
quantity must be entered by the shopper, not borrowed from current product metadata.
Provider display labels are normalized to remove pictographs and punctuation
dashes without changing recorded price facts. An observation whose published
name, brand, store or city contains an email address is withheld whole, because
the text left after redaction is not a reliable label. Eligible counts describe
observations that can be published. No ML purchase recommendation is
served until a real-data model passes its readiness and baseline gates.

## 23. Collection to website publication

The current owner request includes connecting collected real data to the website.
The publication workflow builds trusted main source after a successful main daily
collection, a relevant source push or a manual request. It restores only the newest
successful scheduled or manually dispatched main collection, not a failed outbox
or a branch artifact. An absent or expired archive fails publication and retains
the deployed site rather than substituting sample prices or an older archive.

The existing read-only exporter applies the same quantity, license and label rules.
The static output must contain a nonempty real catalog identical to the exported
bytes and both language routes before deployment. This adds no public database
access, database writes, model recommendation or data commits. Existing fictional
editorial pages retain sample labels. Collection success and website deployment
are separate outcomes with separate workflow records.

The chosen hosting path is GitHub Pages artifact deployment rather than generated
commits on gh-pages. Activation switches the existing Pages build type to workflow,
preserving its domain and HTTPS settings. The owner activation script saves the
previous source setting in ignored local data. Git operations still require owner
approval, and remote execution is unverified until a deployment completes.

## 24. Real histories across the primary website

The owner prioritizes observed old and new prices across the main pages before
the personal price book. The book foundation is preserved in an ignored checkpoint,
without adding an unused production feature. The real overview, price-change ledger,
history inspector and model-readiness page use the same public archive export.
Fictional editorial content remains explicitly labeled in the examples section.

A comparable history keeps barcode, store, currency and reported price basis fixed.
Different prices on one date make that date ambiguous and exclude it from comparison.
Identical same-day prices collapse to one deterministic source record. Sparse dates
are never filled. Publication caps the selected series and points, preserves the
first and newest points, and discloses both caps and excluded conflicts.

Price change and normalized unit-price change are separate from package shrinkage.
Package quantities are not inferred from current product metadata. Shrinkage,
production quantile forecasts and their explanations remain unavailable without
their required evidence. Model-readiness counts come from the existing real-data
feasibility audit, not fictional performance values. Annual spending differences
are explicitly user-controlled scenarios based on two recorded prices.

## 25. Preserve the Overview story and investigate hidden package loss

The opening noodle observation and its interactive timeline belong on Overview.
The following magnifying-glass shelf uses real products, source photos and dated
price records. Fictional specimens remain in the labeled examples section.
Current catalog photos and quantity labels are not historical package evidence.

Shrinkflation includes a smaller package at the same shelf price. Preserve raw
labels such as oz and fl oz while normalizing compatible dimensions for comparison.
A regression covers 10 oz becoming 8.5 oz at the same price: 15 percent less product
and about 17.65 percent higher unit cost. Dated old and new quantities are required
before labeling a real case as package shrinkage. Reduced ingredients or quality
require their own evidence and cannot be established from price records alone.

## 26. Illustrated real shelf and return to top

The owner prefers the demo's schematic package drawings over source photographs.
Reuse the existing SVG renderer for both sample and real shelves, with an explicit
unknown quantity mode that does not shrink the silhouette or draw a loss hatch.
Real cards use original line art, plain brand names and actual recorded prices.
Price change percentages must not be presented as measured package loss. The
current source does not establish old and new quantities for these six cases.
Illustrations are schematics and do not reproduce retailer photos or brand logos.
No claim is made that using an illustration guarantees freedom from rights claims.

A circular arrow button appears after scrolling 320 pixels on every EN and VI
page. It sits above mobile navigation and the contents control, respects reduced
motion and returns keyboard focus to the main content when the scroll completes.

## 27. Prefer reviewed shrink cases for the illustrated shelf

The owner requests cases with established quantity changes so the loupe can show
actual loss. Feature six historical reports checked against Which? and a Yale
Economics senior essay. Keep source publication dates separate from observation
dates and these editorial facts separate from Open Prices and the training archive.
Only the tea case has an exact source price pair in this collection. The remaining
cases show verified reported package reductions without invented shelf prices.
The underlying live price inspector remains available below the shelf.

## 28. Featured cases need price and quantity together

The owner requires the original demo's full comparison: price, contents and the
unit-cost effect. Source-reviewed quantity alone does not qualify a featured case.
Replace incomplete cases with six exact source price pairs and quantities from
Which? and IPLC. Each card exposes both sides plus per 100 g, per 100 ml or per item.
Calculate shelf-price change and contents loss separately from unit-cost change.
Reject missing or invalid prices, and round only the displayed result. The source
reports historical comparisons; their publication dates are not invented snapshots.

## 29. Personal price book, readiness automation, and release manifest

The browser-only Personal Price Book (`sd-price-book-v1` on `/shop` and `/vi/shop`)
is integrated with explicit `user-entered` badges, inline confirmation before
destructive edits, deletions, or conflicting full-book replacement, bounded
schema-v1 JSON import/export (500 entries, 1 MiB UTF-8), and non-destructive
error recovery when browser storage is unreadable or unavailable. User-entered
entries never enter the public snapshot, SFI, or ML training tables.

Automated ML readiness assessment (`services/ml/readiness.py` and
`.github/workflows/ml_readiness.yml`) runs read-only (`?mode=ro`) with base
dependencies only, distinguishing valid `not_ready` (`NO GO`, exit 0, zero
training calls) from missing or corrupt state (exit 1, no output). Static Pages
verification (`services/ingestion/web_publication.py`) emits `release-manifest.json`
binding source commit, collection run provenance, and snapshot SHA-256 bytes,
and enforces base-path resolution across all 16 EN and VI routes.

## 29. Reviewed release gates

Readiness report outputs must differ from the SQLite source and from each other.
This is enforced before auditing or writing any files. The regular non-Pages build
runs on pull requests; main retains the Pages build and the real-data publication
build. Publication records the checked-out source SHA and checks it against main
before deployment, skipping superseded source. The owner release command watches
the existing push-triggered workflows instead of dispatching a duplicate deployment.
Workflow changes still require a real GitHub run before remote acceptance is claimed.

## 30. Canonical historical quantity evidence

1. **Single canonical registry:** Curated historical package-quantity facts live in one tracked JSON file (`apps/web/src/data/quantity_evidence.v1.json`) consumed by both `services/ingestion/quantity_evidence.py` and `apps/web/src/lib/quantityEvidence.ts` (which derives `VERIFIED_SHRINK_CASES`). The derived public artifact (`apps/web/public/data/quantity-evidence.json`) is generated at build/publication time and excluded from Git.
2. **Fluid-ounce jurisdiction ambiguity:** Mass `oz` (`28.349523125 g`) and explicit US fluid ounce `us_fl_oz` (`29.5735295625 ml`) use exact project factors. Ambiguous fluid-ounce labels with unspecified jurisdiction are preserved as `ambiguous_fl_oz` and marked `not_ready` (`ambiguous_fluid_ounce`) rather than silently assuming US or Imperial volume.
3. **Separate eligibility gates:** Historical source comparisons with unknown exact purchase dates (such as the six UK shelf cases) remain eligible for the detective shelf when a valid paired price is documented, while `exact_observation_join` remains `blocked` until confirmed barcode (preserving leading zeros), named retailer, compatible non-ambiguous dimension, and exact `YYYY-MM-DD` before/after dates are documented.
4. **No silent backfill or synthetic leakage:** Broad year/month report periods are never converted to January 1 or matched onto arbitrary Open Prices observations. Synthetic golden fixtures (`tests/fixtures/quantity_evidence_golden.json`) are marked `is_synthetic: true` and rejected from real public history matching and production publication.
5. **Exact matching scope:** A retailer chain name does not establish an individual store. Exact joins also require a confirmed Open Prices location ID, matching country, package price basis and both reported prices. Structural-only real records cannot join. The six historical cases have no exact availability timestamp and retain `source.available_at: null` rather than deriving midnight from a publication date.
6. **Release integrity:** Verification recomputes the entire canonical evidence representation and its snapshot-bound matching result. Registry hash and record count alone cannot establish that exported facts were preserved. Source registries, snapshots and SQLite files must not be overwritten by generated evidence or manifest output.

## 31. Decision workflow and task-specific ML planning

The next learned task is product-pair ranking with independently labeled real
identities, followed by evidence review. This was selected because the existing
forecast gate needs unavailable dense histories, while product matching can be
evaluated with a separately acquired labeled dataset. No current model is approved
by this planning choice. Same-family, coexisting sizes and confirmed succession
are distinct relations; similarity and model confidence cannot replace evidence.

The user-facing outcome is a supported unit-cost and constant-quantity basket
decision. Existing `packs` describes an offer's contents, not household purchase
frequency. Basket weights and periods must be explicit, and the symmetric
price/size accounting contribution is separate from TreeSHAP and causal inference.
No synthetic fixture or private price-book entry enters public model training by
default. Linkage, statistical detection, forecasting and operational serving need
separate readiness criteria. The full streaming/forecasting roadmap is preserved.

## 32. Constant-quantity basket configuration and US beverages M1/M2 boundaries

1. **Basket config isolation:** Basket comparison settings (selected currency, explicit non-overlapping Period 0 and Period 1 dates, selected group keys, per-item reference offer counts `n_i`, and comparison-interval cap in days) live in `sd-basket-config-v1`, keeping `sd-price-book-v1` untouched for full storage and import/export compatibility.
2. **Offer contents vs purchase count:** `packs` inside `sd-price-book-v1` always represents the pack multiplier inside a single quoted retail offer (`totalQuantity = packs * quantityPerPack`) and never acts as household purchase frequency; basket scenario weighting is provided solely by explicit `n_i`.
3. **Non-overlapping calendar semantics and latest-observation pick:** Within explicit non-overlapping closed intervals `[p0.start, p0.end]` before `[p1.start, p1.end]`, a basket item picks the latest unambiguous observation on or before the respective period end inside that period window, rejects same-day multi-price or multi-quantity conflicts (`conflicting_same_day`), rejects mixed currencies and incompatible dimensions, and reports any matched partial subset alongside Period 0 reference expenditure coverage.
4. **Union-find group-disjoint matching splits:** In `services/ml/matching/labeling.py`, candidate product families merge across any reviewed pair linking shared product IDs before partitioning into `train_tune`, `calibration`, and `final_test`, preventing node and family leakage. Pairs labeled `unknown` stay excluded from binary metrics and training/calibration.
5. **Conservative abstention and single-snapshot boundary:** High-scoring pairs with generic/short titles lacking variant qualifiers (for example `"Pepsi Cola"` without sugar/caffeine qualifiers) or distinct brands lacking a 7-digit UPC prefix link route to `abstain_unresolved`. Because the local `data/open_prices/state.sqlite3` snapshot (`2026-12-02`) spans one availability day and lacks a timed clerical study, the `hist-gbdt-shallow-v1` matcher remains strictly `shadow_only`.

## 33. Inspected pilot uncertainty and replay identity

Source-metadata labels are single-pass pilot judgments, not independently
adjudicated truth. A finite all-success family bootstrap has an unavailable
population precision bound. Other bootstrap estimates remain descriptive of the
selected pilot. Calibration diagnostics do not establish deployment calibration.
The matching artifact stays offline until its publication contract is integrated.
The public matching endpoint reports unavailable without a fake numeric fallback.

Basket maxGapDays is an observation-to-observation interval cap, not a guarantee
of freshness within each window. Missing weights mean a one-offer scenario;
explicit weights record a user choice. Private entries never enter public ML.

Streaming observation identity is checked while holding the resolved product lock
and before consulting current package state. An exact accepted observation replay
repairs downstream writes even if another store advanced the package at the same
timestamp. A different fingerprint still rejects and rolls back. Offline fakes
do not establish live database locking or global exactly-once behavior.

## 34. Operator matching review, prospective gate, and whole-package checkout planning

1. **Append-only review authority boundary:** Operator annotations (`sd-matching-review-v1`) are stored strictly in browser localStorage with explicit JSON import/export and are never submitted to any public endpoint. Entering multiple reviewer handles locally never establishes independent second-human adjudication (`review_authority` stays `local_operator` unless externally adjudicated). Any `confirmed_successor` claim requires validated dated transition evidence (`services/ingestion/quantity_evidence.py` in Python or explicit evidence-case confirmation in browser); `unknown`, `skip`, and `disagreement` stay unresolved and never coerce to binary truth.
2. **Prospective manifest exclusions and blocking audit:** `services/ml/matching/prospective_eval.py` freezes `source_state_sha256`, `pilot_labels_sha256`, `feature_schema_sha256`, `frozen_threshold`, and all inspected pilot `product_id` and `family_id` exclusions before evaluation. Reshuffling inspected pilot rows is rejected; absent post-cutoff captures or independent adjudications return `blocked`. Blocking predicate recall (`brand_block`) is tracked separately from `discovery_source` provenance so selected-sample diagnostics are not reported as general blind recall.
3. **Whole-package integer checkout optimization:** `apps/web/src/lib/checkoutOptimizer.ts` uses `BigInt` scaled-integer money (`scale_1e4` default) and exact `Rational` unit factors matching `shopping.ts`, rejecting sub-precision inputs (`sub_precision_money`) and unconfirmed `package`/`unknown` public observations. Lossless pruning preserves store identity when `maxStores` or `visitCostByStore` constraints apply. Bounded branch-and-bound (`maxItems = 10`, `maxOffers = 40`, `maxNodes = 250000`, `maxMs = 2000`, cooperative `AbortSignal`) distinguishes `proven_optimum`, `feasible_incumbent`, `infeasible`, and `unknown_timeout`, keeping subjective trip costs separate from register cash totals and never mutating `sd-price-book-v1`.
4. **Blinded study protocol and storage hardening (v2 contract):** Prospective studies require a verified v2 `ProspectiveManifest` with non-null `cutoff_at`, exclude products with `available_at is None`, reject immutable freeze overwrites, and separate `adjudicated_*` accuracy from `local_operator_*` outcomes plus incremental active effort (`sum` across deduplicated initial/correction attempts with zero adjudicator fallback). Browser storage uses `schema_version: 2` under `sd-matching-blind-study-v1` (migrating v1) to persist `ui_state` (`current_item_index`, `current_pair_id`, `is_manually_paused`, bounded `in_flight_pair_timers`) without charging offline wall-clock time; `BlindReviewStudy.tsx` starts with `decision = null` and restricts forward navigation to `getMaxNavigableStudyIndex` until each pair has an active decision. Global top-K truncation across components (`selection_truncation_active`) allows practice timing dry runs and descriptive yields while blocking causal arm inference (`ranking_dependent_global_truncation_unidentifiable`) because truncated pair inclusion mixes component composition with unrandomized score ordering. Paired-block inference permutes arm labels strictly within `randomization_block_id` (`2^B` exact flips for `B <= 13`) and suppresses degenerate zero-variance CIs (`hi - lo <= 1e-12`).

## 35. Package size study: revisions, providers, and published artifact

1. **A revision is a distinct modified date.** FoodData Central republishes unchanged records, so the newest row per barcode and `modified_date` stands for that revision. Two real edits on one day collapse into one, which is accepted because the archive gives no finer ordering.
2. **Time comparisons stay inside one data provider.** Provider coverage changes over the study window, so the only change over time reported as a finding is the Label Insight difference between `2021` and `2022-2023`.
3. **The study artifact is versioned.** `apps/web/public/data/package-size-study.json` is committed because the static build reads it and the source archive (about 450 MB) is not available to the publishing workflow. It is derived from CC0 data.

## 36. Package size backend defense (2026-12-12)

1. The handoff's requested focus clone is outside the available write roots. Work uses a clean copy of its tracked cdebfab files and Git metadata at C:/workspace/shrinkflation-backend. The original repositories and grading files remain untouched except the permitted journey append. Fetch was attempted in the writable copy and failed because github.com could not resolve. Remote freshness beyond the local snapshot is unverified.
2. Raw declarations that contradict themselves cannot prove which amount is correct. The frozen metric-priority comparison remains in place. Machine text review flags ambiguity without assigning manual precision verdicts.
3. Robustness specifications are post hoc. Owners are ranked by primary event count, ties by normalized key; equal-owner means average within-owner shares among owners present in each set or period. Missing owners retain barcode singleton clusters. All leave-one-owner-out variants include both headline and LI difference intervals.
4. Precision scoring retains the exact original 60-row sample and original stratum populations. Exact hypergeometric stratum bounds with Bonferroni combination are conservative and avoid unjustified all-success certainty. Coverage assumes random sampling within strata and does not measure reviewer accuracy. No owner's judgments are used to develop or test the scorer.
5. No additional data, downloads, package installations, front end source edits, commits, pushes, dispatches or deployments are part of this work.

The equal-owner joint bootstrap samples the full observed owner universe, retaining empty LI-period contributions and omitting them from each period mean. This conditions the empirical resampling frame on all observed owners, rather than independently resampling the two LI periods.

## 37. Review corrections and authorized release (2026-12-12)

1. The owner authorizes one commit and push to main after all gates pass. This replaces the earlier prohibition for this batch. The writable backend copy remains the working tree. A failed network fetch does not verify remote freshness; a failed push retains the commit and requires the owner to run the exact push command. No remote URL or credentials are changed.
2. Published bootstrap intervals use the single 10,000-replicate constant in rates.py. Leave-one-owner-out rows start at 400; any endpoint within 3 points of its decision threshold is recomputed at 10,000 with a second seed. Both extrema quoted in the findings also use full draws. Main variants and the overall baseline use seeds 42 and 43. A conclusion is labeled only when both seeds agree; otherwise it is seed_sensitive. The Stonyfield claim from the 400-draw run is sampling noise, not evidence of a disappearing LI effect.
3. One or two comma-following digits denote decimal amounts, while three-digit comma groups denote thousands. This is a parser correction, not an assumed source correction. The literal 0Z typo remains uninterpreted because the metric amount suffices. The original 60-event sample and its immutable metadata must stay identical.
4. The second implementation was aligned to the primary rules after reconciliation. Matching records document that alignment and do not confirm the method or measure precision.
5. The only front end scope is the bilingual time-trend warning. It reads validated robustness intervals, requires agreement across both seeds, uses theme tokens and renders nothing extra when robustness is absent. No interval bounds are embedded in UI copy.

## 38. Project progress follow-up (2026-12-12)

1. Released f80ea34 is the published baseline checked during the progress audit. GitHub CI and Pages publication succeeded and live EN/VI warnings were observed. The owner separately authorizes a follow-up commit and push for the readiness and deployment fixes after their gates pass.
2. Readiness views use the same validated Open Prices catalog as the history view. An unconditional readiness fetch skip is a UI bug, not proof that production data is unavailable. Loading and fetch failure remain distinct; the forecast gate itself is unchanged.
3. Pages deployment requires the latest trusted CI push attempt for the exact source SHA, repository, main branch and CI workflow path. Missing or pending metadata may wait for up to ten minutes; failed, cancelled, skipped or timed-out CI cannot authorize publication. The current-main check remains after the wait to reject superseded builds.
4. The local readiness archive ends on December 2 and has one availability day. Its NO GO result is not described as an audit of the newer December 12 production collection. Human grading and independent matching adjudication are not substituted with generated labels.
5. Docker is unavailable here. Local integration code and replay tests do not establish live Kafka, Postgres, Cassandra or Redis operation. No new package, account, paid service or production infrastructure is introduced.

## 39. Readiness monitoring and next delivery order (2026-12-12)

1. The next machine-executable priority is a reproducible readiness assessment after successful main collection. This monitors evidence availability without fitting, promoting or deploying a forecast model. Human grading, independent matching review and shopper evaluation remain separate requirements.
2. An automatic assessment uses the exact collection run that triggered it, rather than whichever run happens to be newest when it starts. Manual assessment may select an explicit run or the newest successful main run. Both paths retain repository, branch, event and artifact validation.
3. Report provenance includes the selected collection metadata, checked-out analysis commit and the restored SQLite SHA-256. An expected SQLite digest is checked before auditing; an artifact ZIP digest is not treated as the database digest. Invalid or mismatched expected digests fail without writing assessment outputs.
4. Successful NO GO assessments are successful monitoring runs. Operational failures remain failures. Assessment uses read-only permissions, writes no database rows and does not call training. The automatic workflow is not active until a separately authorized commit is published.
5. Run selection lives in a pure Python helper used by the workflow. Git Bash cannot start inside this Windows sandbox. Trust and selection behavior are tested directly, rather than interpreting a shell startup failure as source rejection. Live Linux workflow execution remains a release verification step.
6. The proposed five-session shopper pilot is formative. Its three fixed tasks use disclosed sample inputs and an answer key; no sessions, timing results or human verdicts are generated by code.

## 40. Retained snapshot clocks and matching research (2026-12-12)

1. current_records.snapshot identifies the latest import containing a record, including unchanged facts, and is used for retirement detection. Its availability-day count is not a count of collection jobs or retained snapshot download dates. Readiness reports these retained clocks separately without changing existing eligibility counts or training reasons.
2. Retained snapshot coverage uses only valid timezone-aware price-snapshot metadata available by the audit cutoff. Duplicate downloads with the same stored digest do not establish additional retained dates. Product snapshots, future clocks and invalid metadata cannot inflate the count. This diagnostic does not reconstruct record-level revision histories or prove point-in-time safety.
3. No collector schema migration, raw-envelope rewrite or first-seen backfill is included. Recovering ordered price versions needs its own evidence contract and replay validation; changing the retirement pointer would break import semantics.
4. Ditto is a research challenger for matching, not an adopted model or a shrinkage detector. Its entity-identity labels differ from this project's comparability and succession labels. Preserve the frozen baseline, independent evaluation and numeric/unit checks. No model download, package installation or training is authorized merely by reading the paper.

## 41. Overview and story preservation (2026-12-12)

1. The owner requires the noodle story and the interactive sourced loupe on the first page in both languages. The home route is Overview; the full package-size study belongs on a separate Findings route. These are permanent route acceptance requirements.
2. BowlStory, RealDetectiveShelf, JewellersLoupe and the package illustrations keep their source bytes and interactions. Overview uses the existing story variant with its shelf and comparison links. Only surrounding page composition, navigation and introductory copy change.
3. Overview explains the motivation, implemented work and current research limits with concise, objective copy. No recruiter-facing labels, reading-time promises, invented outcomes, model promotion or promotional claims are shown. Existing theme tokens, fonts and illustrations remain the visual foundation.
4. Findings retains the study artifact, charts, case browser and robustness warnings. Existing study fragment links from the home route resolve to the matching Findings fragment. Publication verification includes both new language routes. Regression checks assert the home story and loupe rather than accepting their presence only on the examples page.

## 42. Prospective matching time boundaries (2026-12-13)

1. A prospective two-arm study needs a frozen prospective manifest with a cutoff.
   A cutoff passed by argument is accepted only when it matches that manifest.
   This is the stricter of two designs: a bare timestamp does not establish
   preregistration, and the only automated caller already supplies the manifest.
   Practice mode needs no cutoff and never supports inference. Analysis requires a
   pack and evaluator manifest built with paired randomization blocks, so a pack
   prepared without them fails the manifest hash check and must be generated again
   from the same frozen manifest before anyone reviews it. No human review session
   exists that would be lost.
2. Unknown or timezone-naive product availability cannot prove post-cutoff
   availability. The study builder excludes these products and those beyond its
   capture or assessment clock. The prospective evaluator rejects missing,
   timezone-naive or future availability under its post-cutoff policy.
3. Analysis rejects inputs whose clocks are impossible (a missing cutoff, a pack
   or review from the future, a review older than its pack) with an error instead
   of reporting on them. The blind pack and evaluator manifest must agree on cutoff
   and creation time. No model, threshold, pilot exclusions or source capture is
   rewritten.

## 43. Routine automation and candidate training (2026-12-12)

1. The owner requests automatic routine work without repeated AI calls. Existing
   GitHub Actions coordinate collection, readiness, browser checks and isolated
   matching candidates. No LLM client, always-on process, new secret or paid
   service is added. Actions and storage usage remain subject to GitHub allowances.
2. Automatic training uses the existing matching algorithm and only changed
   reviewed labels. It preserves the public frozen model and returns diagnostic
   artifacts with promotion disallowed. Unchanged labels skip training and cohort
   extraction. A fingerprint excludes irrelevant source refresh clocks, permitting
   cache reuse when the labeled feature matrix is identical. Cache corruption is
   an operational error, not a reason to silently retrain.
3. Matching preparation copies the existing prospective manifest without editing
   its cutoff or exclusions. The fixed budget is 12 pairs per arm. Changed pilot
   labels block new prospective packs until manifest review, while candidate
   diagnostics remain separate. Human labels, adjudications, precision verdicts
   and shopper sessions are never generated by automation.
4. The current real-price forecast gate still reports unverified revision
   availability. The only implemented quantile trainer accepts synthetic data.
   Automation does not relabel public observations as synthetic or bypass the
   real-data gate. The automatic training path in this batch is matching only.
5. Live checks run after successful actual deployment and on a daily schedule.
   Skipped superseded publications do not require a nonexistent deployment.
   A newer deployment may satisfy health checks. Snapshot bytes and counts must
   match provenance; release and export clocks must be within 72 hours and not in
   the future. The smoke uses real historical observations, not current shelf-price
   claims. No production content or browser user storage is modified.

## 44. Candidate trainer verification and cache bounds (2026-12-12)

1. The default `ci.yml` Python job does not install `[matching-training]`
   (`numpy`, `scikit-learn`), and `ml_readiness.yml` skips training whenever
   `pilot_labels.v1.jsonl` matches `pilot_logreg_bundle.v1.json`. Real trainer
   execution on Linux is therefore verified in a separate path-filtered workflow
   (`.github/workflows/candidate_training.yml`) that installs `[dev,matching-training]`
   and sets `SD_REQUIRE_MATCHING_TRAINING=1` so missing training dependencies fail
   instead of skipping silently.
2. Path filtering limits `candidate_training.yml` to pushes, pull requests and
   manual dispatches touching candidate automation, matching features/bundles or
   test/workflow configuration, avoiding daily fixture training on unrelated runs.
3. Fictional beverage fixtures and temporary SQLite inputs stay strictly
   isolated inside test temporary directories. Production labels, frozen
   thresholds and `prospective_manifest.v2.json` remain untouched, and
   `promotion_allowed` stays `False`.
4. Non-dict JSON payloads or mismatched `labels_sha256` or `frozen_bundle_sha256`
   fields inside `training-input.json` are treated as explicit `ValueError` cache
   corruption errors rather than `TypeError` or silent cache reuse.

## 45. Bitemporal price history, shopper pilot CLI, and private reviewer kit (2026-12-12)

1. Point-in-time price versions (`price_record_versions` in `services/ingestion/open_prices.py`
   and `services/ingestion/price_version_history.py`) store only `prices` state
   transitions (`upsert` on new/changed `fact_hash` and `retire` on missing active
   records) using `downloaded_at` as `available_at`, keeping `observed_date`
   separate and leaving `current_records.snapshot` behavior unchanged for
   retirement detection. Unchanged daily refreshes do not duplicate version rows.
2. Pre-existing `state.sqlite3` archives backfill once from ordered `outbox`
   deltas (`fetched_at`) and `source_snapshots` (`downloaded_at`) without
   synthesizing `available_at` from `record["date"]` or modifying `current_records`.
   Without an outbox receipt, only active rows can use a retained snapshot clock.
   Inactive rows without retirement receipts are omitted because their snapshot
   identifies last presence and does not establish retirement availability.
   Recording version history does not satisfy the 45-day/130-day observed
   coverage gates; forecasting remains `NO GO`.
3. The private reviewer kit for run `49063692146` keeps `blind_review_pack.json`
   byte-identical and physically separated from `evaluator_manifest.json` under
   ignored `data/private/`, with no synthetic sessions or judgments.
4. `services/automation/shopper_pilot.py` validates private pilot CSVs against
   `SHOPPER_PILOT.md`, rejects duplicates and tracked output paths, keeps blank
   cells as `None`, separates first attempts, retries and assisted completions,
   and omits `notes` and `session_id` lists from summary reports.
5. Docker CLI and Docker Desktop are absent in this Windows workspace, so live
   isolated streaming stack smoke verification remains `blocked` without
   installing a VM or touching production Neon.

## 46. Web EN/VI audit, shopper tasks, and metadata fixes (2026-12-13)

1. `Overview` (`/` and `/vi/`) now uses explicit `absolute` Next.js metadata
   titles (`Overview | Shrinkflation Detective` and `Tổng quan | Shrinkflation Detective`)
   because segment-level `title.template` applies only to child routes, while
   preserving `messages["overview.meta.title"]` references in `page.tsx`.
2. `(en)/macro-health/page.tsx` and `vi/macro-health/page.tsx` use
   `real.readinessPageIntro` instead of `real.intro`, and `SiteLayout.tsx`
   sets `openGraph.locale` to `en_US`.
3. `Footer.tsx` and `CommandPalette.tsx` include `/history` and `/macro-health`
   directly; `Footer.tsx` removes `" /wall"` and maps `/findings` to
   `footer.fdcPill` and `/shop`, `/shop/tools` to `shop.footerPill`.
4. `SampleBanner` and `.contents-pill` render inline in layout flow (below
   header and at the top of `<main>` under 1180 px, respectively) rather than as
   fixed viewport overlays so buttons, cards and sliders at 320 px and 402 px
   are never covered; `html.sheet-open` hides `.back-to-top` cleanly.
5. `author-avatar.jpg` is stored as a 448x448 JPEG (under 65 KB for its 112 px
   slot) instead of 2560x2560 (2.47 MB), and `/data/open-prices.json` uses a
   shared in-memory promise cache (`openPricesClient.ts`) across client
   navigations. The 3.07 MB public snapshot JSON stays whole to avoid changing
   repository data schemas or snapshot hash verification contracts.
6. Scripted browser execution of the three `docs/SHOPPER_PILOT.md` tasks (T1,
   T2, T3) validates UI arithmetic, inputs and states only and is never treated
   as human usability or comprehension evidence.

## Remaining engineering delivery, December 15, 2026

* Work stays in the designated backend clone on main. Shell Git networking cannot resolve github.com, so the six existing upstream commits and final tree were retrieved through the read-only GitHub connector. Original object bytes were reconstructed and accepted only after their Git SHA-1 matched the published hashes. This imports upstream history, without creating a new commit or changing any remote ref.
* The manual live workflow uses the existing Compose override and production Spark job. A tiny fictional USD fixture provides repeatable integration evidence, not measured real-market behavior. Original test fixtures stay unchanged; live copies are explicitly marked synthetic.
* Kafka payload readback plus Spark committed offsets establish delivery. Sink row counts alone cannot prove a duplicate replay drained. Batch equivalence includes observations and complete SCD2 business rows, excluding generated IDs and audit clocks.
* The late fixture arrives after newer events, but its timestamp lies between the first two batches and its package equals the first observation. This preserves the existing SCD2 contract while allowing a fair single-batch comparison.
* Resource cost means validator runner minutes and sampled container CPU/memory lower bounds. Setup time, host overhead, production performance and monetary costs are not measured.
* Source research screens up to six US cases. Repeated official summaries are not independent dated package observations. Zero admissions are preferable to inferred identities, archive dates or prices. The existing fixed illustration mapping also requires a designed asset before admission.
* Status documents point to the live release manifest and Actions. Historical input counts are retained as dated observations, without calling an archived commit or run the latest deployment.
* No human grading, adjudication, timed session or shopper outcome is generated. Forecast and promotion gates remain intact. Local verification stops before commit, push, publication or workflow dispatch.

## December 15, 2026 batch

* Synthetic validation fixtures must use the exact retailer and region required
  by the existing provenance gate. The source fixture remains untouched.
* Spark persists the original raw JSON. The parsed schema and UDF columns are
  inspected separately; no parsed payload substitution is assumed. Actual
  PySpark execution is unavailable without its runtime and compatible Java.
* The locally retained SQLite archive is read only. Its digest
  matches the historical December 2 audit. Counts from newer remote reports are
  not substituted for that archive. Snapshot cadence is not product observation
  cadence, and missing package quantity prevents normalized completion dates.
* Phone length measurements use a 375 by 812 viewport and the same saved public
  snapshot before and after. They include the footer and differ from measurements
  of the live site. Both locales are measured after content is ready.
* Native disclosures preserve mounted form state. The price book starts open;
  secondary tools and lab material start closed below 1024 pixels and open on
  desktop. Existing section hashes open the containing disclosure.
* Missing action release pages block the entire version migration. Credential
  persistence hardening is a separate security fix. Package audit failures are
  reported as blocked, never a clean dependency finding.

* The frozen matching bundle hashes all of spark_jobs.py, including code unrelated
  to feature generation. The batch leaves that file byte-for-byte unchanged and
  verifies the Spark raw-record boundary in the fixture regression instead.
  Changing frozen provenance or disabling its check was rejected.
* The initial Python run used an incomplete environment and then encountered
  Windows temporary-path length failures. The compatible existing Python
  environment and a short explicit pytest base directory resolve these local
  conditions. No test or promotion gate was skipped to obtain a pass.

* Multi-route browser audits retain action traces without repeated DOM snapshots.
  Full snapshots remain enabled for focused feature tests. This reduces diagnostic
  overhead while preserving assertions, timeout budgets and failure screenshots.
* The Method loading header uses the same geometry as its loaded header. A
  controlled data-reveal measurement initially found CLS 0.03448 on EN Method;
  the matching headers produce zero in the repeated EN and VI measurement.

* A saved-price status notice physically overlapped both floating controls at
  768 pixels in EN and VI. Floating controls now hide while a marked notice is
  visible and return after it leaves view. They stay visible over the footer while
  scrolling; bottom page padding keeps every footer link clear at the end.
* The wall ledger starts with 4 series below 1024 pixels and 18 on desktop.

* A local under-load browser run records a JavaScript chunk connection timeout.
  The Python browser runtime defaults to a listen backlog of 5. A controlled
  16-connection burst fails with that capacity and passes with backlog 128.
  The harness uses the bounded larger backlog. No timeout or retry is increased.
  The precise request from the historical networkidle failure remains unknown.
* Floating contents controls appear after their listeners are installed. Desktop
  section rails retain their server-rendered layout. Tests await both required
  data panels and the control readiness attribute before keyboard interaction.

## Human evidence publication and facilitation (2026-12-17)

* Precision uses a separately published aggregate because rebuilding the USDA study requires the archive. A canonical manifest digest binds the score. Publishing replays the completed private sheet against the frozen manifest and checks the whole score, rather than accepting aggregate numbers on trust. A status-only unmeasured artifact prevents a normal missing-file request; physically missing and invalid artifacts also fall back to unmeasured. The original study provenance is unchanged. README markers allow repeatable replacement of only two precision claims.
* The browser checks the frozen manifest digest, study release hash, population and sample counts, and scenario ordering. It displays both unsure treatments and the sampling assumption. Exact interval computation remains with the scorer. No private row, note or stratum verdict count is copied to the published aggregate.
* Browser review exports remain operator-only. A second independent reviewer uses the blind adjudication CSV. Practice fixtures never authorize prospective inference. The latest successful collection artifact must be verified and hash-bound; the old local archive cannot answer the freshness question.
* Five shopper sessions are the protocol target, not a validator minimum. The existing validator accepts zero rows and one session. Missing outcomes remain unmeasured, while missing required metadata or malformed columns fail. No readiness or promotion gate is changed.

## Public repository exposure and study visibility (2026-12-17)

* This repository is public and any signed in GitHub user can download workflow artifacts. The ML readiness workflow therefore uploads neither a blinded reviewer pack nor an evaluator manifest, because the manifest holds the assignment key. A pack for a real review is built locally and its key stays in a private directory.
* The home page states the USDA study answer, its interval, its scope and the precision status directly under the opening story, using the same artifact and the same precision notice as the Findings page.
* The release manifest records the content hash and byte length of the deployed study file and precision file. Both files must ship together or the build fails. A manifest without the research block remains valid so earlier releases verify.

## Statistical chart interpretation (2026-12-17)

* The robustness forest uses the first reported bootstrap interval for each
  stored specification. The leave-one-out rows refer to the minimum and maximum
  reduction share, and the second panel uses the Label Insight estimates attached
  to those same rows, not the extrema of the rise. The chart does not infer a
  market rate or change the precision status.

* The coverage visualization treats readable, empty and unparseable weights as
  record counts; comparable pairs and retained events each have independent scales.
  The two reduction fractions use retained changes and all comparable pairs,
  respectively, rather than unique products.

* Provider panels share a percent scale and a union of observed periods. Suppressed cells and missing provider periods have no plotted estimate; intervals remain exactly as supplied.

* Readiness distribution is a separate aggregate-only artifact. Fixed contiguous gap bins and saturating run bins preserve counts; the 45-day threshold appears on a separate linear days ruler, since the last run bin is open-ended. The count scale is log10(1 + count), including zero. A fractional median between buckets is shown exactly in text without interpolation.

* The catalog CLI refreshes the distribution beside the catalog at exactly the same cutoff, so fresh CI exports do not carry a stale sidecar. Generation checks the readiness counts. Manifest coverage and deployed hash verification still belong to the owner release gate.

## Package size precision grading (2026-12-17)

* The 60 frozen events were graded by the project owner, who reviewed every row against the frozen USDA source. The owner's sheet is the only sheet used for the published figures.
* A second sheet exists but is not an independent review, so no second reviewer and no agreement figure is claimed or published.
* No single written rule for brand label or description differences was fixed beforehand. Such rows were judged case by case and the ambiguous ones are the unsure verdicts.
* Unsure is reported both ways, as wrong and as correct. The interval is the simultaneous exact interval over the 10 strata, which is wide because 60 events are spread thin. The published file holds aggregates only, never rows or notes.
* provenance.precision_status in the study file is owner_graded_sample. The precision file is the source of truth for the figures.

* The home period plot reads pooled_periods.reduction_share_pct, ci_low and ci_high. Missing or invalid intervals have no dot. The three stored periods are not joined, and the provider mix prevents a market trend interpretation.

* The sample design chart is an aggregate of the frozen manifest. Each bar column uses its own observed maximum count as its scale, with zero as the baseline. No row identifiers or verdicts are published. Allocation is not a precision estimate.

* The signed change histogram uses five percentage point bins from negative 25 to positive 25 over the entire frozen primary event population. Bins include their lower endpoint, and the final bin also includes its upper endpoint. Median markers use the stored direction medians with reductions signed negative. No browser cases are used for aggregation.

* The precision interval chart uses the existing measured artifact validator and the number of strata from the committed aggregate sample design. No chart renders when verification is unmeasured, absent or invalid. The percent axis has endpoints at zero and 100 without implying a success threshold.

## Second precision wave design (2026-12-19)

* Use stored primary events rather than reextracting the archive. The first manifest must replay exactly against the retained population, and the local archive hash was independently checked against study provenance.
* Choose the 180 total sample plan using hypothetical precision widths and additional grading workload, allocating solely by lowest sampled population fraction. The second wave uses a separate fixed seed selected from the protocol date.
* The existing exact Bonferroni hypergeometric method remains the scoring method. A synthetic aggregate regression reproduces published rounded numbers without using any private sheet or asserting that the synthetic verdict assignments are the owner's judgments.

## Cross-barcode matrix methods design (2026-12-19)

* Use the five categories in the existing candidate appendix and the same latest readable record, owner/category block, multi-year block, earlier record from 2019 onward, distinct-date and cross-form size rules. Skip whole blocks larger than 40 records as in the appendix, but enumerate all eligible pairs within retained blocks without the title threshold or rank cap. The dropped pair count is the exact number of distinct-date comparisons with eligible earlier dates, not a count of size-eligible pairs because these blocks are not compared.
* Use one document per FDC record ID present in an eligible pair, not one copy per pair or unique text. Keep raw word counts with smooth IDF and L2 normalization, rank 32 capped by the corpus dimensions, and seed 42. These choices precede labels and match the NumPy implementations in matrix_methods.py.
* Pool the first 35 ranked candidates per score using pair ID to break ties, deduplicate, and fill to 150 by uniform sampling without replacement from the rest. Seed 20261219 also shuffles sheet rows. The opaque pair ID binds the sheet to the manifest without exposing origin or rank. The manifest freezes scores and feature inputs alongside immutable evidence so the evaluator does not depend on a later refit. The pooled sample is not a representative probability sample of the full universe.
* Evaluate precision at k for 10, 20 and 35 on the frozen pooled sample, with denominators and sample-relative recall. Every top 35 reference pair is included. Logistic out-of-fold ranks apply only to that pool, not the full candidate universe. Use the same five owner-grouped splits for each unsure interpretation, refusing fitting if any training or validation fold lacks both classes. Standardize on training folds only, and use three similarities, relative size cut, year gap and title length ratio. Use fixed C=1 L2 regularization with no label-based tuning. No model is fitted on actual labels.

## Ingredient agreement check for cross barcode rankings (2026-12-19)

* The rankers read only product descriptions. Ingredient lists from the same archive are a second signal they never see. The rules were fixed before any agreement value was computed: a pair agrees strictly when the two lists are identical after lowercasing, removing the field name and keeping word tokens in order, and loosely when the token sets have Jaccard of at least 0.9. Pairs missing either list are left out and counted.
* Rankings run over every eligible pair with cutoffs 50, 100, 200 and 500, ties broken by pair ID. The comparison line is the share across all comparable pairs. The number of distinct brand owners in each top list is reported because one owner can fill a list with near duplicates.
* Agreement is a consistency check, not precision. Descriptions and ingredients are related by nature, the same recipe can cover different variants, and recipes can change between records. Only human labels can measure how often a candidate is the same product.

## Combined precision publication (2026-12-22)

* The owner graded the 120 second wave events. The grading file came in a different column layout from the offline page export, so verdicts and reasons were mapped by event ID onto the frozen blank sheet columns before scoring. Immutable columns come from the frozen sheet.
* The second wave was judged mostly from recorded names and weights. The owner's file marks the USDA record page as opened for 13 of 120 events, unlike the first wave where every row was checked against the source.
* Unsure verdicts differ sharply between waves (20 of 60 against 3 of 120). No adjustment is made, and both counts are published beside the combined figures.
* The grading sheet carried only the newer record's brand. Eight second wave events whose brand owner or name differs were graded again after the results were seen, on a page showing both brands. The original sheet is kept, the later verdicts are applied by the release gate, and the published file states how many were regraded and how many changed.
* The combined figures go in their own file. The first wave file stays as published, and the web shows the combined file only when it validates, falling back to the first wave.

## One-person project scope (2026-12-22)

* The owner cannot recruit other participants, so completion is measured over work one person can carry out and verify.
* Prospective matching evaluation, the shopper pilot and real forecasting move to future research. Their tools, gates and NO GO or shadow_only states are unchanged, and no result is claimed for them.
* Precision error analysis, streaming load measurement and a one-page case study join the current scope. A higher completion figure under this scope partly reflects a smaller denominator.


## Republished row recount (2026-12-30)

* Retain the existing study parser and dated revision rule. For the post hoc all row comparison, use the historical ordering by modified date, available date, publication date and record ID. The scoped comparison does not alter the published extraction.
* Classify collapsed readable records relative to the retained row, using the same two percent tolerance and no upper change ceiling. The artifact contains aggregates only and checks the published one revision totals before writing.
## Dominick's study (2026-12-30)

* A downsize pair needs the same maker digits, the same first 14 letters of the description, a later start and end, and a 2 to 25 percent lighter package. The data set's item code is not used, because it links some unrelated products.
* The price for downsizes is the median regular price. The price for forecasting is the median price including sales, since a sale ending is a price change a shopper sees.
* A change is a difference above 1 percent over two weeks. Useful means a Brier skill of at least 5 percent over the best simple rule on the test weeks.
* The repository holds aggregates and a few weekly price series with acknowledgement. The terms allow academic research and say nothing about redistribution.
