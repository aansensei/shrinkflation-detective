# Next delivery steps

The shopping MVP, Overview, package-size study and shadow matching workbench
exist. Release status is read from the deployed
[release manifest](https://aansensei.github.io/shrinkflation-detective/data/release-manifest.json).
Use the [Actions tab](https://github.com/aansensei/shrinkflation-detective/actions)
for current collection, readiness, CI, Browser Acceptance, publication and live
health results. A passing source commit does not establish a live deployment.
The manifest identifies the deployed source and publication run.

The project is scoped to work that one person can carry out and verify: a
measurement study of declared package sizes and the data pipeline behind it.
Milestones that need other participants, or observations that do not exist yet,
are listed as future research and are not counted toward completion.

The measurements below are historical audit observations, not live counters.

An earlier December 12 live EN/VI readiness inspection recorded
358,012 source price records, 32,319 eligible named
histories, 200 published histories, zero complete normalized 45-day windows,
zero 130-day series and one availability day. This is an observation of the
published report, not a fresh local recomputation on the production SQLite file.

## Current scope

| Order | Deliverable | Acceptance | Current work |
| --- | --- | --- | --- |
| 1 | Automatic readiness monitoring | Every trusted successful main collection gets an assessment of its exact state, with run, artifact, database digest and analysis-source provenance | Done: exact triggering-run binding, collection-source.json, analysis-source-sha.txt and readiness.json digest checks. Consult Actions artifacts for current results |
| 2 | Package-event precision | Grade a frozen stratified sample, verify it against its manifests, then report stratum-weighted bounds with unsure counted both ways | Done: the owner graded 180 events in two waves and the aggregate is published in `package-size-precision-combined.json` |
| 3 | Live streaming correctness | An isolated service stack proves replay, deduplication and late-event behavior on fictional fixtures | Done: passed on December 15, 2026 (run 49725945541, source f895d47) |
| 4 | Precision error analysis | Group the false and unsure verdicts by cause (source record, unit reading, product pairing, variant difference), publish counts only, and leave the frozen study and its rules unchanged | Drafted in [error analysis](PRECISION_ERROR_ANALYSIS.md). The cause assignment awaits owner review, and one unsure row has no recorded reason |
| 5 | Streaming load measurement | At stated event rates on fictional data, record throughput, end-to-end latency, backlog and sampled resource use, and publish them with the fixture and runner limits | Done: [one run on December 22, 2026](STREAMING_VALIDATION.md#december-22-2026-load-run) at 5 to 100 events per second |
| 6 | One-page case study | A reader outside the project can see the question, method, result and limits on one page, with every figure traceable to a committed artifact | Done. [One page summary](CASE_STUDY_ONE_PAGE.md) |

## Future research

These stay open. Their tools remain in the repository and no result is claimed.

| Deliverable | What it needs | Current state |
| --- | --- | --- |
| Prospective matching evaluation | A second person for independent adjudication and timed blinded sessions | Frozen-manifest time gates, per-row availability clocks and blinded adjudication intake exist. Matching stays `shadow_only`. The single-reviewer barcode pair check does not replace independent adjudication |
| Shopping usability pilot | Participants for the three predefined tasks | [Pilot protocol](SHOPPER_PILOT.md), `--init-csv` sheet generator and offline validator exist. No sessions have been run |
| Real forecasting | Required historical quantities, availability clocks, complete normalized windows and independent temporal evaluation | NO GO: no_complete_normalized_45_day_window, no_130_day_screening_streak and historical_revision_availability_unverified |

[Routine automation](AUTOMATION.md) covers relevant main-push browser acceptance,
post-publication web checks, daily live web checks (`43 15 * * *` UTC), prospective
pack preparation and changed-label matching diagnostics. Check Actions for an
actual scheduled cron execution rather than inferring it from configuration.
The isolated candidate-training workflow tests trainer and cache reuse on
fictional data; this does not establish real-world matching performance.

A historical readiness artifact recorded 359,172 input rows, 337,530 eligible
barcode rows, 266,443 series, zero complete 45-day normalized windows, zero
130-day runs, 1 snapshot availability day and 9 retained snapshot dates.
Its candidate diagnostic was unchanged, so no trainer ran during that assessment.
These counts describe that archived input only. Human evidence, the public
matching bundle and forecast promotion gates remain required.

## Readiness monitoring

The ML Readiness Assessment workflow runs after successful Daily Open Data
Collection on main and supports manual execution. Automatic assessment pins the
triggering run ID even if a newer collection finishes before assessment starts.
An unpinned manual request selects the newest successful main collection; an
explicit manual request uses only that run. Missing automatic IDs, malformed IDs,
untrusted repositories, non-main sources, failed collections and expired artifacts
are rejected. It does not silently substitute another run.

The workflow checks out main analysis code with persisted credentials disabled.
It has only contents and Actions read permissions. It restores existing artifacts,
does not recollect prices and writes no database rows. The readiness audit never
trains a forecast. A separate conditional matching phase prepares reviewer packs
and fits isolated diagnostic candidates only after changed-label checks. See
[routine automation](AUTOMATION.md) for cache, blinding and promotion boundaries.
Independent collection runs do not cancel each other's assessments.

Each `ml-readiness-report-<run ID>` artifact contains:

* `readiness.json`: validated readiness decision, database SHA-256 and coverage counts.
* `readiness.md`: human-readable exclusions, counts and gate reasons.
* `collection-source.json`: trusted collection run ID, source SHA, artifact ID and available artifact digest.
* `analysis-source-sha.txt`: exact checked-out code commit used for assessment.

The restored database hash is passed as `--expected-state-sha256` and checked
before auditing. The ZIP artifact digest and database digest describe different
bytes and must not be compared as if interchangeable. A completed NO GO audit
returns success because monitoring worked; an operational error fails the run.
Reports are retained for 30 days and do not constitute a long-term evidence store.

Readiness also separates valid retained price-snapshot dates from the latest
snapshot pointers on active observations. Metadata beyond the audit cutoff or
without an aware clock is excluded and diagnosed. Re-downloading an identical
digest does not add a retained date. Neither counter is a record-level price
revision history or the number of collection jobs. The forecast gate is unchanged.

Automatic assessments bind the collection run, source artifact and checked-out
analysis SHA, and verify the database SHA-256 in readiness.json. An explicit
manual request can assess a chosen archive. Local checks cannot establish remote
execution; inspect the current workflow result and downloaded artifact.

## Future research execution

The precision grading is complete; its commands are in the
[human evidence runbook](HUMAN_EVIDENCE_RUNBOOK.md). Keep the grading sheets
private and unchanged by code. Do not turn parser agreement, machine text flags
or generated labels into a precision measurement.

For matching, retain the frozen bundle and prospective cutoff. Do not move the
cutoff after seeing outcomes or reshuffle inspected pilot labels into a holdout.
Assess fresh captures with `study-readiness` before `build-review-study`. Stop
when eligible disjoint components or post-cutoff support are insufficient. Give
reviewers only the blind pack; keep the evaluator manifest separate. Independent
adjudication requires another human, not another operator handle. Follow
[the study protocol](MATCHING_REVIEW_STUDY.md) and analyze actual session exports.
Even an inferential study result does not automatically promote the model.

The [economics research reference](ECONOMIC_RESEARCH.md) describes transferable
ideas for package-succession evidence and shopper evaluation. The optional
[Ditto research notes](MATCHING_RESEARCH.md) concern a later text-model challenger;
its entity-identity task differs from our comparability labels.

Python tools now harden the offline preparation and validation of these workflows without generating fake human outcomes: see the [human evidence runbook](HUMAN_EVIDENCE_RUNBOOK.md) for `--export-blank-sheet` (`precision.py`), `--init-csv` (`shopper_pilot.py`), and `export-adjudication-sheet` / `import-adjudication-sheet` (`services.ml.matching.cli`), plus [isolated streaming validation](STREAMING_VALIDATION.md) (`services.streaming.validate_stack`). On the release path, `publish_web.yml`, `browser_acceptance.yml`, `web_publication.py`, and `workflow_gates.py` enforce passing `CI` and `Browser Acceptance` for the same trusted `main` source SHA, support Browser Acceptance retry recovery, and verify all 24 EN/VI static routes, while `readiness.py` and `ml_readiness.yml` support read-only run-to-run delta comparison via `--previous-report`.

Note on archive distinction: the retained older local matching capture was
created on December 7 at 01:22:03 UTC, before the frozen cutoff at 01:22:10 UTC,
so that older local snapshot excluded all 1,600 products and 3,699 candidate
pairs with zero equal-arm budget. By contrast, the historical December 13 production capture had 442 eligible
products, 179 eligible pairs and 63 eligible components, and prepared a 24-pair
blinded pack. These are archived observations rather than current queue counts.
Keep the frozen cutoff and
inspected-pilot exclusions unchanged; human review sessions and independent
adjudications are still required.

The local web EN/VI static export (24 routes at 320 px, 402 px and 1440 px) and
the three scripted tasks from [Pilot protocol](SHOPPER_PILOT.md) passed browser
verification after fixing metadata, mobile pill overlaps, stale checkout output
when clearing demands, untranslated Vietnamese basket date strings, 44 px touch
targets and portrait asset sizing. These scripted browser checks validate UI
behavior only and do not count as human usability sessions.

## Deferred work

Do not add automatic buy/wait advice, another forecast model, synthetic history
imputation, a public streaming dependency or new paid infrastructure to bypass
these gates. The native synthetic LightGBM result did not beat the last-value
baseline. Preserve it as a pipeline check rather than a performance claim.


## December 15, 2026 first live run and offline diagnosis

The report artifact of [run 49694171304](https://github.com/aansensei/shrinkflation-detective/actions/runs/49694171304)
on `edf9fe2` records: Compose profiles and service startup passed; Kafka round trip passed.
Committed offsets drained for the three initial batches in 20.1, 4.4 and 6.6
seconds. Groceries committed offset 5, household 2 and personal care 0 matched
seven fixture events. The observation-count assertion then failed. Spark was
running without the OOM flag. Later stages were not_run. These remote timings and
process observations come from that report, not from the full run logs.

Local reproduction proved all seven generated events were rejected with
`synthetic_provenance_mismatch`. `live_fixture_batches` set `is_synthetic` but
retained `fixture_mart` and store labels. Fixture generation now sets retailer and
region to `synthetic`, preserving the strict production gate. The original fixture
file is unchanged. Docker-free tests exercise the raw-record boundary used by
Spark and persist seven observations through `process_batch` with no rejections.
Spark's `from_json` schema and normalization column do not supply the persisted
payload: `write_batch` passes the original Kafka `raw` JSON. PySpark and Docker
are unavailable locally, so actual Spark JSON execution and the full live rerun
remain BLOCKED. This is a proven offline rejection cause, not a live success claim.

The report records per-phase expected and actual PostgreSQL observation counts
and cumulative DLQ reason counts. Only allowlisted reason codes survive; unknown
values become `unknown`. No raw DLQ payload, driver error message or connection
string is included. Committed offsets alone never mark Spark persistence passed.
A count mismatch retains the failed stage and keeps every promotion flag false.
