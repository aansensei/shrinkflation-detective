# ADR-003: Polyglot Storage (PostgreSQL SCD2, Cassandra, Redis)

- **Status:** Accepted
- **Date:** 2026-12-02

## Context

The legacy SQLAlchemy pipeline stored both product metadata and append-only price snapshots in a single Postgres instance on Neon.tech. Scaling to multi-retailer streaming ingestion requires separating relational dimension history, high-write time-series observations, and sub-5ms online feature reads.

## Decision

Use three specialized stores defined in `db/` and orchestrated in `docker-compose.yml`:

1. **PostgreSQL:** Product master catalog and SCD Type 2 package size history (`product_package_scd2`) with a partial unique index on active rows.
2. **Apache Cassandra:** Append-only price time-series partitioned by `(product_id, region)` with `TimeWindowCompactionStrategy`.
3. **Redis:** Online feature store (`sd:feat:v1:{product_id}`) and 24-hour alert leaderboard cache (`sd:wall:24h`).

## Consequences

- Core local development stays lightweight via `docker compose --profile core up -d` (Postgres, Redis, API only).
- Full streaming and Cassandra storage can be toggled on laptops via `--profile streaming` or `--profile full` with bounded JVM heaps.
