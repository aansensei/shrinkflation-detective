# Next delivery steps

Planning baseline: December 12, 2026. Source `cb04b9f` is on main and both
[CI](https://github.com/aansensei/shrinkflation-detective/actions/runs/48999577993)
and [Pages publication](https://github.com/aansensei/shrinkflation-detective/actions/runs/48999577932)
succeeded. The shopping MVP, package-size study and shadow matching workbench
exist. Remaining milestones require evidence rather than additional model families.

Live EN/VI readiness pages were also inspected after that release. Their December
12 public snapshot reports 358,012 source price records, 32,319 eligible named
histories, 200 published histories, zero complete normalized 45-day windows,
zero 130-day series and one availability day. This is an observation of the
published report, not a fresh local recomputation on the production SQLite file.

| Order | Deliverable | Acceptance | Current work |
| --- | --- | --- | --- |
| 1 | Automatic readiness monitoring | Every trusted successful main collection gets an assessment of its exact state, with run, artifact, database digest and analysis-source provenance | Implemented locally. Requires release before automatic runs can be observed |
| 2 | Package-event precision | Complete the original 60-event sheet, verify its immutable sample, then report stratum-weighted bounds with unsure counted both ways | Scorer exists. Human verdicts remain missing |
| 3 | Prospective matching evaluation | Freeze study scope before outcomes, exclude inspected products and families, obtain independent adjudications and execute the blinded timed comparison | Existing capture, study and analysis tools remain shadow_only. Human results are missing |
| 4 | Shopping usability pilot | Execute three predefined tasks and record correctness, help required, active time and understanding of coverage limits | [Pilot protocol](SHOPPER_PILOT.md) prepared. No sessions have been run |
| 5 | Real forecasting | Required historical quantities, availability clocks, complete normalized windows and independent temporal evaluation all pass | NO GO on the older local archive. Monitor the newest collection rather than assuming that audit describes it |
| 6 | Live streaming validation | Isolated service stack proves replay, deduplication, late-event behavior, backlog, query latency and resource cost against batch | Local contracts and replay checks exist. Docker and live service verification are unavailable here |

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
does not recollect prices, and never invokes training or writes database rows.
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

[Ditto research notes](MATCHING_RESEARCH.md) describe one potential text-model
challenger after the evaluation foundation is ready. Its entity-identity task
must be adapted to our comparability labels; no pretrained model is adopted here.

## Deferred work

Do not add automatic buy/wait advice, another forecast model, synthetic history
imputation, a public streaming dependency or new paid infrastructure to bypass
these gates. The native synthetic LightGBM result did not beat the last-value
baseline. Preserve it as a pipeline check rather than a performance claim.
