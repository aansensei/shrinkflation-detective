# Isolated Streaming Stack Validation

Use these commands to verify deterministic offline contracts and run partial local service probes when Docker Compose services are running.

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
