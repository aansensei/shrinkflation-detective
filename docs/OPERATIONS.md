# Collection operations

## Preparation

Use Python 3.11 or newer and install `pip install -e ".[ingestion,api,dev]"`.
The api extra supplies psycopg until the dependency snippet in
[phase0_merge_snippets.md](phase0_merge_snippets.md) is merged into ingestion.
No new exact package pins are introduced. The existing psycopg lower bound is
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
schedules 12:17 UTC, supports workflow_dispatch, serializes runs, has a 25-minute
timeout and uses the DATABASE_URL secret. GitHub documents UTC cron scheduling and
possible scheduling delays in its
[workflow event reference](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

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

The default baseline diagnostic and the plain-shrink benchmark are reported in
handoff/phase1_batch_b.md. No new dependency or package pin is needed. The
assumptions to append are in phase1_merge_snippets.md.

## Streaming operations

Phase 2 setup, ordered machine steps, replay semantics, dependency evidence and
verification limits are documented in [PHASE2_OPERATIONS.md](PHASE2_OPERATIONS.md).
The additions to existing contracts and dependency extras are supplied as
explicit snippets in [phase2_merge_snippets.md](phase2_merge_snippets.md).
