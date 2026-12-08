# Practical shopping application proposal

## Product outcome

A shopper can compare recorded old and new prices, inspect their source dates,
and compare actual package offers using explicit quantities. The next product
increment connects learned product matching, reviewed quantity evidence and
constant-quantity basket decisions. These are planned capabilities, not a claim
that a real-data model is currently deployed. Forecasting retains its own gate.

The EN/VI overview, /wall ledger, /history inspector and /macro-health readiness
page consume real histories from the public export. Overview keeps the original
noodle story and its interactive timeline, followed by a real-product loupe shelf.
The /shop workspace provides the bounded observation browser and manual package
arithmetic. Fictional product examples live under /examples with explicit sample labels. Real routes do not substitute
fictional prices when their dataset is missing or has no search match.

The owner prioritized real historical comparisons across the primary routes,
deployed at `fc41e65`. Baseline `40dd1d0` includes the browser-only Personal
Price Book (`sd-price-book-v1`) on `/shop` and `/vi/shop`. This batch extends
that same price book with personal purchase history and price/contents
decomposition (shelf price, total normalized contents including pack counts, and
unit cost) using strict identity grouping (nonempty barcode with leading zeros
preserved, nonempty store, currency and compatible unit dimension), while
keeping user entries strictly separate from verified public data and ML training
rows. The complete
[real-data roadmap](REAL_DATA_ROADMAP.md) tracks collection, streaming,
quantity evidence, ML, calibration and explanations without treating synthetic
execution as a real production connection.

## Verified starting point

The following counts are a historical local audit, not a current coverage promise.
Use the dated feasibility report and the published manifest for their respective
source versions. Current scope and future task gates are in REAL_DATA_ROADMAP.md.

The local Open Prices archive holds 352622 price records, 153185 product records
and 8092 locations. A read-only audit finds names for 338255 price rows, 48804 US
price rows and a latest observation date of December 2, 2026. These are historical
reported observations, not current nationwide store coverage. France supplies
224990 rows. Currency, country and observation date must be visible.

There are 341800 package-basis records, 7931 explicit per-kilogram records, 2890
per-unit records and one per-liter record. A current product quantity is not
evidence for an older price. Automatic normalization uses only explicit price
bases. Imported package prices require a quantity entered and confirmed by the
shopper before unit comparison. Prices are never converted between currencies.

## First vertical slice

| Component | Behavior and acceptance |
| --- | --- |
| Read-only exporter | Uses the existing SQLite archive and silver quality rules. Excludes invalid, duplicate and future observations. Publishes only product labels, public store labels, country, price, date, currency and provenance. No contributors, proof images, credentials or raw database file. |
| Bounded real snapshot | Selects recent named product observations with explicit total and per-country caps. Exports coverage and selection criteria. Search results explicitly cover this published subset, not the complete source catalog. |
| Real-price browser | Searches names, brands and barcodes. Filters by country, currency and recency. Shows recorded dates, reported price basis, store and attribution. Empty and unavailable states offer manual comparison. |
| Real history inspector | Groups by barcode, store, currency and reported price basis. Excludes conflicting same-day prices. Shows selected old/new dates, price change, observed dots, source IDs and a labeled annual purchase scenario. |
| Real detective shelf | Keeps the draggable original loupe on Overview with six distinct real products, original schematic illustrations, raw catalog quantity labels and dated old/new prices. Does not fabricate a package reduction from a price change. |
| Real readiness | Applies the existing full-archive feasibility audit and publishes its counts and gate reasons. No fictional model-performance figures replace unavailable real results. |
| Package comparison | Accepts two prices, package quantities, units and pack counts. Compares compatible mass, volume or item-count bases. Rejects incompatible dimensions and currencies. Shows unit prices and relative savings. |
| Imported comparison | Explicit kg, liter and unit observations carry their recorded basis. Package observations require user-entered quantity. Imported source and date remain attached to the comparison slot. |
| Language and layout | English and Vietnamese share the existing theme and locally bundled fonts. Narrow screens stack cards and form fields. Forms have labels and validation messages. |
| Data honesty | The workspace has a persistent real-observation notice instead of the fictional sample banner. Manual entries are identified as user input. No forecast, shrinkage accusation or current-price claim is inferred. |

A release check must verify conversion math, multipacks, currency and dimension
rejection, same-day timestamps, selection limits, quality exclusions, read-only
source behavior, dictionary parity, source attribution, normal and static builds.
Visual and keyboard checks at 360, 402 and 1280 px remain separate observed checks.

## Hosting choice for the first slice

