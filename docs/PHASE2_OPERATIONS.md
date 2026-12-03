# Phase 2 local streaming operations

## Implemented scope

Spark 3.5.3 reads three Kafka topics with an explicit JSON schema and a unit
normalization UDF. Original JSON is validated again in Python before storage.
Malformed contracts, unusable sizes, disallowed synthetic rows and conflicting
observation identities go to retail-events-dlq with a reason and Kafka source
coordinates. Topic prefixes apply to all four topics.

Postgres manages global retailer/SKU package history and the durable observation
ledger. Cassandra stores time-series rows. Redis stores only known weight deltas,
observed repricing estimates and as_of_utc. No leaderboard, forecast, macro
feature or entity merge is produced. MinHash/LSH is an independently callable
candidate-resolution function in spark_jobs.py.

## Dependency and connector evidence

| Component | Configuration | Official source |
| --- | --- | --- |
| Spark Kafka connector | spark-sql-kafka-0-10_2.12:3.5.3 | [Spark 3.5.3 guide](https://downloads.apache.org/spark/docs/3.5.3/structured-streaming-kafka-integration.html) |
| Spark image Scala build | 3.5.3-python3 maps to Scala 2.12 | [Apache image manifest](https://apache.googlesource.com/spark-docker/+/c09e3c86421b410dbea596d31d33f045e16c7c3a/versions.json) |
| PySpark pin | 3.5.3 | [PyPI](https://pypi.org/project/pyspark/3.5.3/) |
| datasketch pin | 1.6.5 | [PyPI](https://pypi.org/project/datasketch/1.6.5/) |
| Cassandra driver pin | 3.29.2, Python 3.8 through 3.12 | [PyPI](https://pypi.org/project/cassandra-driver/3.29.2/) |
| Kafka Python client pin | 2.2.3 | [PyPI](https://pypi.org/project/kafka-python-ng/2.2.3/) |
| Psycopg range | 3.2 to below 4 | [Lower bound](https://pypi.org/project/psycopg/3.2.0/) |
| Redis Python range | 5 to below 6 | [Lower bound](https://pypi.org/project/redis/5.0.0/) |
| Managed Python in image | Python 3.11, uv latest binary image | [uv Docker guide](https://docs.astral.sh/uv/guides/integration/docker/) |

The Docker build explicitly installs Python 3.11 rather than relying on the base
image's Python version. Spark supplies its own matching PySpark library. The uv
image tag is mutable. The image build, managed Python download, package wheel
resolution and runtime compatibility are not verified until the image is built.
The host's Python 3.14 is not a supported runtime for the pinned Cassandra driver.

## Ordered machine setup

1. Install Docker with Compose support and start its engine. Use a disposable
   local stack for synthetic smoke checks. Keep real Neon history separate.
2. Set POSTGRES_PASSWORD and STREAM_DATABASE_URL in the local environment or
   Compose .env. STREAM_DATABASE_URL must point to the local postgres service
   from inside the container. Use the configured database user and name, and
   URL-encode the password component. Do not print the resulting string.
3. For the synthetic check, set STREAM_ALLOW_SYNTHETIC=true. Leave it false for
   real data. Use one writer and one durable checkpoint per stack.
4. Start only the required storage services. This avoids the API and MLflow memory
   footprint. Run from the repository root:

```powershell
docker compose -f docker-compose.yml -f docker-compose.streaming.override.yml --profile streaming up -d --wait postgres redis kafka cassandra
```

5. Initialize all migrations and schemas. Each script stops on a command failure:

```powershell
./scripts/init_postgres.ps1
./scripts/init_cassandra.ps1
./scripts/init_kafka.ps1
```

The Postgres helper applies 001, 002 and 003 even if its data volume already
exists. Initial Docker entrypoint migrations alone do not cover an existing
volume. All three SQL files are idempotent. Topic creation uses if-not-exists.
The Kafka prefix is read inside the container so Compose .env and shell settings
produce the same topic names.

6. Build the streaming image, then start the foreground job:

```powershell
docker compose -f docker-compose.yml -f docker-compose.streaming.override.yml --profile streaming build spark
./scripts/run_stream.ps1
```

The wrapper contains the spark-submit command and uses the named checkpoint
volume. An alternative background service is the following command. Use only
one of these launch methods:

```powershell
docker compose -f docker-compose.yml -f docker-compose.streaming.override.yml --profile streaming up -d spark
```

7. With the job running, open a second terminal and execute the synthetic smoke
   check in another container from the same image:

```powershell
docker compose -f docker-compose.yml -f docker-compose.streaming.override.yml --profile streaming run --rm --no-deps spark python scripts/smoke_phase2.py
```

The check creates fictional observations under a unique smoke SKU prefix,
persists their labeled source files under data/synthetic in that container,
publishes 80 observations and polls the three sinks for up to 180 seconds. It
requires 10 products, 20 package versions, 80 Postgres observations, 80 Cassandra
observations and 10 Redis feature hashes. It prints counts only. It does not
delete existing data. Its generated container files are disposable; use the
Phase 1 generator in the repository when persistent synthetic inputs are needed.

8. For a real bronze replay on the host, set KAFKA_BOOTSTRAP_SERVERS to
   localhost:19092, DATABASE_URL to the bronze history connection and the same
   KAFKA_TOPIC_PREFIX used by the demo. Run replay_bronze with an explicit date
   range. Do not enable synthetic ingestion into the real history database.
9. Daily collection uses Open Prices and its configured database secret. Optional
   Kroger collection remains gated and needs separate credentials and a reachable
   broker. The local synthetic smoke check does not need production secrets.

Shell equivalents are init_postgres.sh, init_cassandra.sh, init_kafka.sh and
run_stream.sh. Invoke them with bash from the repository root. The base
docker-compose.yml is unchanged. The override limits the five required services
to a combined 5184 MiB, excluding container, kernel and build overhead. Leave
host memory headroom; image builds and dependency downloads need additional space.

## Replay and failure semantics

Apply migration 003 before running the stream. Its primary key is product_id,
region and observed_at. Event timestamps are normalized to UTC milliseconds to
match Cassandra's observation identity. A fingerprint distinguishes exact
replays from conflicting payloads. Conflicts go to DLQ without overwriting the
accepted row. SCD2 remains global to retailer/SKU under migration 001.

A product upsert locks even first-version creation. The package row is read with
FOR UPDATE. Float noise is ignored, base-unit changes create a version, and equal
timestamps cannot close a zero-length version. Events older than current
valid_from append price observations without rewinding package history.

Delivery is at least once. The Postgres transaction commits before Cassandra,
and Redis refresh follows the batch's Cassandra writes. A downstream failure
fails the batch; restarting the same checkpoint redoes downstream writes even
for ledger duplicates. Do not delete the checkpoint to recover an ordinary sink
failure. Redis atomically rejects older feature timestamps and uses a 24-hour TTL.
The writer's owned feature fields are cleared when their value is unknown; it
does not manufacture missing values or erase unrelated future ML fields.

Repricing counts only shelf-price changes strictly greater than half a cent.
The day-bucket window includes the latest event's UTC date and the preceding
29 dates. It uses a prior store anchor at the window boundary and compares
prices within each store. The product count aggregates changes across stores.
Null shelf prices contribute no count; zero counts describe observed unchanged
prices, not proof of complete market coverage.

The driver recomputes active-window features, so throughput and historical window
size are demo-scale limitations. Run one writer per stack. MinHash strips size
and pack expressions before seeded word-shingle signatures. LSH candidates can
contain false positives and miss qualifying pairs; they do not authorize product
merges. See ADR-004 for the driver-versus-connector tradeoff.

## Checks and current verification limits

```powershell
python -m pip install -e ".[api,dev]"
python -m pip install -r services/streaming/requirements-test.txt
python -m ruff check services tests scripts/generate_synthetic.py scripts/smoke_phase2.py
python -m mypy services
python -m pytest -q --basetemp .pytest_cache/phase2_tmp
```

The integration test is marked integration and skips unless DATABASE_URL is set.
It uses a private schema inside a rolled-back transaction and needs CREATE SCHEMA
permission. It never loads .env implicitly. The two real-datasketch checks skip
when that optional dependency is absent. Current CI already installs this requirement.

The local environment cannot install datasketch because DNS resolution fails. Those two checks,
the live Postgres integration, Docker build, Compose runtime, Spark execution,
actual Lua execution in Redis, Cassandra driver execution and smoke_phase2.py
are not run. Unit tests use storage fakes; they do not verify server syntax or
cross-service connectivity. Full pytest is also blocked in an existing API TestClient
during Windows socketpair initialization. Focused fixture tests execute locally.
