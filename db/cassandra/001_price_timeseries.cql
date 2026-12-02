-- Apache Cassandra time-series schema for high-write retail price events.

CREATE KEYSPACE IF NOT EXISTS shrinkflation
WITH replication = {
    'class': 'SimpleStrategy',
    'replication_factor': 1
};

CREATE TABLE IF NOT EXISTS shrinkflation.price_observations (
    product_id        bigint,
    region            text,
    observed_at       timestamp,
    retailer          text,
    shelf_price       decimal,
    promo_price       decimal,
    weight_normalized decimal,
    base_unit         text,
    unit_price_base   decimal,
    source_sha256     text,
    PRIMARY KEY ((product_id, region), observed_at)
) WITH CLUSTERING ORDER BY (observed_at DESC)
  AND compaction = {
      'class': 'TimeWindowCompactionStrategy',
      'compaction_window_unit': 'DAYS',
      'compaction_window_size': 7
  };

CREATE TABLE IF NOT EXISTS shrinkflation.shelf_inflation_daily (
    category          text,
    region            text,
    observed_date     date,
    mean_unit_index   decimal,
    shrink_event_rate decimal,
    sku_count         int,
    PRIMARY KEY ((category, region), observed_date)
) WITH CLUSTERING ORDER BY (observed_date DESC);
