-- PostgreSQL master data and SCD Type 2 package size history.

CREATE TABLE IF NOT EXISTS products (
    product_id        BIGSERIAL PRIMARY KEY,
    external_sku      VARCHAR(64) NOT NULL,
    retailer          VARCHAR(64) NOT NULL,
    canonical_name    TEXT NOT NULL,
    brand             TEXT,
    category          VARCHAR(64) NOT NULL,
    lsh_cluster_id    VARCHAR(64),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_products_retailer_sku UNIQUE (retailer, external_sku)
);

CREATE TABLE IF NOT EXISTS product_package_scd2 (
    package_version_id BIGSERIAL PRIMARY KEY,
    product_id         BIGINT NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
    weight_raw         TEXT NOT NULL,
    weight_normalized  NUMERIC(12, 4) NOT NULL CHECK (weight_normalized > 0),
    base_unit          VARCHAR(8) NOT NULL CHECK (base_unit IN ('g', 'ml', 'ct')),
    valid_from         TIMESTAMPTZ NOT NULL,
    valid_to           TIMESTAMPTZ,
    is_current         BOOLEAN NOT NULL DEFAULT TRUE,
    source_sha256      CHAR(64),
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_scd2_valid_window CHECK (valid_to IS NULL OR valid_to > valid_from),
    CONSTRAINT ck_scd2_current_open CHECK (
        (is_current = TRUE AND valid_to IS NULL)
        OR (is_current = FALSE AND valid_to IS NOT NULL)
    )
);

-- Guarantees at most one active package specification per product.
CREATE UNIQUE INDEX IF NOT EXISTS uq_product_package_scd2_current
    ON product_package_scd2 (product_id)
    WHERE is_current = TRUE;

CREATE INDEX IF NOT EXISTS idx_product_package_scd2_history
    ON product_package_scd2 (product_id, valid_from DESC);

CREATE OR REPLACE VIEW v_product_weight_delta AS
WITH ordered_versions AS (
    SELECT
        p.product_id,
        p.external_sku,
        p.retailer,
        p.canonical_name,
        p.brand,
        p.category,
        s.package_version_id,
        s.weight_raw,
        s.weight_normalized,
        s.base_unit,
        s.valid_from,
        s.valid_to,
        s.is_current,
        LAG(s.weight_normalized) OVER (
            PARTITION BY s.product_id, s.base_unit
            ORDER BY s.valid_from
        ) AS prev_weight_normalized,
        LAG(s.weight_raw) OVER (
            PARTITION BY s.product_id, s.base_unit
            ORDER BY s.valid_from
        ) AS prev_weight_raw
    FROM product_package_scd2 s
    JOIN products p ON p.product_id = s.product_id
)
SELECT
    product_id,
    external_sku,
    retailer,
    canonical_name,
    brand,
    category,
    package_version_id,
    prev_weight_raw,
    weight_raw,
    prev_weight_normalized,
    weight_normalized,
    base_unit,
    valid_from,
    valid_to,
    is_current,
    CASE
        WHEN prev_weight_normalized IS NULL OR prev_weight_normalized = 0 THEN NULL
        ELSE ROUND(
            ((weight_normalized - prev_weight_normalized) / prev_weight_normalized) * 100.0,
            4
        )
    END AS weight_delta_pct
FROM ordered_versions;
