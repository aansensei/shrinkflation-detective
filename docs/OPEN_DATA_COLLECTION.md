# Open data collection

The collector uses the publisher's daily Open Prices exports, rather than a
fixed list of two stores. It imports prices, product metadata and public store
metadata globally. The UK reference dataset remains a separate source in GBP.

## Sources and rights

Open Prices publishes daily compressed JSONL files:

* https://prices.openfoodfacts.org/data/prices.jsonl.gz
* https://prices.openfoodfacts.org/data/products.jsonl.gz
* https://prices.openfoodfacts.org/data/locations.jsonl.gz

Its [data guide](https://openfoodfacts.github.io/open-prices/guides/data/)
specifies the ODbL reuse license. Keep attribution, preserve the source and
license in derived datasets, and review the license before publishing a combined
database. Kroger data is not joined into this open dataset.

The product export includes Open Food Facts and its companion projects. It
contains metadata for products with recorded prices, not every product in the
full Open Food Facts catalog. Contributor identifiers, comments and proof images
are omitted from the analytical archive. Proof IDs remain references to evidence.

## Local collection

Use the existing Python API environment. No additional dependency is required:

```powershell
.venv/Scripts/python.exe -m services.ingestion.run_open_prices --archive-only
```

The collector permits GET requests only to the three export URLs. Redirects to
other destinations are disabled. A compressed export larger than 128 MiB fails
the run rather than silently increasing the download budget.

Full downloaded source files are kept under raw_data/open_data/source_exports.
Their SHA-256 digests, download clocks, source URLs, license and Last-Modified
headers are recorded in the local ledger. The analytical projections are stored
in data/open_prices/state.sqlite3. A failed or empty import rolls back its state
and queued changes. No catalog or raw data belongs in Git.

The collection report and compressed changed-price CSV are written under
data/exports/open_prices. Counts are actual observations, not simulated data.
Repeated observations are matched by barcode, store and currency. The report
flags invalid, future or pre-2000 price dates and excludes them from the repeated
series count. Their original records remain available for inspection.

## Quantity and history limits

An old price observation is not proof that today's package size was valid on
that observation's date. Product quantity metadata is stamped with the collection
snapshot. The collector does not attach current quantities to historical prices
or claim package shrinkage from a metadata edit. Daily product changes are kept
so future quantity changes can be investigated with independent evidence.

The UK reference data has retailer-product-name series rather than stable UPCs.
It can support price-history research. It is not verified package-size history
and is not part of the Open Prices archive.

## Read-only silver export

```powershell
.venv/Scripts/python.exe -m services.ingestion.open_prices_silver
```

This command opens the existing SQLite file with mode=ro and writes observations.jsonl.gz
and quality_report.json under data/open_prices/silver. It never loads environment files,
contacts an API or sends database writes. Price amounts use decimal strings. Rows retain
currency, ODbL attribution, snapshot hash, price date, snapshot availability and quality
flags. Invalid rows are exported for inspection, not silently counted as training inputs.
Explicit KILOGRAM, LITER and UNIT observations support normalized prices per g, ml and ct.
Package shelf prices have no inferred historical quantity or normalized unit price.

## Daily workflow and recovery

The daily_crawl.yml workflow runs the open-data collector at 12:23 UTC and
supports manual dispatch. Scheduled runs use the repository's default branch.
GitHub may delay a scheduled job; the schedule is not a precise-time guarantee.

Each `main` run restores the newest saved state artifact from `main` (while manual
dispatches on other branches check their own branch first and fall back to
`main`), preserving retryable pending database batches from non-cancelled,
non-skipped runs. If state is missing or expired, the full current public catalog
is rebuilt and archived again.
The state artifact lasts seven days. Analytical changes, changed-price CSV and
quality report have a 90-day artifact retention setting. The compressed state
and artifact sizes should be monitored against the account's storage allowance.
Artifacts are temporary backups, not permanent storage.

The current outbox retains delivered bodies. Isolated content-identity and recovery
helpers in `services/ingestion/batch_storage.py` have no collector integration and
do not prune any existing state. See [ADR 005](decisions/ADR-005-outbox-retention.md)
for the proposed durable recovery contract, event manifest and migration budget.

With a configured DATABASE_URL secret, the collector also sends its outbox to
the existing bronze tables. Each batch is marked delivered only after the remote
transaction succeeds. Failed batches remain pending in the state artifact and
are retried. A database role with only access to the bronze archive is preferable
to an application-wide owner role. No database identifier is embedded in code.

Without a reachable database, collection remains available in local state and
artifacts. The daily workflow uses `--require-database`, so missing credentials
or failed delivery fail the job while preserving retryable batches. A green job
requires successful database delivery and a read-back comparison of batch hashes,
categories and byte sizes against the local ledger.

To send an existing local collection without downloading its exports again:

```powershell
& ./scripts/deliver_open_prices.ps1
```

The script reads DATABASE_URL or NEON_DB_URL from process variables or the existing
.env files. It prepares only the additive bronze tables, sends pending batches,
then verifies their presence in the database. It installs nothing and performs
no Git operations. A failed batch remains retryable; matching payload hashes
prevent duplicate archives. Successful delivery is reported only after read-back
verification. Data is archived in bronze_raw_payloads as compressed analytical
records, not in the legacy application's product or snapshot tables.

After a reviewed branch is published, manual setup can inspect its workflow and
dispatch a test:

```powershell
.venv/Scripts/python.exe scripts/configure_daily_collection.py --ref BRANCH_NAME
```

Add `--with-database` only when you intend to upload the local database setting
as an Actions secret. The helper does not push code, merge branches or enable an
older collector. A successful manual run must be inspected before claiming the
scheduled collection works. Changes remain local until Git operations are
separately approved.

## Website publication

Collection writes to Neon and Actions artifacts. It does not update the website
or create source commits. The separate Publish Real Price Website workflow connects
the successful collection archive to the static EN/VI shopping workspace.

The publish_web.yml workflow runs after successful Daily Open Data Collection runs
on main, relevant main source pushes and manual requests. It builds main source,
downloads the newest successful main collection's open-prices-state artifact and
uses the read-only public exporter. The export includes bounded raw observations,
same-identity old/new histories and real model-feasibility counts. It needs no
database secret and does not recollect prices or write to the database. Its summary
links to the exact source collection run.

The optional --refresh-photos flag can GET the public product
export once through the existing redirect and 128 MiB download controls. Only safe
Open Food Facts and sister-project image CDN URLs are published. The downloaded
metadata does not replace price evidence or package quantity labels in SQLite.
Ordinary local export performs no network request and can recover photos from a
digest-verified cached product export. Future daily collection also retains image_url.

Photos and package text are labeled as current catalog information, not old package
evidence. Keep the original oz, fl oz, g, ml or count label. Real shrinkage needs
quantities independently verified for both dates, including unchanged-price cases.
The Overview loupe uses the original demo SVG drawing style with schematic package
silhouettes and plain brand text. It does not load source photos or reproduce logos.
Publication does not request a separate photo refresh. A price badge reveals the
recorded price change; absent historical quantities remain explicitly unverified.
The sample demo retains its labeled fictional loss hatch.

Only apps/web/out is uploaded for Pages deployment. The private SQLite archive
stays outside that directory. Before upload, the verifier rejects an empty or
sample catalog, missing comparable histories, missing real routes, unresolved base-path references, or a data file whose bytes differ from
the exporter output, and writes a traceable `data/release-manifest.json` inside `apps/web/out`. A failed collection or publication leaves the existing site
in place. No generated data is committed and no bot contribution is required.

GitHub Pages workflow deployment is active on `main` (`fc41e65` deployed via scheduled collection run `47567065332` and Pages run `47567194942`). If a new owner setup or re-activation is ever needed:


```powershell
& ./scripts/activate_web_publication.ps1
```

This script requires the existing authenticated GitHub CLI. It verifies that the
remote workflow matches the local file and saves the previous Pages source setting
in ignored raw_data/web_publication_setup.json. It changes only build_type to
workflow and dispatches the publisher. It does not commit, push, change the site's
domain or upload any credentials. If the dispatch fails after activation, retry
the manual request shown in the error. To return to branch publication, use the
saved source branch and path in Settings, Pages.

Verify the Publish Real Price Website deployment, not just the collection result.
Then open both languages of the overview, /wall/, /history/, /macro-health/ and
/shop/. Select two actual history dates, inspect their source IDs and check the
price difference and annual spending scenario. Search for a published barcode
in the observation browser and import it into a comparison slot. The downloadable
/data/open-prices.json must have is_sample false and the same observation count as
the publication summary. These remain reported historical prices rather than
live shelf prices. Existing editorial demonstrations retain their sample labels.


## Enable daily collection on GitHub

The workflow is [.github/workflows/daily_crawl.yml](../.github/workflows/daily_crawl.yml).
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
This recovery run confirms manual collection only; the separate scheduled run is cited above.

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

See [open data collection](OPEN_DATA_COLLECTION.md) for source attribution,
recovery and quantity-history limits. These raw analytical records are stored in
bronze_raw_payloads. They do not populate the legacy product/snapshot tables or
prove historical package shrinkage.

Official GitHub references: [scheduled events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
and [Actions secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).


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
See [publication setup and verification](OPEN_DATA_COLLECTION.md#website-publication).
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
