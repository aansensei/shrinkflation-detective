# Shrinkflation Detective

## The observation

A bowl of crispy stir-fried noodles in Ho Chi Minh City used to cost 55,000 VND
and came loaded with shrimp and squid. Today, the same bowl costs 70,000 VND,
and the seafood has noticeably thinned out. The nominal price increased
27 percent, while the real price per unit increased even more because the
portion shrank at the same time.

That everyday observation inspired this project. A price tag tells only part of
the story when the amount of food or the size of a package changes too. The
question is how much more someone pays for the same quantity.

## Package sizes in United States food records

In USDA FoodData Central Branded Foods (release 2026-10-29, CC0), among records
whose declared net contents changed by 2 to 25 percent under the same barcode,
468 got smaller and 251 got larger: 65.09 percent reductions (brand clustered 95
percent interval 58.91 to 71.48), with a median cut of 9.20 percent. Changes are
rare, about 3 reductions per 1,000 record updates at the 2022 to 2023 peak.

Inside one data provider (Label Insight) the reduction share rose from 50.00
percent in 2021 to 69.55 percent in 2022 to 2023. The other provider does not
show the same pattern, so this is not a statement about the whole market. These
are record changes rather than shelf observations. Post hoc checks retain the
reduction majority, but the Label Insight increase has an interval containing zero
when the ten largest owners are removed or owners receive equal weight. Event precision is not yet
measured, and no price or inflation effect is computed.

Read the [findings](docs/PACKAGE_SIZE_FINDINGS.md) and the
[method with its deviation log](docs/PACKAGE_SIZE_METHOD.md). To rebuild from
the downloaded archive:

```
python -m services.package_sizes.study --zip <path to the FoodData Central zip> --verification-csv handoff/focus/sample_rebuild.csv
```

## The wider project

A retail price integrity engine that compares package sizes and prices per unit.
The project combines store-aware collection, traceable raw observations, package
history and a local streaming stack. Forecasting has fixture tests and a native
synthetic evaluation. Forecasting remains undeployed. Product matching has a
frozen real-data pilot and a published review queue, with its promotion gate
remaining `shadow_only` until independent prospective evaluation is complete.

The [decision roadmap](docs/REAL_DATA_ROADMAP.md) makes learned product-version
matching the first real-data ML workstream: rank evidence candidates, review
their identity and quantities, then explain constant-quantity basket costs.
Forecasting, statistical investigation and streaming retain separate data,
evaluation and operational gates. The pilot does not authorize automatic
successor links or forecast-based purchase recommendations.