The first local export contains 5000 observations from 119 countries, including
100 US observations, and occupies 2229255 UTF-8 bytes. It selects from 321170
eligible named observations. All selected rows are package-basis observations;
the comparison quantity stays empty until the shopper enters it. Selected dates
span February 18, 2024 through December 2, 2026. Recency filters and recorded dates
are essential because country-balanced selection includes sparse older coverage.

Retain Next.js and the current static hosting. Generate an ignored JSON snapshot
into the web public data directory from the existing licensed local archive.
The web fetches this versioned document and works without a public database URL or
a new API service. Generated data must be included in the web build output, not
committed as application source. The publish_web.yml workflow derives this file
from the newest successful main collection artifact and deploys the verified static
output through GitHub Pages. Owner activation is required before this path runs.

The existing Neon bronze archive and daily ingestion remain the durable collection
path. The local SQLite file is the current export input, not a second production
database. Snapshot refresh records its source collection run in the publication
summary and manifest. The publication job runs after successful default-branch
collection, on relevant source pushes, or on manual dispatch (active on Pages
since `fc41e65` run `47567194942`). Missing or expired collection state, empty
data, substituted output or a missing shopping route blocks deployment.
Activation and release verification are described in the collection guide.
A frozen snapshot is never labeled live.

## Product intelligence and economic decision contract

The main journey is Overview story and loupe, evidence inspection, then a supported
shopping decision. A curator uses the planned matching queue behind this journey
to find comparable versions and approve source evidence. The shopper sees reviewed
facts and basket effects, with uncertainty and missing data kept visible.

The first learned model ranks comparable product candidates. It must beat a
rules/search baseline on held-out real families and reviewer effort before release.
It does not approve a successor relationship, generate missing historical sizes,
or turn a same-brand/different-flavor pair into an equivalent product. Calibration,
abstention, hard negatives and split integrity are part of the deliverable. See M1
and M2 in REAL_DATA_ROADMAP.md for data acquisition, labels and acceptance criteria.

### Constant-quantity basket

For comparable item i and selected period t, define:

* p_it: quoted total price for the recorded offer, in one currency.
* Q_it: normalized total contents of that offer, including its constituent packs.
* n_i: explicitly chosen number of reference offers in the basket.

The existing price-book field `packs` contributes to Q_it. It is not purchase
frequency or the number of offers bought per month. Keep any basket weights in a
separate explicit configuration and preserve storage v1 compatibility. If n_i is
not entered, a default of one reference offer per selected item is a labeled
scenario, not an estimate of household consumption.

For matched items, compute:

```text
B0 = sum(n_i * p_i0)
r_i = Q_i0 / Q_i1
B1 = sum(n_i * p_i1 * r_i)
basket_change_pct = (B1 / B0 - 1) * 100
price_contribution_i = n_i * (p_i1 - p_i0) * (1 + r_i) / 2
size_contribution_i = n_i * (p_i0 + p_i1) * (r_i - 1) / 2
sum(price_contribution_i + size_contribution_i) = B1 - B0
```

This symmetric two-factor Shapley decomposition averages the two orders of price
and size changes. Contributions are currency amounts; percentage-point contributions
divide by the same B0. Upsizing or price reductions may contribute negatively.
This is accounting, distinct from TreeSHAP or a causal explanation of inflation.

Use declared comparison periods and actual dated observations, with an explicit
staleness policy. Default to fixed identity, variant, store and currency. Report
excluded/conflicting items, their dates and coverage of the reference expenditure.
A partially matched basket must be labeled as that subset; do not change basket
membership silently or claim a population CPI, household cost of living or Fisher
index without its required quantities and weights. Formulation differences need
review rather than automatic equal-quality assumptions.

B1 is a same-contents analytical cost, which can involve fractional offers. An
optional whole-package optimizer is a separate decision layer with explicit
alternatives, required amounts, leftovers, store/travel constraints and feasibility.
Its results must use supported dated offers, not invented current stock or prices.

Acceptance includes independent arithmetic and reversal/edge cases appropriate
to this defined method, mixed units and multipacks, exact contribution totals,
rejected currency mixing, missing-period coverage and EN/VI behavior at 320 px.
Do not add a confidence interval to deterministic user-entered arithmetic. Any
uncertainty analysis must name its uncertain inputs and estimation assumptions.

## Subsequent increments for review

