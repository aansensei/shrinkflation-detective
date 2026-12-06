# Real data implementation roadmap

## Product direction

Primary pages use recorded observations. A price comparison keeps barcode, store,
currency and reported price basis fixed, exposes dates and report identifiers,
and excludes ambiguous dates. Package shrinkage and forecasts require additional
evidence beyond an observed shelf-price difference.

Release `fc41e65` (Pages run `47567194942`, triggered by scheduled collection
`47567065332` on December 5, 2026) connects the overview, price-change ledger,
history inspector, readiness page, and shopping workspace to the public export,
alongside the opening noodle story and draggable loupe shelf of six
source-reviewed historical shrink cases. Release `366b9f7` (CI `47610915052`, Pages `47610915105`, verified public
manifest) deployed the browser-local Personal Price Book, personal purchase
history (`#price-book-history`), read-only readiness assessment, repository-owned
Playwright browser acceptance (`e2e/`), and CI recovery gates. This uncommitted
batch adds the single canonical historical quantity-evidence contract
(`apps/web/src/data/quantity_evidence.v1.json`, `docs/QUANTITY_EVIDENCE_CONTRACT.md`),
read-only Python/TypeScript validation and conservative history matching,
publication manifest binding for `quantity-evidence.json`, and stronger browser
drag/touch/SVG-geometry regression checks.

## Phase status and remaining gates

| Roadmap area | Implemented behavior | Remaining work or evidence |
| --- | --- | --- |
| Licensed collection and bronze archive | Daily Open Prices exports, changed-record archive, retryable outbox and verified database delivery. State and analytical artifacts support recovery. | Observe continuing scheduled runs and storage use. Retention pruning remains governed by ADR 005. |
| Silver quality and unit normalization | Reject invalid, future and duplicate observations. Normalize only explicit kg, liter and item price bases. Preserve source availability clocks. | Independently dated package-size evidence remains unavailable for ordinary package-price histories. |
| Old and new price comparison | Same-barcode, same-store, same-currency, same-basis histories. Conflicting same-day prices are excluded. Identical reports collapse deterministically. | Full catalog access beyond bounded static publication requires an approved public API host and refresh guarantees. |
| Primary web routes | Overview, ledger, history and readiness use real export data. Inspector exposes chosen dates, point-only chart, source IDs, promotion reports and an explicit annual spending scenario. EN and VI share the same dataset. | `fc41e65` deployed on Pages (`47567194942`). Local post-`fc41e65` responsive, bottom-nav, and arrow-clearance fixes verified across 320 to 1440 px in Chromium; pending commit/deploy. |
| Opening story and detective shelf | The noodle story and timeline stay on Overview. The glass loupe scans six source-reviewed historical reductions in g, ml and item counts. Ounce handling remains covered by regression tests. Original SVG drawings reveal quantity loss and link evidence. Every featured case has a source price pair and quantity pair. Cards display price, quantity and normalized unit price; the panel separates all three percentage changes. See VERIFIED_SHRINK_CASES.md. These cases are separate from collected Open Prices histories. | Deployed in `fc41e65`; local pointer, touch, keyboard, resize, and arithmetic checks pass across EN and VI. No remote image request is needed for the shelf. |
| Package size and SCD2 | Versioned-size interfaces, unit rules and baseline detector exist. Original labels such as oz, fl oz, g, ml and counts remain available. Regression tests cover unchanged shelf price with 10 oz reduced to 8.5 oz and a 17.65 percent unit-cost increase. | Connect independently dated real quantities before flagging shrinkage or computing a real SFI. Current metadata cannot establish old package contents. |
| Temporal features and baseline evaluation | Feature, feasibility, purge and baseline implementations plus bounded read-only `services/ml/readiness.py` CLI and `ml_readiness.yml` workflow exist with tests. | Current normalized-price model gate remains NO GO (0 complete 45-day windows, 0 130-day runs). Obtain sufficient observed daily windows and establish historical revision availability. Do not fill gaps merely to pass screening. |
| Quantile LightGBM | Native synthetic execution has been measured. It remains research evidence rather than a production recommendation. | Train and evaluate on eligible real histories, with calibration and holdout separation, then beat the stronger baseline. |
| CQR and TreeSHAP | Calibration and explanation code and typed artifact contracts exist. | Produce valid real-data intervals and explanations for a model that passes the prior gates. No invented Buy/Wait, P10/P50/P90 or attribution values appear on the real routes. |
| Streaming infrastructure | Kafka, Spark, Cassandra and Redis implementations and operational contracts remain available. | Verify the actual live stack separately. Static publication currently uses the licensed bulk collection archive. |
| MLOps monitoring | Typed expiry, Wilson coverage and drift contracts distinguish missing evidence from zero. | Real coverage and drift measurements require an approved deployed real-data model and observed outcomes. |
| Personal price book and purchase history | Local-only `#price-book` and `#price-book-history` on `/shop` and `/vi/shop` (`sd-price-book-v1`, v1 compatible) with CRUD, JSON export/import/dedup, corruption recovery, strict-identity grouping, same-day conflict preservation, and unrounded price/contents/unit-cost decomposition. | User entries stay strictly separate from verified public data and ML training. Browser acceptance is repository-owned under `e2e/` (opt-in CI workflow). General historical package quantities, live streaming evidence, and real-data ML eligibility remain separate work outside this batch. |
| Canonical historical quantity evidence | Single canonical JSON registry (`apps/web/src/data/quantity_evidence.v1.json`) consumed by Python (`services/ingestion/quantity_evidence.py`) and TypeScript (`apps/web/src/lib/quantityEvidence.ts`), separating shelf comparison eligibility from exact dated observation joins and binding `quantity-evidence.json` in `release-manifest.json`. | All six real UK cases remain shelf-ready and explicitly blocked from automatic Open Prices history joins (0 real matches; missing confirmed barcodes/exact purchase dates). Broad historical package quantities, live streaming stack, and real-data ML eligibility remain separate work outside this batch. |
| Browser acceptance and CI/CD gates | Repository-owned Playwright static-export acceptance (`e2e/`), ephemeral localhost server, opt-in `browser_acceptance.yml`, pure CI/CD recovery gate helpers (`workflow_gates.py`, `verify_release_manifest_file`), and strengthened pointer/touch/SVG-geometry checks. | Baseline `366b9f7` passed 15 local browser checks and remote CI/Pages (`47610915052` / `47610915105`). New drag/touch/geometry checks and quantity-evidence publication steps await integration verification in Node 22 + Python 3.11 + Chromium. |

## Publication acceptance

The public JSON contains the existing bounded observation browser, a country-balanced
selection of at most 200 comparable histories, up to 20 histories per country and
up to 60 dates per history. Caps and excluded conflicts are visible. Longer series
retain their first and newest points. No missing date is interpolated.

The publisher must include nonempty observations and comparable histories, exact
exported JSON bytes and every real EN/VI route. Automated checks cover grouping,
conflicts, evidence identity, limits, arithmetic, schema validation and route
presence. The examples section retains fictional illustrations with persistent
sample labels. These are not used as missing real-data fallbacks.

Follow [the product plan](PRODUCT_PLAN.md), [forecast feasibility](FORECAST_FEASIBILITY.md)
and [collection operations](OPEN_DATA_COLLECTION.md) when completing the remaining
phases. A working synthetic component is not marked as connected to real data until
that connection and its required evidence are verified.
