# Isolated Streaming Stack Validation

Use these commands to verify deterministic offline contracts and run partial local service probes when Docker Compose services are running.

## Manual CI validation with real services

`.github/workflows/streaming_validation.yml` is dispatch-only. It starts disposable
Postgres, Redis, Kafka and Cassandra, applies CQL, creates isolated one-partition
topics, and starts the production Spark 3.5.3 streaming job through the existing
Compose override. It uses the repository's version-pinned action style, read-only
contents permissions, a concurrency group and a 35-minute job timeout. Teardown
runs with `down -v --remove-orphans` even when a validation step fails.

The workflow creates `.env` from `.env.example` and generates a random database
password in memory without printing it. Only the report files are uploaded.
No connection string, service log or environment file belongs in the artifact.

After the owner publishes this workflow, dispatch it once:

```powershell
gh workflow run streaming_validation.yml --repo aansensei/shrinkflation-detective --ref main
```

The `streaming-validation-<run ID>` artifact contains `result.json` and `summary.md`.
An incomplete report exists before stack startup, so build/startup failures cannot
appear as a successful integration run. No first-run artifact is claimed by the
local implementation. Docker and actionlint are unavailable locally; actual CI
execution and actionlint remain release verification requirements.

The live validator (`--mode live`) requires `STREAM_VALIDATION_ISOLATED=true`,
the generated validation topic prefix and local client connection variables. It
operates only on the disposable stack. Never point it at a production database.

It publishes the fictional unit/multipack fixture in successive committed batches,
reads each exact Kafka payload back with a separate consumer, and waits for Spark's
committed checkpoint offsets to reach each produced offset. Polling sink row counts
alone cannot establish completion of an idempotent replay. It then repeats the
events and requires unchanged PostgreSQL observation and complete SCD2 business
rows. A separately delivered late observation must persist without rewinding
package state. Final observations and full package history must equal a single
`process_batch` reference run in a temporary PostgreSQL schema. The reference uses
in-memory auxiliary sinks; only the pipeline writes count as live sink evidence.

Cassandra readback is compared to PostgreSQL timestamps and prices for every
fixture product/store partition, including the late event. Redis feature keys
must be readable for each product. Twenty-five sequential successful fixture
queries per store produce nearest-rank p50, p95 and p99 milliseconds. The report
also records per-phase publish-through-commit drain seconds, and samples Docker
CPU and memory during validation. Reported per-container and simultaneous
aggregate peaks are sampled lower bounds. Startup is excluded. Query numbers are
small-fixture warm-query measurements, not a throughput or production SLO claim.

Every stage starts false/not_run. Missing samples, a timeout, an unavailable Spark
job or a failed comparison keeps `complete_live_services_verified` false and the
CLI exits nonzero. Reports name the failed/unreached stages and exception class
without exposing driver connection diagnostics. Runner minutes mean validator
wall time on the runner, excluding setup; no monetary price is estimated. Resource
limits that prevent Spark from completing are failures requiring diagnosis, not a
reason to reduce the verification requirements.
When available, Docker's measured Spark exit code, running state and OOM flag
are retained on failure. A true OOM flag explicitly identifies the memory limit
failure; absent diagnostics remain null rather than an inferred resource cause.

Docker-free report and measurement tests:

```powershell
python -m pytest tests/test_streaming_live_validation.py tests/test_streaming_stack_validation.py -q
```

## Load measurement

The same workflow measures load when dispatched with `measure_load`. After the
correctness stages it sends fictional events for 60 seconds each at 5, 20, 50 and
100 events per second to one topic partition, over 200 fictional products.

```powershell
gh workflow run streaming_validation.yml --repo aansensei/shrinkflation-detective --ref main -f measure_load=true
```

For each step `load.json` records the committed rate, latency percentiles from
send to Spark checkpoint commit, peak backlog, drain time and the observations
already stored. A step that does not persist every event ends the run. The report
files are rewritten after each step. Intake is capped at 500 events per 5 second
trigger, and the features refresh reads the stored window on every batch, so later
steps also carry a larger table. The results describe one disposable runner and
are not a capacity claim.

## 1. Deterministic offline contract validation (no Docker required)

Verifies batch-vs-incremental equivalence, replay idempotency, late-event preservation, identity-conflict DLQ routing, and simulated Cassandra sink repair across all fixtures in `tests/fixtures/stream_replay/` using in-memory fakes:

