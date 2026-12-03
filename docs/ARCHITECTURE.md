# System Architecture

Shrinkflation Detective is a polyglot retail price-integrity system designed around one flagship forecasting model and leak-free point-in-time macro data.

## End-to-End Flow

1. **Ingestion (`services/ingestion/`):** Authenticates against the Kroger Developer API via OAuth2 client credentials, writes raw JSON responses gzipped under SHA-256 to the bronze landing directory with a JSONL run manifest, and publishes flattened events to Kafka topics (`groceries`, `household`, `personal-care`).
2. **Streaming ETL (`services/streaming/`):** Apache Spark Structured Streaming consumes Kafka topics, normalizes package sizes into base units (`g`, `ml`, `ct`) using `unit_normalizer.py`, links renamed SKUs via MinHash and LSH (`datasketch`), and tracks repricing frequency with Count-Min Sketch.
3. **Polyglot Storage (`db/`):**
   - **PostgreSQL:** Product master records and SCD Type 2 package size history (`product_package_scd2`) with `v_product_weight_delta`.
   - **Apache Cassandra:** High-write time-series observations partitioned by `(product_id, region)` and clustered by `observed_at DESC`.
   - **Redis:** Low-latency online feature store (`sd:feat:v1:{product_id}`) and 24-hour leaderboard cache (`sd:wall:24h`).
4. **Macro Bridge (`services/ml/macro_bridge/`):** Enforces the two-clock point-in-time contract (`observation_date`, `available_at`) across `LocalParquetMacro`, `AlfredMacro`, and `FixtureMacro`.
5. **Flagship ML Engine (`services/ml/`):** Tested cores provide split CQR calibration,
   injected vintage features, purged temporal evaluation, additive explanation
   grouping, median guidance, a tamper-evident ledger and Wilson monitoring.
   A synthetic-only training entry uses optional LightGBM, Optuna and local MLflow.
   LightGBM attribution and Evidently drift have optional adapters with fixture tests.
   Native integrations, live feature adapters and numeric forecasts remain unverified.
   Real data does not support dense daily unit-price training.
6. **Serving and Web (`services/api/`, `apps/web/`):** FastAPI serves Pydantic v2 responses backed by Redis (falling back to fictional sample payloads in preparation mode) to the Next.js App Router dark-mode terminal UI.

Daily Open Prices exports feed the SQLite catalog and retryable bronze outbox.
Read-only silver and feasibility audits preserve currency, rights and provenance
without inferring package history. This is separate from optional Kroger streaming.
V2 forecast and health routes expose readiness without sample-number fallback.
