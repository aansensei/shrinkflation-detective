CREATE TABLE IF NOT EXISTS bronze_crawl_runs (
    run_id UUID PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('running', 'success', 'partial', 'failed')),
    products_fetched BIGINT NOT NULL DEFAULT 0 CHECK (products_fetched >= 0),
    batches_succeeded BIGINT NOT NULL DEFAULT 0 CHECK (batches_succeeded >= 0),
    batches_failed BIGINT NOT NULL DEFAULT 0 CHECK (batches_failed >= 0),
    payloads_inserted BIGINT NOT NULL DEFAULT 0 CHECK (payloads_inserted >= 0),
    payloads_skipped BIGINT NOT NULL DEFAULT 0 CHECK (payloads_skipped >= 0),
    events_published BIGINT NOT NULL DEFAULT 0 CHECK (events_published >= 0)
);

CREATE TABLE IF NOT EXISTS bronze_raw_payloads (
    sha256 CHAR(64) PRIMARY KEY CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    source TEXT NOT NULL,
    region TEXT NOT NULL DEFAULT 'unknown',
    category TEXT NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL,
    body_gz BYTEA NOT NULL,
    byte_size BIGINT NOT NULL CHECK (byte_size >= 0)
);

CREATE INDEX IF NOT EXISTS idx_bronze_raw_payloads_fetched_at
    ON bronze_raw_payloads (fetched_at, sha256);

CREATE INDEX IF NOT EXISTS idx_bronze_crawl_runs_started_at
    ON bronze_crawl_runs (started_at DESC);
