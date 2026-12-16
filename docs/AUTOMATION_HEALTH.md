# Automation health, December 15, 2026

The Optional Weekly Kroger Crawl job is skipped unless the repository variable
`ENABLE_WEEKLY_CRAWL` equals the exact string `true`. This applies to manual and
scheduled runs. Leaving this optional integration disabled is intended while
Open Prices is the primary collector. A skipped job does not prove collection.

To opt in, configure `ENABLE_WEEKLY_CRAWL`, `KROGER_CLIENT_ID`,
`KROGER_CLIENT_SECRET` and `KAFKA_BOOTSTRAP_SERVERS`. The optional store setting is
`KROGER_LOCATION_IDS`. Consult
`services/ingestion/kroger_client.py` for the authoritative optional input names.
No variable value or credential was inspected.

| Scheduled workflow | Empty or failed collection behavior |
| --- | --- |
| daily_crawl.yml | run_open_prices rejects zero usable positive prices. The required database delivery and verification also return nonzero on failure. An unchanged valid catalog is distinct from an empty catalog |
| weekly_crawl_optional.yml | run_crawl now raises if the total published events is zero, including empty batches. Fixture tests cover both paths |
| live_web.yml | This is a health check, not a collector. services.automation.web validates deployed artifacts and exits nonzero on failed checks. Missing report artifacts fail upload |

Optional cohort capture, version summaries and prior-report comparisons may
continue on error. The primary daily collection step does not. Artifact warnings
retain failure diagnostics and do not override the collection exit code.
Readiness runs after trusted successful collection and reports valid NO GO as a
successful assessment, not successful forecast training. No workflow was
manually dispatched in this batch.
