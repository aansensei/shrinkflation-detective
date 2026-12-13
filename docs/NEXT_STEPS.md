# Next delivery steps

Planning baseline: December 13, 2026. Main `dc25942` passed
[CI](https://github.com/aansensei/shrinkflation-detective/actions/runs/49162070762)
and [Browser Acceptance](https://github.com/aansensei/shrinkflation-detective/actions/runs/49162070670)
after earlier polish release `79b6da1` failed CI (`49161597227`) and skipped deployment
(`49161596998`, [Live Website Health](https://github.com/aansensei/shrinkflation-detective/actions/runs/49161776683)).
The newest verified live Pages deployment remains `3ad4ea7` via
[Pages publication](https://github.com/aansensei/shrinkflation-detective/actions/runs/49085779530)
and [Live Website Health](https://github.com/aansensei/shrinkflation-detective/actions/runs/49085974006)
because `dc25942` changed only `e2e/test_browser_acceptance.py` outside the
publication path filter. Newest scheduled [collection](https://github.com/aansensei/shrinkflation-detective/actions/runs/49068030030)
(`81e3df9`) and [ML Readiness Assessment](https://github.com/aansensei/shrinkflation-detective/actions/runs/49068114112)
passed alongside remote [Candidate Training Verification](https://github.com/aansensei/shrinkflation-detective/actions/runs/49068748817)
(`b201ef1`). The shopping MVP, Overview, package-size study and shadow matching
workbench exist. Remaining milestones require human evidence rather than
additional model families.

An earlier December 12 live EN/VI readiness inspection after cb04b9f reported
358,012 source price records, 32,319 eligible named
histories, 200 published histories, zero complete normalized 45-day windows,
zero 130-day series and one availability day. This is an observation of the
published report, not a fresh local recomputation on the production SQLite file.

| Order | Deliverable | Acceptance | Current work |
| --- | --- | --- | --- |
| 1 | Automatic readiness monitoring | Every trusted successful main collection gets an assessment of its exact state, with run, artifact, database digest and analysis-source provenance | Verified in `49068114112` triggered by scheduled `49068030030` (`81e3df9`): matching `collection-source.json`, `analysis-source-sha.txt` and `readiness.json` SHA-256 (`7cd283cd3eeac89ca6f703adad119f79b11b17aedb61ceaa29d24d73a40ddec8`) |
| 2 | Package-event precision | Complete the original 60-event sheet, verify its immutable sample, then report stratum-weighted bounds with unsure counted both ways | Scorer and blank copy exporter (`--export-blank-sheet`) exist (`precision_status: unmeasured_pending_owner_review`). Human verdicts remain missing |
| 3 | Prospective matching evaluation | Freeze study scope before outcomes, exclude inspected products and families, obtain independent adjudications and execute the blinded timed comparison | Time gates released in `c2c5e51`, with per-row snapshot clock alignment in `captures.py` (preserving hash-frozen `cohort.py`) plus blinded `export-adjudication-sheet` / `import-adjudication-sheet` intake. Run `49068114112` (from `49068030030`) prepared `prospective-cap-20261213T035139Z-7cd283cd3eea` with 63 eligible components and 24 blinded pairs; the older local Dec 7 archive had zero post-cutoff products. Human review sessions and independent adjudications remain missing |
| 4 | Shopping usability pilot | Execute three predefined tasks and record correctness, help required, active time and understanding of coverage limits | [Pilot protocol](SHOPPER_PILOT.md), `--init-csv` sheet generator, and offline validator exist. No sessions have been run |
| 5 | Real forecasting | Required historical quantities, availability clocks, complete normalized windows and independent temporal evaluation all pass | NO GO in `49068114112` (`no_complete_normalized_45_day_window`, `no_130_day_screening_streak`, `historical_revision_availability_unverified`); readiness supports `--previous-report` comparison |
| 6 | Live streaming validation | Isolated service stack proves replay, deduplication, late-event behavior, backlog, query latency and resource cost against batch | Local contracts, batch equivalence, sink repair, and `services.streaming.validate_stack --mode contracts` pass offline. Docker and live service verification are unavailable here |

Released source `81e3df9` onward activates [routine automation](AUTOMATION.md):
automatic full browser acceptance on relevant main pushes (`49162070670` on `dc25942`),
post-publication live web checks (`49085974006` on `3ad4ea7` publication `49085779530`),
scheduled daily live web checks (`43 15 * * *` UTC, no scheduled cron run recorded yet),
prospective pack preparation (`49068114112`, `prepared` for `cap-20261213T035139Z-7cd283cd3eea`
with 63 eligible components) and isolated matching candidate diagnostics (`49068114112`
reported `unchanged` because reviewed pilot labels matched the frozen bundle,
so the trainer step did not run). Forecast gates (`NO GO` in `49068114112`
with 359,172 input rows, 337,530 eligible barcode rows, 266,443 series, zero
complete 45-day normalized windows, zero 130-day runs, 1 snapshot availability day,
and 9 retained snapshot dates), the public matching bundle and required human
evidence remain unchanged. The `candidate_training.yml` workflow verified the real
Logistic Regression trainer and cache reuse on fictional test data on Linux in
run `49068748817` (`b201ef1`).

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

Automatic trigger verification on `81e3df9` confirmed run `49063692146` bound
to collection `49063563039` (`artifact_id: 16655485010`), checked-out analysis SHA
`81e3df9b699ec39e185c784fbf8a168786841d2d`, and matching database SHA-256
`7cd283cd3eeac89ca6f703adad119f79b11b17aedb61ceaa29d24d73a40ddec8` in
`readiness.json`. An existing manual workflow can also be run on main to assess
an explicitly chosen archive. Local checks alone do not prove remote execution
after new workflow changes until those workflows run on GitHub.

## Human-dependent execution

Keep the original grading sheet and its HTML form private and unchanged by code.
After the owner finishes a downloaded CSV, use the existing scorer:

```powershell
python -m services.package_sizes.precision --sheet <completed-sheet.csv>
```

The scorer rejects incomplete sheets or sample mismatches. Do not turn parser
agreement, machine text flags or generated labels into a precision measurement.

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

Python tools now harden the offline preparation and validation of these workflows without generating fake human outcomes: see the [human evidence runbook](HUMAN_EVIDENCE_RUNBOOK.md) for `--export-blank-sheet` (`precision.py`), `--init-csv` (`shopper_pilot.py`), and `export-adjudication-sheet` / `import-adjudication-sheet` (`services.ml.matching.cli`), plus [isolated streaming validation](STREAMING_VALIDATION.md) (`services.streaming.validate_stack`). On the release path, `publish_web.yml` now includes `e2e/**`, workflow gates, and a passing `CI` completion recovery check in `workflow_gates.py` so non-web CI fixes no longer strand unpublished frontend changes, while `readiness.py` and `ml_readiness.yml` support read-only run-to-run delta comparison via `--previous-report`.

Note on archive distinction: the retained older local matching capture was
created on December 7 at 01:22:03 UTC, before the frozen cutoff at 01:22:10 UTC,
so that older local snapshot excluded all 1,600 products and 3,699 candidate
pairs with zero equal-arm budget. By contrast, production run `49063692146`
(triggered by `49063563039` on `81e3df9`) captured `cap-20261213T035139Z-7cd283cd3eea`
after the cutoff with 442 eligible products, 179 eligible pairs and 63 eligible
components, and produced a `prepared` 24-pair blinded pack
(`prospective-cap-20261213T035139Z-7cd283cd3eea`). Keep the frozen cutoff and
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