```powershell
python -m services.streaming.validate_stack --mode contracts
python -m pytest tests/test_streaming_pipeline.py tests/test_stream_replay_properties.py tests/test_streaming_stack_validation.py -q
```

This mode runs entirely offline and reports `complete_live_services_verified: false`.

## 2. Isolated Docker Compose startup, CQL init, and partial service probes

### Environment setup

Create `.env` from `.env.example` with a local non-empty `POSTGRES_PASSWORD`, `DATABASE_URL=postgresql://shrinkflation:<password>@127.0.0.1:5432/shrinkflation`, `REDIS_URL=redis://127.0.0.1:6379/0`, and `KAFKA_BOOTSTRAP_SERVERS=127.0.0.1:9092`.

### Startup

```powershell
docker compose --profile streaming up -d --wait
```

If running the `full` profile (including Cassandra 5.0 and MLflow), also apply the Cassandra CQL schema once after Cassandra becomes healthy:

```powershell
docker compose --profile full up -d --wait
docker compose exec -T cassandra cqlsh -f /opt/cql/001_price_timeseries.cql
```

### Partial service probes (not full-stack end-to-end)

```powershell
python -m services.streaming.validate_stack --mode service-probes
python -m pytest tests/test_scd2_integration.py -m integration -q
```

What `--mode service-probes` actually checks:
- TCP reachability probes for PostgreSQL, Redis, Kafka, and optional `--cassandra-host`
- Direct `process_batch` execution against a temporary rolled-back PostgreSQL schema and Redis feature keys, with cleanup in `finally`
- A no-op Cassandra adapter (Cassandra writes and reads are not exercised)
- No Kafka message produce/consume round trip and no Spark streaming job

Because Kafka round-trip delivery, Spark streaming, and Cassandra operations are not exercised by `--mode service-probes`, it always reports `complete_live_services_verified: false` and `full_stack_verified: false`.

### Teardown

Remove containers and ephemeral local volumes after testing:

```powershell
docker compose --profile full down -v --remove-orphans
```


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

## December 15, 2026 passing live run

The report artifact of [run 49725945541](https://github.com/aansensei/shrinkflation-detective/actions/runs/49725945541)
on source `f895d47` records all ten stages passed and no untested services.

| Check | Recorded result |
| --- | --- |
| PostgreSQL observations | 3, 5, 7 after the initial batches, 7 after replay, 8 after the late event, equal to the single batch reference |
| Cassandra and Redis readback | 8 of 8 observations, 3 of 3 product feature keys |
| Dead letters | none in any phase |
| Backlog drain | 19.9 s for the first batch, 2.3 to 4.8 s afterwards |
| Query latency p95, 25 samples each | Redis 0.22 ms, PostgreSQL 0.48 ms, Cassandra 2.68 ms |
| Sampled peak of all containers | about 2.1 GB memory and 355 percent CPU, a lower bound |
| Validator wall time | 42 s, container startup excluded |

The events are fictional and few. These numbers confirm that the path works and
do not describe performance, cost or behavior under load.

## December 22, 2026 load run

[Run 51101057658](https://github.com/aansensei/shrinkflation-detective/actions/runs/51101057658)
on source `31e7100` passed the ten correctness stages and then completed all four
rate steps. The load report is kept in
[`evidence/streaming_load_51101057658.json`](evidence/streaming_load_51101057658.json).

| Target events/s | Events | Committed events/s | p50 s | p95 s | Peak backlog | Drain after last send s |
| --- | --- | --- | --- | --- | --- | --- |
| 5 | 300 | 4.9 | 3.4 | 5.7 | 29 | 1.9 |
| 20 | 1,200 | 18.6 | 3.5 | 5.8 | 114 | 4.6 |
| 50 | 3,000 | 46.3 | 3.9 | 6.1 | 303 | 4.9 |
| 100 | 6,000 | 92.2 | 4.3 | 6.6 | 656 | 5.1 |

All 10,500 events were stored. Sampled peaks over all containers were about
2.35 GB of memory and 257 percent CPU, a lower bound. Checkpoint reads arrived
about every 0.6 s, which limits the resolution of the latency figures.

Read these with their limits. This is one run on one disposable runner, with one
Kafka partition, 200 fictional products and 60 seconds per step. Every step
drained within about one trigger interval, so the breaking point was not reached.
The 100 per second step equals the intake cap and cannot show spare capacity.
Sampling itself runs on the same runner and its effect was not measured.