| Increment | Deliverable | Gate |
| --- | --- | --- |
| Personal price book and history | Implemented on `/shop` and `/vi/shop` (`sd-price-book-v1`, no migration): save/edit/delete purchases with confirmation, schema v1 JSON export/import/dedup, corruption recovery, and personal purchase history decomposing shelf-price, total-contents and unit-cost changes across ordered dated entries while exposing same-day conflicts and missing identity. | Independent arithmetic and grouping unit tests added (`tests/web_purchase_history.test.mjs`) alongside repository-owned Playwright browser acceptance (`e2e/`). No account or server writes; remote deployment remains separate. |
| Complete catalog access | Read-only paginated search and product history backed by approved silver storage. Keep the snapshot contract for static hosting. | Choose and approve public API hosting, cost and refresh guarantees. Never expose Neon credentials. |
| Price history evidence | Compare observations within one product, store, currency and verified basis. Display gaps and conflicting reports. | Preserve source evidence. No interpolation presented as observed data. |
| Constant-quantity basket | Implemented on `/shop` and `/vi/shop` (`sd-basket-config-v1`, separate from `sd-price-book-v1`): applies the exact accounting identity, symmetric Shapley price/size decomposition, explicit periods, reference weights `n_i`, exclusion reasons, and coverage summary. | Deterministic arithmetic/golden tests (`tests/web_basket.test.mjs`) and Playwright EN/VI + 320 px mobile browser checks pass. |
| Whole-package checkout planner | Implemented on `/shop` and `/vi/shop` (`apps/web/src/lib/checkoutOptimizer.ts`, `CheckoutPlanner.tsx`): exact BigInt/rational integer optimization over dated eligible offers with `maxAgeDays`, optional `maxStores`, separate subjective store trip costs, explicit stock caps, fractional B1 vs single-offer baseline comparisons, and bounded search cancellation. | Verified against an independent exhaustive oracle across randomized instances, greedy/granularity traps, and Playwright EN/VI + 320 px checks. Does not guarantee live stock or prices. |
| Learned product matching and review | Bounded M1/M2 pilot (`services/ml/matching/`) with pure-Python frozen logistic bundle (`model_bundle.py`, `frozen_scoring.py`, `pilot_logreg_bundle.v1.json`), immutable captures (`captures.py`), bounded queue builder (`queue_builder.py`), append-only review contract (`review_events.py`, `matchingReview.ts`), local `ReviewWorkbench.tsx` (`sd-matching-review-v1`), blinded two-arm study (`review_study.py`, `review_study_metrics.py`, `reviewStudy.ts`, `BlindReviewStudy.tsx` under `sd-matching-blind-study-v1`), and v2 prospective manifest/runner (`prospective_eval.py`) integrated on `/macro-health`. | Held-out pilot logistic AP `0.9587` vs baseline `0.8512` (offline HistGBDT AP `0.9690` distinct). Static publication stages and verifies a 48-pair uncalibrated queue into `out/matching-queue.json` while tracked `public/matching-queue.json` stays `unavailable`. Prospective evaluation and blind study inference stay `blocked` / non-inferential without post-cutoff independent adjudications, and `promotion_gate_status` stays `shadow_only`. Zero auto-promoted successors. |
| Statistical investigation | Prioritize observed price shifts for review using an eligible cohort and a tested baseline. | Measure false alerts, missed reviewed events and delay; preserve time gaps and promotion context; do not label anomalies as deception. |
| Real forecasting | Continue one model family: quantile LightGBM with CQR and TreeSHAP. Evaluate against last-value and simple seasonal baselines. | Adequate point-in-time data, temporal evaluation and baseline outperformance. Current real-data gate is NO GO. |
| Accounts and notifications | Optional cross-device sync and user-requested price notifications. | Explicit hosting, security, email and write-budget approval. |

## ML boundary

The bounded M1/M2 `US:en:beverages` product-matching experiment runs separately under
`services/ml/matching/` with `gate_status = shadow_only` (prospective post-cutoff
independent adjudications and timed review effort still pending). Meanwhile, `services/ml/readiness.py`
continues to evaluate the dense 14-day normalized-price forecast, and its `NO GO`
remains unchanged. Passing linkage metrics on product similarity never unlock
14-day forecasting or manufacture missing historical package quantities.

The verified synthetic forecasting run has coverage 79.37 percent on 252 rows
but higher pinball loss than the last-value baseline. It establishes pipeline
execution, not a reason to give shoppers a Buy or Wait recommendation.
Historical forecast artifacts retain their expiry. Both `/shop` and `/macro-health`
separate factual arithmetic, experimental matching triage (`#matching-queue-lab`),
and the gated 14-day forecast status honestly.

## Decisions not included

No receipt OCR, camera scanner, automatic currency conversion, retailer scraping,
new paid service, production database migration or automatic ML deployment is
part of the first slice. These require separate evidence and scope decisions.
No real company is labeled deceptive from a price observation or metadata edit.