The [website](https://aansensei.dev/shrinkflation-detective/) publishes real Open
Prices observations and manual package comparison. Main `fc41e65` deployed the
opening noodle story, timeline, and magnifying-glass shelf of six source-reviewed
historical shrink cases alongside the change ledger, history inspector, and
readiness page (scheduled collection run `47567065332` and Pages deployment run
`47567194942` on December 5, 2026). Fictional examples remain labeled under
`/examples`. Package loss includes oz, fl oz, grams, millilitres and item counts;
unchanged shelf prices can still mean higher unit prices after a size reduction.
Main `366b9f7` deployed the Personal Price Book, personal purchase history
(`#price-book-history`), read-only ML readiness (`services/ml/readiness.py`),
repository-owned Playwright browser acceptance (`e2e/`), and CI recovery gates
(CI run `47610915052`, Pages run `47610915105`, verified public release manifest
on `aansensei.dev/shrinkflation-detective/data/release-manifest.json`, and 15
passing local browser acceptance tests). Source `0e48b7f` adds the
single canonical historical quantity-evidence contract
(`apps/web/src/data/quantity_evidence.v1.json`,
`services/ingestion/quantity_evidence.py`, `apps/web/src/lib/quantityEvidence.ts`,
and `docs/QUANTITY_EVIDENCE_CONTRACT.md`), conservative public history matching,
publication artifact verification, and stronger pointer/touch/geometry browser
checks, verified with 17 local browser cases. This source reference does not
assert a new remote deployment.

## Current status

| Area | Implementation | Verification |
| --- | --- | --- |
| Phase 0: daily collection | Global Open Prices exports, analytical changes, retryable Neon bronze delivery, a daily Actions workflow, and bounded matching cohort capture (`captures.py`) | Scheduled collection run `47699540465` on December 6, 2026 (`f6cd086`) completed with verified state artifact `open-prices-state` (`16008945383`). |
| Phase 1: synthetic data | Seeded fictional observations, event ground truth, source payloads and baseline diagnostics | Repeatability, event visibility and size parsing tests pass |
| Phase 2: streaming | Kafka to Spark, locked Postgres SCD2, Cassandra observations, Redis features, Count-Min Sketch and MinHash/LSH candidates | Available unit tests pass; real datasketch tests and the live stack remain pending |
| Baseline and normalization | Package-size normalization, consecutive-snapshot shrink detection and monthly SFI logic | Covered by unit tests, including negative, zero, non-finite, and unrounded division guards |
| Macro bridge | Point-in-time interfaces and existing adapters | Existing leakage checks are retained |
| API and web | Typed forecast and model health endpoints with readiness reasons. The package size study (`/`), its method and limits (`/method`), two package comparison (`/shop`), further shopping tools (`/shop/tools`), public history (`/history`, legacy `/wall`), and an unlisted lab (`/lab`) have distinct roles; `/examples` and `/play` preserve labeled specimens. | Covered by the local verification below. |
| Practical shopping workspace | EN/VI real-price search, two-package comparison, bounded Open Prices snapshot export, Personal Price Book (`sd-price-book-v1`), personal purchase history, Constant-Quantity Basket accounting with symmetric Shapley price/size decomposition (`sd-basket-config-v1`), and exact whole-package checkout planner (`checkoutOptimizer.ts`, `CheckoutPlanner.tsx`). | Covered by Node unit and exhaustive oracle tests (`web_basket`, `web_checkout_optimizer`), TypeScript check (`--incremental false`), `web_publication` verification, and Playwright browser checks on `/shop/` and `/vi/shop/`. |
| Product matching pilot (M1/M2) | Read-only US beverages cohort (`captures.py`), 264 single-pass source-metadata labels, family-disjoint splits, rules baseline, offline HistGBDT challenger (`experiment.py`), pure-Python frozen logistic bundle (`model_bundle.py`, `frozen_scoring.py`, `pilot_logreg_bundle.v1.json`), bounded queue builder (`queue_builder.py`), append-only review workbench (`ReviewWorkbench.tsx`, `review_events.py`), blinded two-arm review study (`review_study.py`, `review_study_metrics.py`, `reviewStudy.ts`, `BlindReviewStudy.tsx`), and v2 prospective runner (`prospective_eval.py`). | Inspected pilot logistic AP `0.9587` vs baseline `0.8512` (offline HistGBDT challenger AP `0.9690`); sklearn parity verified within `2.220e-16`. Shadow only (`promotion_gate_status = shadow_only`); `prospective_eval.py` and `analyze_blind_review_study` remain blocked/non-inferential without executed blind review sessions and independent adjudications. Tracked `apps/web/public/matching-queue.json` stays `unavailable` while `publish_web.yml` stages and verifies a bounded 48-pair queue into `out/matching-queue.json`. No confirmed-successor promotion. |
| Silver data and readiness | Read-only quality-flagged observations from the local Open Prices state, plus `python -m services.ml.readiness` (`scripts/assess_readiness.py`) | NO GO: 261,540 series, 331,935 eligible rows, 0 complete 45-day windows, 0 130-day runs (recomputed December 6, 2026 UTC) |
| Forecasting core | Point-in-time features, expanding window validation, split conformal calibration, attribution grouping, price guidance, a hash chained ledger and Wilson monitoring | Fixture tests and native synthetic evaluation pass; no real-data model exists |
| Native synthetic evaluation | LightGBM, Optuna, TreeSHAP, Evidently and local MLflow on fictional data | Measured coverage 79.37 percent on 252 rows; last-value baseline coverage 82.14 percent and lower pinball loss. See the model card. Historical artifacts are expired, not live forecasts. |

Released source `81e3df9` (December 13, 2026 UTC): verified on GitHub across
[collection](https://github.com/aansensei/shrinkflation-detective/actions/runs/49063563039),
[CI](https://github.com/aansensei/shrinkflation-detective/actions/runs/49063564203)
(608 Python tests passed with 5 optional-dependency skips, 117 Node web tests,
static Pages build across 18 EN/VI routes, Ruff, Mypy and emoji policy),
[ML Readiness Assessment](https://github.com/aansensei/shrinkflation-detective/actions/runs/49063692146)
(`NO GO` forecast audit, `prepared` prospective matching pack and `unchanged`
candidate diagnostic report with `promotion_allowed: false`),
[Pages publication](https://github.com/aansensei/shrinkflation-detective/actions/runs/49063692157),
[Live Website Health](https://github.com/aansensei/shrinkflation-detective/actions/runs/49063892028)
(4 browser contexts passed) and
[Browser Acceptance](https://github.com/aansensei/shrinkflation-detective/actions/runs/49063564184)
(99 passed). Optional dependency and live database checks remain separate from
the default CI job.

The follow-up verification batch adds fictional-data Linux regression checks for
the real Logistic Regression candidate trainer and cache reuse in a
path-filtered workflow (`candidate_training.yml`), which awaits release on main.
See [next delivery steps](docs/NEXT_STEPS.md) and
[routine automation](docs/AUTOMATION.md). The package-size sample still needs
the owner's manual grading, and prospective matching still needs human reviews
and independent adjudication.

GitHub Actions uses Python 3.11 and performs a release build before deployment.
Docker, Spark, real Cassandra and Redis writes and the end-to-end streaming
smoke check remain separate unverified checks.

## Python setup and checks

Use Python 3.11 for the full local stack. From the repository root:

```bash
python -m venv .venv
```

Activate the environment with `.venv/Scripts/Activate.ps1` in PowerShell, or
`source .venv/bin/activate` in Bash. Then install the unit-test dependencies:

```bash
python -m pip install -e ".[api,ingestion,dev]"
python -m pip install -r services/streaming/requirements-test.txt
python -m ruff check services tests scripts/generate_synthetic.py scripts/smoke_phase2.py
python -m mypy services
python -m pytest -q -rs --basetemp .pytest_cache/checks_tmp
```

Unit tests do not require Docker. Install requirements-test.txt to execute the
real MinHash tests. The optional integration test runs only when DATABASE_URL is
set and uses a rolled-back private schema. Python CLIs read environment variables;
they do not automatically load a local .env file.

## Enable daily collection on GitHub

The workflow is [.github/workflows/daily_crawl.yml](.github/workflows/daily_crawl.yml).
It schedules a run every day at **12:23 UTC**, supports manual workflow_dispatch,
serializes runs and has a 25-minute timeout. Scheduled runs require the workflow
on the repository's default branch. GitHub can delay scheduled jobs.

The ETL collects the publisher's complete Open Prices exports, projects
analytical fields, tracks changed records and archives compressed batches in
Neon. Records retain source, license, timestamps and content hashes. No data
commits are needed. Collection and retry state survive failed database writes.

Verified manual GitHub run on December 3, 2026 (UTC): all 516 batches containing
513,899 analytical records were committed and matched by database read-back. No
batch was missing, mismatched or pending. Scheduled collection was subsequently
observed on main (`47567065332` on December 5, 2026 UTC, triggering Pages deploy
`47567194942`).

The manual recovery run on December 3 at 16:40 UTC also succeeded with zero
changed records, zero queued or pending batches and 516 of 516 batches verified.
See [the recovery run](https://github.com/aansensei/shrinkflation-detective/actions/runs/47153415385).
This confirms manual collection only; a scheduled event remains unverified.

1. Configure DATABASE_URL in the existing local .env file. The legacy NEON_DB_URL
   name is also accepted locally. Do not put credentials into Git.
2. Send an existing local collection with `./scripts/deliver_open_prices.ps1`.
   This prepares only the additive bronze tables and verifies archived batches.
3. Publish the reviewed collector branch, then configure the repository secret
   and dispatch a manual test:

```powershell
.venv/Scripts/python.exe scripts/configure_daily_collection.py --ref BRANCH_NAME --with-database
```

4. Review the manual run in [Actions](https://github.com/aansensei/shrinkflation-detective/actions).
   Merge the reviewed workflow into the default branch to enable scheduled runs.
   Publishing, merging and secret setup are separate from local collection.
5. Inspect the report and latest database run:

```sql
SELECT started_at, finished_at, status, products_fetched,
       batches_succeeded, batches_failed, payloads_inserted
FROM bronze_crawl_runs
ORDER BY started_at DESC
LIMIT 10;
```

The daily job uses read-only repository permissions. A green run requires
database delivery and read-back verification. Missing or unreachable Neon causes
a failed run while retaining state for retries. State artifacts last seven days;
analytical changes, CSV and reports have a 90-day retention setting. The separate
weekly Kroger workflow remains gated by ENABLE_WEEKLY_CRAWL; keep it disabled.
A local .env file does not configure GitHub secrets.

See [open data collection](docs/OPEN_DATA_COLLECTION.md) for source attribution,
recovery and quantity-history limits. These raw analytical records are stored in
bronze_raw_payloads. They do not populate the legacy product/snapshot tables or
prove historical package shrinkage.

Official GitHub references: [scheduled events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
and [Actions secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).

## Synthetic data

```bash
python scripts/generate_synthetic.py --seed 42 --num-skus 100 --days 90
python scripts/generate_synthetic.py --seed 42 --num-skus 100 --days 90 --plain-shrinks
```

Outputs are written under data/synthetic and ignored by Git. Each run writes
observations, ground truth, source payloads and a manifest with the effective
configuration and diagnostics. Brands, prices and retailer identifiers are
fictional. Generated rows carry is_synthetic true and region synthetic.

The 150-SKU plain-shrink acceptance simulation detected 150 of 150 injected
shrinks. A separate promotion stress simulation detected 86 of 100; the 14 misses
have effective price reductions outside the baseline's one-percent tolerance.
These are simulation diagnostics, not real retailer or deployed-model metrics.
Never mix synthetic rows into real SFI, leaderboards, forecasts or performance
claims. The [synthetic data policy](docs/OPERATIONS.md#synthetic-data-policy)
defines the event rates, magnitude fields and output evidence.

## Forecast readiness and synthetic evaluation

```bash
python -m services.ml.readiness
python -m services.ml.forecast_feasibility
python -m scripts.generate_synthetic --seed 240 --num-skus 30 --days 240
```

The first command (`scripts/assess_readiness.py`) runs a bounded read-only
readiness audit against the local Open Prices SQLite state using base
dependencies only, writes `readiness.json` and `readiness.md` under ignored
`data/open_prices/silver/`, exits 0 for valid `NO GO` / `not_ready` outcomes,
and exits 1 on missing or corrupt inputs without invoking training. See
[forecast feasibility](docs/FORECAST_FEASIBILITY.md). The
[synthetic model evaluation commands](docs/OPERATIONS.md#local-synthetic-model-evaluation)
turn the fictional corpus into a training table and run the optional native path.
No fixture result measures model accuracy or real retailer pricing.

## Local streaming stack

Use the existing docker-compose.yml together with
[docker-compose.streaming.override.yml](docker-compose.streaming.override.yml).
The override provides local Kafka listeners and a streaming image with Python
3.11, Spark 3.5.3 and its Scala 2.12 Kafka connector. Its build is not yet verified.

The stack requires a separate local STREAM_DATABASE_URL, Postgres migrations
001 through 003, Kafka topic initialization and Cassandra schema initialization.
Synthetic ingestion is disabled unless explicitly enabled for a disposable stack.

Follow the [ordered Phase 2 setup](docs/PHASE2_OPERATIONS.md#ordered-machine-setup)
for PowerShell and Bash commands, memory limits and smoke checks. The
run_stream wrappers contain the spark-submit command. Use one streaming writer
and retain its checkpoint when retrying a failed batch.

Delivery is at least once. The observation ledger makes exact replays idempotent;
downstream writes are retried after partial failures. Conflicting observations go
to a dead-letter topic. Redis receives only known features. MinHash returns
approximate candidates and does not automatically merge products.

## Web development

From the repository root, install the Python API dependencies shown above and
the Node dependencies, then build and start both app processes:

```bash
npm ci
npm --prefix apps/web ci
npm run build
npm start
```

The web app listens on http://127.0.0.1:3000 and FastAPI on port 8000.
Override PORT and API_PORT when those ports are occupied. Use `npm run dev` for
development. To start only the web app, use the scripts in apps/web as before.

The `/history` page calls the server-side `/api/history/status` proxy, which
reads `/api/v1/history/status` from FastAPI. It reports counts from existing
public.products, public.snapshots and public.bronze_raw_payloads tables using
read-only transactions. Missing tables are shown as uninitialized. Connection
failures are shown explicitly, without substituting sample counts.

The Python API uses the existing psycopg driver. Set DATABASE_URL, or retain the
legacy NEON_DB_URL setting. Process variables take precedence over local files;
the API also reads .env and .env.local in the project root. Keep credentials on
the server. The existing sample pages retain their fictional data. The `/shop`
workspace uses a separate, explicitly dated Open Prices snapshot.

Neon configuration is in neon.ts. `npm run neon:login` stores CLI configuration
under the ignored raw_data/neon-cli directory. `npm run neon:deploy` requires a
successful login and a verified project/branch selection. An offline `neon init`
does not prove a connection. Verify that the selected project is the existing
database before pulling env vars. Do not apply the local streaming catalog
migration over a legacy production products table.

Verification on December 2, 2026: `npm run build` passed; Ruff and Mypy passed;
103 Python tests passed and three were skipped. The default Windows temporary
path exceeded the filename limit in an initial test attempt; rerunning with
`--basetemp .pytest_cache/neon_checks_tmp` passed. The app processes started, but
the HTTP probe timed out and direct Neon access failed in this execution session.
CLI authentication has been verified. Deployment and live history counts remain
unverified until database connectivity works.

For the API's core Docker profile, configure POSTGRES_PASSWORD and the intended
service URLs before running `docker compose --profile core up -d`. The local
streaming setup has separate prerequisites described above.

## Practical shopping workspace

The EN/VI routes `/shop` and `/vi/shop` compare two package offers using prices,
quantities, compatible units and multipack counts. They also search a bounded
snapshot of genuine Open Prices observations by name, brand or barcode, with
country, currency and observation-date filters. Saved observations retain their
store, date and attribution. Empty and unavailable states never use fake prices.

From the repository root, prepare the real snapshot before starting or building
the web app:

```powershell
.venv/Scripts/python.exe -m services.ingestion.web_catalog
npm --prefix apps/web run dev
```

The exporter opens the existing `data/open_prices/state.sqlite3` archive read-only
and writes `apps/web/public/data/open-prices.json`. Its default caps are 200
observations per country and 5000 overall, balanced across countries. Coverage
counts describe the full eligible archive; search covers only the exported subset.
The initial local export contains 5000 observations from 119 countries, including
100 US observations, and occupies about 2.23 MB. All selected prices are per
package. This is a dated, nonrepresentative subset, not a live store price feed.

The snapshot is ignored by Git. The publication workflow restores the newest
successful main collection artifact, exports real observations, builds both
languages, checks the snapshot bytes, and writes a traceable release manifest
before GitHub Pages deployment. It runs after successful daily collection,
relevant source pushes and manual requests. GitHub Pages workflow deployment
is active (`fc41e65` deployed via run `47567194942`).
See [publication setup and verification](docs/OPEN_DATA_COLLECTION.md#website-publication).
The public snapshot credits Open Prices and Open Food Facts under ODbL-1.0 and
can be downloaded from the workspace.

Only explicit per-kilogram, per-liter or per-item observations can fill comparison
quantities automatically. Package prices require user-entered quantity, never
a quantity copied from current metadata into historical prices. Currency
conversion, shrinkage claims and ML purchase recommendations are not applied.

Focused checks:

```powershell
.venv/Scripts/python.exe -m pytest tests/test_web_catalog.py -q
node --experimental-strip-types --test tests/web_shopping.test.mjs
npm --prefix apps/web run typecheck
node scripts/check_no_emoji.mjs
```

## Research direction

The home route is Overview in both languages. It opens with the owner's noodle
story and includes the interactive sourced magnifying-glass shelf. Their
illustrations and interactions are preserved. The package-size study has its
own Findings route at `/findings/` and `/vi/findings/`, retaining its charts,
source notes and robustness warnings. Legacy study fragments on the home route
resolve to the corresponding Findings section.

* H1: Test whether input-cost series such as PPIACO and WPSFD49207 lead observed
  package reductions. The direction and lead length are hypotheses to evaluate.
* H2: Test whether category-level price salience is associated with package
  reduction frequency in collected observations.

These are research questions, not established findings from the current dataset.

## Documentation

| Document | Scope |
| --- | --- |
| [Real-data roadmap](docs/REAL_DATA_ROADMAP.md) | Primary real histories, remaining quantity evidence and ML gates |
| [Open data collection](docs/OPEN_DATA_COLLECTION.md) | Daily global ETL, database delivery and recovery |
| [Price version history contract](docs/PRICE_VERSION_HISTORY_CONTRACT.md) | Bitemporal price version storage, read-only as-of queries and retention bounds |
| [Operations](docs/OPERATIONS.md) | Collection, bronze replay and synthetic data policy |
| [Phase 2 operations](docs/PHASE2_OPERATIONS.md) | Local stack setup, failure semantics and verification limits |
| [Architecture](docs/ARCHITECTURE.md) | Repository and storage overview |
| [Data contract](docs/DATA_CONTRACT.md) | Shared event and storage schemas |
| [Macro bridge](docs/MACRO_BRIDGE.md) | Point-in-time macro interfaces |
| [Quantity evidence contract](docs/QUANTITY_EVIDENCE_CONTRACT.md) | Single canonical historical quantity-evidence schema, units, temporal precision and join gates |
| [Matching labeling guide](docs/MATCHING_LABELING_GUIDE.md) | Bounded M1/M2 annotation protocol for `US:en:beverages` product pairs |
| [Matching review protocol](docs/MATCHING_REVIEW_PROTOCOL.md) | Append-only review events, operator vs adjudication boundary, timing protocol, and prospective evaluation gates |
| [Checkout optimizer contract](docs/CHECKOUT_OPTIMIZER_CONTRACT.md) | Exact BigInt/rational whole-package solver contract, pruning safety, and baseline comparisons |
| [Web contract](docs/WEB_CONTRACT.md) | Forecast and model health responses and reason codes |
| [Model card](docs/MODEL_CARD.md) | What is implemented, measured and unverified |
| [Forecast feasibility](docs/FORECAST_FEASIBILITY.md) | What the real history can support |
| [Economics research](docs/ECONOMIC_RESEARCH.md) | Package succession evidence and proposed shopper evaluation |
| [Routine automation](docs/AUTOMATION.md) | Collection, readiness, isolated candidate training and live web checks |
| [Assumptions](docs/ASSUMPTIONS.md) | Existing project decisions |
| [Phase 0 snippets](docs/phase0_merge_snippets.md) | Collection assumptions and contract additions |
| [Phase 1 snippets](docs/phase1_merge_snippets.md) | Synthetic-generation assumptions |
| [Phase 2 snippets](docs/phase2_merge_snippets.md) | Dependency, contract and assumption merge instructions |
| [Streaming ADR](docs/decisions/ADR-004-streaming-driver-sinks.md) | Driver-side sinks and replay tradeoffs |
| [Outbox retention ADR](docs/decisions/ADR-005-outbox-retention.md) | Proposed state pruning and recovery, awaiting approval |
| [Dependency and Actions ADR](docs/decisions/ADR-006-dependency-and-action-review.md) | Proposed cleanup, awaiting approval |

Read the [analytics and pricing case study](docs/CASE_STUDY.md) for measured findings,
uncertainty and the evidence still required for forecasting.
