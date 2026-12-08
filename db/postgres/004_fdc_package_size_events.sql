-- PostgreSQL schema for USDA FoodData Central package size change events and provenance.

CREATE TABLE IF NOT EXISTS fdc_ingestion_runs (
    run_id                       TEXT PRIMARY KEY,
    zip_filename                 TEXT NOT NULL,
    zip_sha256                   CHAR(64) NOT NULL CHECK (zip_sha256 ~ '^[0-9a-f]{64}$'),
    release_date                 DATE NOT NULL,
    us_rows                      BIGINT NOT NULL CHECK (us_rows >= 0),
    unique_barcodes              BIGINT NOT NULL CHECK (unique_barcodes >= 0),
    barcodes_with_2plus_readable BIGINT NOT NULL CHECK (barcodes_with_2plus_readable >= 0),
    updated_pairs_total          BIGINT NOT NULL CHECK (updated_pairs_total >= 0),
    primary_events_count         BIGINT NOT NULL CHECK (primary_events_count >= 0),
    reversions_removed           BIGINT NOT NULL CHECK (reversions_removed >= 0),
    created_at                   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS fdc_package_size_events (
    id                    BIGSERIAL PRIMARY KEY,
    run_id                TEXT NOT NULL REFERENCES fdc_ingestion_runs(run_id) ON DELETE CASCADE,
    event_id              TEXT NOT NULL,
    gtin_normalized       VARCHAR(32) NOT NULL,
    brand_owner           TEXT NOT NULL DEFAULT '',
    brand_name            TEXT NOT NULL DEFAULT '',
    category              TEXT NOT NULL DEFAULT 'Uncategorized',
    description_before    TEXT NOT NULL DEFAULT '',
    description_after     TEXT NOT NULL DEFAULT '',
    fdc_id_before         BIGINT NOT NULL,
    fdc_id_after          BIGINT NOT NULL,
    modified_date_before  TEXT NOT NULL DEFAULT '',
    modified_date_after   TEXT NOT NULL DEFAULT '',
    modified_year         INTEGER,
    package_weight_before TEXT NOT NULL,
    package_weight_after  TEXT NOT NULL,
    before_value          NUMERIC(14, 4) NOT NULL CHECK (before_value > 0),
    after_value           NUMERIC(14, 4) NOT NULL CHECK (after_value > 0),
    base_unit             VARCHAR(8) NOT NULL CHECK (base_unit IN ('g', 'ml', 'ct')),
    pct_change            DOUBLE PRECISION NOT NULL,
    abs_change_pct        DOUBLE PRECISION NOT NULL CHECK (abs_change_pct >= 0),
    direction             VARCHAR(16) NOT NULL CHECK (direction IN ('reduction', 'enlargement')),
    data_source_before    TEXT NOT NULL DEFAULT '',
    data_source           TEXT NOT NULL DEFAULT '',
    zip_filename          TEXT NOT NULL,
    zip_sha256            CHAR(64) NOT NULL CHECK (zip_sha256 ~ '^[0-9a-f]{64}$'),
    release_date          DATE NOT NULL,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_fdc_package_size_event UNIQUE (release_date, gtin_normalized, fdc_id_before, fdc_id_after)
);

CREATE INDEX IF NOT EXISTS idx_fdc_package_size_events_year_dir
    ON fdc_package_size_events (modified_year, direction);

CREATE INDEX IF NOT EXISTS idx_fdc_package_size_events_category
    ON fdc_package_size_events (category, direction);

CREATE INDEX IF NOT EXISTS idx_fdc_package_size_events_gtin
    ON fdc_package_size_events (gtin_normalized);
