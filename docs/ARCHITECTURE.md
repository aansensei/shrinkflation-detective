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
5. **Flagship ML Engine (`services/ml/`):** Conformalized Quantile LightGBM (`P10`, `P50`, `P90`) with split CQR calibration, TreeSHAP decomposition, Buy/Wait hash-chained ledger, P90 breach anomaly detection, MLflow registry, and Evidently drift monitoring.
6. **Serving and Web (`services/api/`, `apps/web/`):** FastAPI serves Pydantic v2 responses backed by Redis (falling back to fictional sample payloads in preparation mode) to the Next.js App Router dark-mode terminal UI.
