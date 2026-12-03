# Data Contract

This specification defines the canonical schemas shared across Kafka, PostgreSQL, Cassandra, Redis, FastAPI, and the Next.js frontend.

## 1. Kafka Retail Price Event

Topics: `groceries`, `household`, `personal-care` (optionally prefixed by `KAFKA_TOPIC_PREFIX`). Key: UTF-8 `external_sku`.

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `retailer` | string | Yes | Lowercase retailer identifier (for example, `kroger`). |
| `external_sku` | string | Yes | Retailer product or UPC identifier. |
| `name` | string | Yes | Product description as listed on the shelf. |
| `brand` | string | No | Brand name if present. |
| `category` | string | Yes | Normalized category (`snacks`, `dairy`, `beverages`, `household`, `personal care`). |
| `shelf_price` | number or null | No | Regular shelf price in USD. |
| `promo_price` | number or null | No | Promotional shelf price in USD if active. |
| `weight_raw` | string or null | No | Raw size string prior to normalization. |
| `observed_at` | string (ISO 8601 UTC) | Yes | Observation timestamp. |
| `source_sha256` | string (64 hex chars) | Yes | SHA-256 pointer to the gzipped raw bronze payload. |
| `region` | string | No | Defaults to unknown; store observations use kroger:<locationId>. |
| `is_synthetic` | boolean | No | Defaults to false; generators explicitly set true. |

The digest identifies the uncompressed envelope; compressed bytes live in
bronze_raw_payloads.body_gz. Replay preserves time and region. Delivery is at least
once. Consumers distinguish stores and deduplicate exact events. Kafka keys remain
external_sku. Open Prices silver is a separate multicurrency contract and is never
silently converted into the USD event fields above.

## 2. Canonical Storage Units

- Solid mass: grams (`g`), display unit price `$/oz` (using `28.3495 g/oz`).
- Liquid volume: milliliters (`ml`), display unit price `$/ml` (with `29.5735 ml/fl oz` conversion).
- Discrete count: count (`ct`), display unit price `$/count`.

## 3. PostgreSQL SCD Type 2 Contract

`product_package_scd2` maintains one open row (`is_current = TRUE`, `valid_to IS NULL`) per `product_id`, enforced by partial unique index `uq_product_package_scd2_current`. Any normalized size change closes the prior row (`valid_to = observed_at`, `is_current = FALSE`) and inserts a new current row.

Streaming normalizes timestamps to UTC milliseconds. Observation identity is
product_id, region and time. Exact replays are idempotent. Conflicting payloads
go to retail-events-dlq with reason and source topic/partition/offset. Package history
is global to retailer/SKU. Late prices do not rewind current SCD2. This cache contract
does not establish historical quantity availability for Open Prices or ML vintages.

## 4. Point-in-Time Macro Contract

All macro inputs passed to feature engineering must satisfy `available_at <= forecast_time` in UTC. Naive timestamps are rejected with `ValueError`.

## 5. Silver and forecast artifacts

Silver preserves decimal strings, currency, ODbL attribution, snapshot hash, price
date, snapshot availability and quality flags. Explicit per-kg, per-liter and per-unit
price bases support normalization. Current package metadata never fills history.
V2 forecasts require matching product, model version, currency, base unit, sample
status, finite ordered bounds and a 14-day target. Missing or invalid artifacts
return not_ready with no forecast. Unknown monitoring drift is null. Legacy sample
schemas remain separate. Median-based decisions do not invent a drop-probability CDF.
