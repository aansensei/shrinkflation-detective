# Collection operations

## Forecast and model-health artifacts

The typed GET endpoints `/api/v1/forecasts/{product_id}` and `/api/v1/model/health`
read validated v2 artifacts through the existing Redis reader by default. Set
SYNTHETIC_ARTIFACT_DIR to opt into the read-only local file source. Local files
require explicit synthetic flags and expiry. A real model is unavailable.
Missing, malformed, mismatched or expired forecasts
return status not_ready with no numeric forecast. Missing model monitoring returns
not_ready rather than healthy. The legacy inspector and macro endpoints remain
sample interfaces. Sample banners remain visible even when mock mode is disabled,
because connecting an API alone does not establish real model output. Saved price
history remains separate and is not labeled fictional.

Forecast artifacts require matching product identity, model version, currency, base
unit, explicit sample status, finite ordered interval and a 14-day target. Monitoring
retains unknown drift. No endpoint writes to Redis, Postgres or the forecast ledger.
The inspector displays a validated interval when available. The model health page
shows observed coverage, Wilson bounds and drift status when a report is available.
Both distinguish synthetic artifacts. Legacy sample charts retain their banner.
See [the web contract](WEB_CONTRACT.md) for reason codes and response schemas.

## Local synthetic model evaluation

The verified Windows run uses Python 3.12 with the declared api and ml extras.
LightGBM 4.6.0 is the tested local selection within the existing project range.
The API extra is required
because preview artifacts use the same validated types as the API. Use a fresh
seed when generating a longer corpus to avoid replacing an existing named corpus.
For a fresh environment, these PowerShell commands use an installed Python 3.12
runtime and the existing uv command. Preserve an existing named corpus rather
than generating it again:

```powershell
uv --cache-dir data/uv-cache venv data/native-ml-py312 --python 3.12 --no-python-downloads
$mlPython = Join-Path (Get-Location) 'data/native-ml-py312/Scripts/python.exe'
uv --cache-dir data/uv-cache pip install --python $mlPython -e ".[api,ml]" "lightgbm==4.6.0"
& $mlPython -m scripts.generate_synthetic --seed 240 --num-skus 30 --days 240
& $mlPython -m services.ml.synthetic_bridge data/synthetic/seed-240-mixed --unit g
& $mlPython -m scripts.run_synthetic_ml data/synthetic/training/seed-240-mixed-g.parquet
```

The bridge divides each fictional shelf price by its independently simulated
quantity, producing simulated USD per g, ml or ct in one normalized cohort.
It reads exact daily feature history and 14-day outcomes from fictional events.
Availability defaults to the simulated observation clock when the event omits it.
Optional macro and sketch features remain missing. The naive baseline uses the
latest known normalized unit price and a calibration-only interval radius. Backtest metrics
compare identical test rows and use seven distinct origins per rolling window.

The command writes native diagnostics, read-only preview artifacts and backtest
JSON under data/synthetic/model-preview. Models go to local mlruns. Synthetic
forecast files expire on their original target date, and health expires seven days
after the last holdout label becomes available. Old simulations can be exercised
with an injected clock in tests. The API uses the actual clock in normal runs.
The command checks native TreeSHAP additivity and Evidently drift when installed.
Measured drift is written to both native-run.json and the API-readable synthetic
health artifact. An unavailable drift result stays unknown. Missing native modules
are reported before training starts. The bridge reports missing Parquet support
with setup instructions and writes no partial table.

The original Python 3.14.3 environment could not resolve the declared PyArrow
binary constraint. The Python launcher did not list the compatible uv-managed
runtime, which was found through uv python list --only-installed. A separate
Python 3.12 environment completed the native run. LightGBM 4.7.0 failed setting
labels on this host; 4.6.0 completed the same pipeline. This local compatibility
selection does not change pyproject.toml or establish a universal library defect.

