"""Prepared Cassandra writes and atomic Redis updates for known features only."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol

from services.streaming.events import PreparedEvent
from services.streaming.sketches import utc_day


class CassandraSession(Protocol):
    def prepare(self, query: str) -> Any: ...
    def execute(self, statement: Any, parameters: tuple[Any, ...]) -> Any: ...


class CassandraSink:
    def __init__(self, session: CassandraSession) -> None:
        self.session = session
        self.statement = session.prepare(
            "INSERT INTO shrinkflation.price_observations "
            "(product_id, region, observed_at, retailer, shelf_price, promo_price, "
            "weight_normalized, base_unit, unit_price_base, source_sha256) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) USING TIMESTAMP ?"
        )

    def write(self, product_id: int, prepared: PreparedEvent) -> None:
        event = prepared.event
        weight = Decimal(str(prepared.weight_normalized))
        price = Decimal(str(event.shelf_price)) if event.shelf_price is not None else None
        promo = Decimal(str(event.promo_price)) if event.promo_price is not None else None
        self.session.execute(
            self.statement,
            (
                product_id,
                event.region,
                event.observed_at,
                event.retailer,
                price,
                promo,
                weight,
                prepared.base_unit,
                price / weight if price is not None else None,
                event.source_sha256,
                int(event.observed_at.timestamp() * 1000) * 1000,
            ),
        )


FEATURE_SCRIPT = """
local current = redis.call('HGET', KEYS[1], 'as_of_utc')
if current and current > ARGV[1] then return 0 end
redis.call('HDEL', KEYS[1], 'weight_delta_pct', 'cms_reprice_30d')
redis.call('HSET', KEYS[1], 'as_of_utc', ARGV[1])
for i = 3, #ARGV, 2 do
    redis.call('HSET', KEYS[1], ARGV[i], ARGV[i + 1])
end
redis.call('EXPIRE', KEYS[1], ARGV[2])
return 1
"""


class RedisClient(Protocol):
    def eval(self, script: str, numkeys: int, *args: Any) -> Any: ...


class RedisFeatureSink:
    def __init__(self, client: RedisClient) -> None:
        self.client = client

    def write(
        self,
        product_id: int,
        as_of: datetime,
        weight_delta_pct: float | None = None,
        cms_reprice_30d: int | None = None,
    ) -> None:
        utc_day(as_of)
        fields: list[str] = []
        if weight_delta_pct is not None:
            if not math.isfinite(weight_delta_pct):
                raise ValueError("Feature values must be finite")
            fields += ["weight_delta_pct", str(weight_delta_pct)]
        if cms_reprice_30d is not None:
            if cms_reprice_30d < 0:
                raise ValueError("Repricing counts cannot be negative")
            fields += ["cms_reprice_30d", str(cms_reprice_30d)]
        self.client.eval(
            FEATURE_SCRIPT,
            1,
            f"sd:feat:v1:{product_id}",
            as_of.astimezone(UTC).isoformat(timespec="milliseconds"),
            86400,
            *fields,
        )
