# Next delivery steps

Planning baseline: December 12, 2026. Source `c2c5e51` is on main and both
[CI](https://github.com/aansensei/shrinkflation-detective/actions/runs/49034136182)
and [Pages publication](https://github.com/aansensei/shrinkflation-detective/actions/runs/49034136199)
succeeded. Publication checked the added Findings routes and completed its
exact-source CI gate. The shopping MVP, Overview, package-size study and shadow
matching workbench exist. Remaining milestones require evidence rather than
additional model families. Direct live-page inspection was unavailable during
this check, so workflow success is not described as a fresh browser observation.

An earlier December 12 live EN/VI readiness inspection after cb04b9f reported
358,012 source price records, 32,319 eligible named
histories, 200 published histories, zero complete normalized 45-day windows,
zero 130-day series and one availability day. This is an observation of the
published report, not a fresh local recomputation on the production SQLite file.

| Order | Deliverable | Acceptance | Current work |
| --- | --- | --- | --- |
| 1 | Automatic readiness monitoring | Every trusted successful main collection gets an assessment of its exact state, with run, artifact, database digest and analysis-source provenance | Released in 2134313. Verify the next eligible collection trigger and its report; the source push alone does not trigger assessment |
| 2 | Package-event precision | Complete the original 60-event sheet, verify its immutable sample, then report stratum-weighted bounds with unsure counted both ways | Scorer exists. Human verdicts remain missing |
| 3 | Prospective matching evaluation | Freeze study scope before outcomes, exclude inspected products and families, obtain independent adjudications and execute the blinded timed comparison | Time gates released in c2c5e51. Automatic pack preparation is implemented locally. Current retained capture has no post-cutoff eligible products; human results are missing |
| 4 | Shopping usability pilot | Execute three predefined tasks and record correctness, help required, active time and understanding of coverage limits | [Pilot protocol](SHOPPER_PILOT.md) prepared. No sessions have been run |
| 5 | Real forecasting | Required historical quantities, availability clocks, complete normalized windows and independent temporal evaluation all pass | NO GO on the older local archive. Monitor the newest collection rather than assuming that audit describes it |
| 6 | Live streaming validation | Isolated service stack proves replay, deduplication, late-event behavior, backlog, query latency and resource cost against batch | Local contracts and replay checks exist. Docker and live service verification are unavailable here |

The current local batch adds [routine automation](AUTOMATION.md): automatic full
browser acceptance on relevant main pushes, post-publication and scheduled live
web checks, prospective pack preparation and isolated matching candidate training
for changed reviewed labels. It has not been released. Forecast gates, the public
matching bundle and required human evidence remain unchanged.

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

After publishing the workflow, verify the next automatic run against its trigger,
download its report artifact, check both source identifiers and confirm the
database hash matches `readiness.json`. An existing manual workflow can be run on
main to assess an explicitly chosen archive. Passing local checks does not prove
the new automatic trigger has executed on GitHub.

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

The retained local matching capture was created on December 7 at 01:22:03 UTC,
before the frozen cutoff at 01:22:10 UTC. Its source was downloaded December 6.
The read-only study audit excludes all 1,600 products and 3,699 candidate pairs,
leaving no equal-arm budget. This is a local archive result, not a current
production-cohort measurement. Keep the cutoff and inspected-pilot exclusions;
obtain new eligible captures rather than moving the date or filling missing clocks.

## Deferred work

Do not add automatic buy/wait advice, another forecast model, synthetic history
imputation, a public streaming dependency or new paid infrastructure to bypass
these gates. The native synthetic LightGBM result did not beat the last-value
baseline. Preserve it as a pipeline check rather than a performance claim.
