# Isolated Streaming Stack Validation

Use these commands to verify deterministic contracts offline and validate the isolated local Docker Compose stack when Docker Desktop or Docker Engine is available.

## 1. Deterministic offline contract validation (no Docker required)

Verifies batch-vs-incremental equivalence, replay idempotency, late-event preservation, identity-conflict DLQ routing, and simulated Cassandra sink repair across all fixtures in `tests/fixtures/stream_replay/`:

```powershell
python -m services.streaming.validate_stack --mode contracts
python -m pytest tests/test_streaming_pipeline.py tests/test_stream_replay_properties.py tests/test_streaming_stack_validation.py -q
```

## 2. Isolated Docker Compose startup, CQL init, live check, and teardown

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

### Live stack verification

```powershell
python -m services.streaming.validate_stack --mode live
python -m pytest tests/test_scd2_integration.py -m integration -q
```

### Teardown

Remove containers and ephemeral local volumes after testing:

```powershell
docker compose --profile full down -v --remove-orphans
```
