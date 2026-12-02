# Redis Key and TTL Specification

Redis serves as the low-latency online feature store (< 5 ms target read) and the 24-hour leaderboard cache for FastAPI.

| Key Pattern | Redis Type | Value Schema | TTL | Writer | Reader |
| --- | --- | --- | --- | --- | --- |
| `sd:feat:v1:{product_id}` | Hash | `lag_7d`, `lag_14d`, `lag_30d`, `rolling_vol_30d`, `weight_delta_pct`, `cms_reprice_30d`, `cpi_yoy`, `ppi_yoy`, `as_of_utc` | 86400s (24h) | Spark streaming / ML feature job | FastAPI inference |
| `sd:wall:24h` | String (JSON) | Serialized list of Top 100 shrinkflation alerts ordered by `unit_price_inflation_pct` descending | 3600s (1h) | Anomaly detector job | `GET /api/v1/products/wall-of-shame` |
| `sd:forecast:v1:{product_id}` | String (JSON) | Cached 14-day `[P10, P50, P90]` forecast, Buy/Wait verdict, and TreeSHAP breakdown | 21600s (6h) | ML inference / batch scorer | `GET /api/v1/products/{id}/inspector` |
| `sd:mlops:health` | String (JSON) | Active MLflow model version, Pinball Loss, CQR empirical coverage, Wilson CI, Evidently drift flag | 1800s (30m) | Monitoring job | `GET /api/v1/macro-health` |
| `sd:freshness:{source}` | Hash | `last_success_utc`, `row_count`, `status` (`ok`, `stale`, `error`) | 172800s (48h) | Ingestion / bridge jobs | Status chip endpoint |

## Naming and Safety Rules

- Prefix every key with `sd:` to isolate the namespace on shared Redis instances.
- Never store API tokens, OAuth secrets, or raw credentials in Redis.
- All JSON values must be UTF-8 encoded without NaN or Infinity literals.
