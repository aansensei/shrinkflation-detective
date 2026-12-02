"""Redis online feature store reader for low-latency FastAPI inference."""

from __future__ import annotations

import json
import os
from typing import Any


class RedisFeatureReader:
    """Thin wrapper around Redis for reading pre-computed features and caches."""

    def __init__(self, redis_url: str | None = None) -> None:
        self._url = (redis_url if redis_url is not None else os.getenv("REDIS_URL", "")).strip()
        self._client: Any = None
        if self._url:
            try:
                import redis

                self._client = redis.Redis.from_url(self._url, decode_responses=True)
            except Exception:
                self._client = None

    def ping(self) -> bool:
        if self._client is None:
            return False
        try:
            return bool(self._client.ping())
        except Exception:
            return False

    def get_online_features(self, product_id: str) -> dict[str, str] | None:
        if self._client is None:
            return None
        try:
            data = self._client.hgetall(f"sd:feat:v1:{product_id}")
            return dict(data) if data else None
        except Exception:
            return None

    def get_cached_json(self, key: str) -> Any:
        if self._client is None:
            return None
        try:
            raw = self._client.get(key)
            return json.loads(raw) if raw else None
        except Exception:
            return None
