# Readiness blockers, December 15, 2026

The read-only local audit used state SHA-256
`a8caa09b1a2331e2727bae66f198af3b94d766b4e112a638ff31c8b7a61b1313`.
This is the retained December 2 snapshot, not a fresh production download.
`data/readiness-blockers/blockers.json` and `series.csv` are ignored local outputs.
The tool did not collect data, write to the source state or train a model.

| Gate | Measured shortfall | Blocker |
| --- | --- | --- |
| Consecutive 45-day observations | All 261,540 series short; summed best-run deficit 11,507,519 days; per-series maximum 45 days | Observation cadence, not export download frequency |
| Consecutive 130-day observations | All 261,540 series short; summed best-run deficit 33,738,419 days; per-series maximum 130 days | Observation cadence |
| Normalized historical quantities | All 261,540 series use package basis without dated normalization evidence | Data and evidence collection; current package metadata is insufficient |
| Point-in-time revision availability | One retained download day, December 2; no observed inter-download interval | Collection history and missing record-level revision verification |
| Forecast promotion | NO GO; all three original reason codes remain | The audit has no passing historical-revision verifier. New code and suitable evidence are required, not a relaxed threshold |

The summed deficits describe separate series, not the number of calendar days
until the project becomes ready. The longest run is five days. Even that best
run needs 45 minus 5 equals 40 additional consecutive observations for a basic
window, and 130 minus 5 equals 125 for the screening horizon. It cannot be extended
after a gap. Per-series latest-run and best-run arithmetic is emitted by the tool.

No normalized completion date can be computed for this archive: every series
lacks historical quantity evidence, the price dates are stale, and one retained
download gives no measured collection cadence. A daily workflow schedule is not
an observed cadence. Conditional dates are emitted only for normalized series,
assuming one fresh, unambiguous same-series observation on every future day and
uninterrupted collection. Such dates are projections, never readiness promises.
For example, a normalized two-day streak ending December 15 would require
45 minus 2 equals 43 further daily observations, projecting January 27, 2027.
This arithmetic is covered by a fixture test and is not a collected-series claim.

Run against a current saved collection state:

```powershell
python -m services.ml.readiness_blockers --state data/open_prices/state.sqlite3 --as-of "2026-12-15T19:00:00+00:00"
python -m pytest tests/test_readiness_blockers.py -q
```

The CLI uses the existing read-only readiness validator and emits the state hash,
cutoff, original gate reasons, retained snapshot metadata, per-series shortfalls
and conditional projections. It does not infer missing observations or quantities.
