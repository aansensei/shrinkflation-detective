CREATE TABLE IF NOT EXISTS stream_price_observations (
    product_id BIGINT NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
    region TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    shelf_price NUMERIC CHECK (shelf_price >= 0),
    event_fingerprint CHAR(64) NOT NULL,
    is_synthetic BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (product_id, region, observed_at)
);

CREATE INDEX IF NOT EXISTS idx_stream_price_observations_time
    ON stream_price_observations (observed_at);