The [model card](MODEL_CARD.md#native-evaluation-status) records measured metrics
and package versions. The synthetic model loses to the last-value baseline on
holdout pinball loss. Preview forecasts expire on August 28, 2026, and health
expires seven days later. They remain historical evaluation artifacts; a current
API clock returns not_ready rather than treating them as live forecasts.

## Preparation

Use Python 3.11 or newer and install `pip install -e ".[ingestion,api,dev]"`.
The api extra supplies psycopg. Ingestion alone does not include it. Dependency
consolidation is proposed in [ADR 006](decisions/ADR-006-dependency-and-action-review.md).
Project dependency declarations retain their existing bounds. The existing psycopg lower bound is
available on [PyPI](https://pypi.org/project/psycopg/3.2.0/).

Set KROGER_CLIENT_ID, KROGER_CLIENT_SECRET and DATABASE_URL through environment
variables or GitHub Actions secrets. DATABASE_URL is the Neon connection string
provided for the project. Preserve its supplied TLS settings. Commands do not
load a .env file automatically.

Apply `db/postgres/002_bronze_landing.sql` through the Neon SQL editor. The
migration is idempotent and creates only the bronze tables and indexes. It can
also be applied with a configured Postgres client. No crawler runs migrations
automatically.

Discover a bounded list of stores with:

```powershell
python -m services.ingestion.locations 53703
```

The command writes IDs to raw_data/location_ids.json and logs only the count.
Copy selected IDs into KROGER_LOCATION_IDS as a comma-separated value. Leading
zeros are significant. Duplicate and empty entries are removed. Without store
IDs, each crawl issues one warning and uses region unknown. Prices can be absent.
Search terms are category samples and the five-page cap is not complete catalog
coverage.

## Daily execution

```powershell
python -m services.ingestion.run_daily_crawl
```

The default does not instantiate a Kafka producer. PUBLISH_TO_KAFKA accepts
true or false, ignoring case and surrounding whitespace. Only true enables Kafka.
Invalid values fail before crawling.

Local gzip landing occurs first. A category's observation envelope and committed
run counters are then written in one transaction. Its SHA-256 covers the
uncompressed envelope including unchanged product records, store and observation
time. Identical observations on different days remain separate records. Exact
repeated envelope writes are skipped with ON CONFLICT DO NOTHING.

Each run writes run_summary.json beside the raw files. When ALLOW_RAW_FALLBACK is
true, an unreachable database leaves raw observations on disk for recovery and
the run still returns exit code 1.

Runs use running, success, partial and failed statuses. No products, no positive
price, no committed category batches or a fatal crawl error returns exit code 1. A mixture of
successful and failed categories is partial and returns 0. Monitor partial runs
through SQL. HTTP errors, including 429, fail the affected category without
unbounded retries. One category retry follows an expired token; a second 401
fails that batch without landing its partial results.

The scheduled workflow daily_crawl.yml runs the
[Open Prices collector](OPEN_DATA_COLLECTION.md), not this Kroger crawler. It
schedules 12:23 UTC, supports workflow_dispatch, serializes runs, has a 25-minute
timeout and uses the DATABASE_URL secret. GitHub documents UTC cron scheduling and
possible scheduling delays in its
[workflow event reference](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

If no run appears after the scheduled time, inspect the workflow state and the
run event before investigating collector code:

```powershell
gh api repos/aansensei/shrinkflation-detective/actions/workflows/daily_crawl.yml --jq .state
gh run list --workflow daily_crawl.yml --event schedule --limit 5
```

An active workflow and a successful workflow_dispatch run do not prove the
schedule works. GitHub can delay or drop scheduled events. Its
[troubleshooting guide](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows#scheduled-workflow-stopped-running)
also documents changing the cron in a commit by a user with write access to
restart a schedule whose actor is unavailable. A cron refresh is a recovery
attempt, not proof of an actor problem. Publish an approved cron change to the
default branch, then require a new run with event schedule and successful state
restore, collection and database verification before declaring recovery.

Use the existing saved state for any approved manual recovery. An unchanged
export should queue zero new batches. Missing or expired state can rebuild and
archive the full catalog, so inspect artifact availability before dispatching.

The optional weekly Kroger workflow runs only when ENABLE_WEEKLY_CRAWL is true and
needs Kroger credentials and a reachable Kafka broker. Keep it disabled otherwise.
The implementation does not confirm permission to retain or publish retailer data.

## Monitoring

```sql
SELECT run_id, started_at, finished_at, status, products_fetched,
       batches_succeeded, batches_failed, payloads_inserted,
       payloads_skipped, events_published
FROM bronze_crawl_runs
ORDER BY started_at DESC
LIMIT 10;

SELECT source, region, category, count(*) AS observations,
       max(fetched_at) AS latest_observation
FROM bronze_raw_payloads
GROUP BY source, region, category
ORDER BY source, region, category;
```

An interrupted worker may leave a running record. Compare its started_at with
the workflow logs. Committed category counts survive interruption. The run table
counts products durably landed, while the process summary counts fetched products.
Kafka acknowledgements are inspected after a batch flush, as documented by
[kafka-python-ng](https://pypi.org/project/kafka-python-ng/). A broker error can leave
an unknown subset published. Use bronze replay after recovery.

## Replay

Start is inclusive and end is exclusive. Date-only arguments mean midnight UTC.

```powershell
python -m services.ingestion.replay_bronze --start 2026-12-01 --end 2026-12-03
```

Replay reads at most 100 envelopes per query, verifies each digest, and preserves
the original observation timestamp, category and region. It publishes through the
existing category topic mapper. Set KAFKA_BOOTSTRAP_SERVERS and, when needed,
KAFKA_TOPIC_PREFIX. Replays are at least once. Downstream consumers must deduplicate
exact events; running replay again does not create an exactly-once guarantee.

## Rotation

Generate replacement Kroger application credentials through the developer portal
and replace the corresponding GitHub secrets and local environment values. Revoke
the superseded credentials after checking the next run. The precise portal
rotation UI and overlap behavior are unverified.

Rotate the database credential using the provider's current role/password flow,
replace DATABASE_URL in GitHub secrets and local environments, and verify the next
run using the monitoring query. The provider UI is unverified. Do not print
connection strings, tokens, environment dumps or raw exceptions in workflow logs.

## Developer terms and evidence

Kroger's official workspace documents store-specific product results and ZIP-based
location discovery:

* [Kroger public workspace](https://www.postman.com/kroger/the-kroger-co-s-public-workspace/)
* [Public Product list](https://www.postman.com/kroger/the-kroger-co-s-public-workspace/request/cx3ttq9/product-list)
* [ZIP discovery example](https://www.postman.com/kroger/the-kroger-co-s-public-workspace/http-request/4826685-6d4131a3-139c-4b93-9221-ea3e5e2ad28b)

The public collection confirms the query parameter names and price location
requirement. The existing one-based pagination convention, product.compact scope,
Locations-specific scopes, numeric rate limits and reset rules are unverified
against readable official documentation. No invented scope or numeric rate-limit
claim is used.

Permission for this history collection and publication of derived data is
**unverified**. The developer terms could not be retrieved in this environment:
[acceptable use](https://developer.kroger.com/documentation/public/acceptable-use)
and [reference](https://developer.kroger.com/reference/acceptable-use).
There is no confirmed affirmative permission in this batch. Consult the developer
agreement associated with the registered application before deployment or public
publication.

## Verification

The batch delivery document records the actual local check results. Tests use
httpx MockTransport and transactional database fakes. Live Kroger, Neon, Kafka and
GitHub Actions checks are not run. These unit tests do not validate production
credentials, API permissions or the Postgres server's execution of the migration.

## Synthetic data policy

Generate a deterministic mixed corpus from the repository root:

```powershell
python scripts/generate_synthetic.py --seed 42 --num-skus 100 --days 90
```

Generate a separate plain-shrink benchmark with promotions, fake sales and macro
activation disabled:

```powershell
python scripts/generate_synthetic.py --seed 42 --num-skus 100 --days 90 --plain-shrinks
```

Outputs are under data/synthetic/seed-42-mixed or data/synthetic/seed-42-plain.
These directories are ignored by git. Repeating a command replaces its four
artifact files with reproducible contents:

| File | Contents |
| --- | --- |
| events.jsonl | Kafka-shaped SKU/day observations with is_synthetic true and region synthetic |
| ground_truth.jsonl | SKU, date, kind, magnitude and before/after evidence for every injected event |
| source_payloads.jsonl | Canonical synthetic source payloads identified by each event digest |
| manifest.json | Effective configuration, seeded macro array, SKU profiles and synthetic diagnostics |

All generated brands and the retailer identifier are fictional. No real retailer
prices or API responses are used. source_sha256 identifies canonical JSON in
source_payloads.jsonl, not a real retailer observation in Neon. The generator has
no broker, database or macro-bridge dependency and does not publish to Kafka.

Use SyntheticConfig from services.ml.synthetic.config for custom categories,
event rates, date horizons, repricing noise, holiday effects and macro arrays.
Rates are per-SKU probabilities over the whole horizon. A SKU has at most one
injected event of each kind. An eligible fake sale raises shelf price for three
days before advertising a discount that never beats its earlier reference
shelf price. Honest and fake sale windows do not overlap. Short horizons may
have no eligible dates. Shrinks can coincide with either kind of sale.

Each SKU has a base package, base price, daily noise, modeled holiday sensitivity
and macro pass-through coefficient. Macro pressure is a seeded plain array stored
in the configuration. The macro label marks the first observable shelf-price
effect after activation, measured against its same-day counterfactual. Zero
rounded effects are not fabricated as nonzero events. Holiday discounts are a
simulation choice for January 1, July 4 and December 25, not retailer claims.

Ground-truth magnitude is a positive fractional package reduction for shrinks,
an advertised fractional discount for sales, and a signed fractional shelf-price
effect for macro response. before_value and after_value carry its evidence.
Fake-sale truth also records setup_date, reference_date and reference_price.

The diagnostic uses promo_price when available, otherwise shelf_price, and
compares exact SKU/date pairs with shrink ground truth. Precision is TP/(TP+FP);
recall is TP/(TP+FN). A zero denominator is null. A shrink during a deep promotion,
a fake discount or a modeled holiday can be missed because the existing baseline
requires price to hold within one percent. manifest.json lists each missed SKU,
date and reason. The plain-shrink acceptance test requires recall of at least 0.9.

Every generated artifact and diagnostic is simulation-only. Never merge these
rows or diagnostics into real retailer metrics, SFI, leaderboards, forecasts or
claims about real model performance. Use a separate disposable stack for a later
synthetic streaming smoke check. Production metric consumers must filter out
is_synthetic true; the Phase 1 generator does not implement those consumers.

No new dependency or package pin is needed. The maintained assumptions and data
contract describe rates, simulation labels and exclusions. Private handoff files
are not required to operate the generator.

## Streaming operations

Phase 2 setup, ordered machine steps, replay semantics, dependency evidence and
verification limits are documented in [PHASE2_OPERATIONS.md](PHASE2_OPERATIONS.md).
The maintained [data contract](DATA_CONTRACT.md) and [assumptions](ASSUMPTIONS.md)
describe replay, identity and cache semantics. ADR 006 contains unapplied dependency
and workflow proposals requiring approval.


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
claims. The [synthetic data policy](OPERATIONS.md#synthetic-data-policy)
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
[forecast feasibility](FORECAST_FEASIBILITY.md). The
[synthetic model evaluation commands](OPERATIONS.md#local-synthetic-model-evaluation)
turn the fictional corpus into a training table and run the optional native path.
No fixture result measures model accuracy or real retailer pricing.


## Local streaming stack

Use the existing docker-compose.yml together with
[docker-compose.streaming.override.yml](../docker-compose.streaming.override.yml).
The override provides local Kafka listeners and a streaming image with Python
3.11, Spark 3.5.3 and its Scala 2.12 Kafka connector. The manual streaming
validation workflow builds and runs it.

The stack requires a separate local STREAM_DATABASE_URL, Postgres migrations
001 through 003, Kafka topic initialization and Cassandra schema initialization.
Synthetic ingestion is disabled unless explicitly enabled for a disposable stack.

Follow the [ordered Phase 2 setup](PHASE2_OPERATIONS.md#ordered-machine-setup)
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
