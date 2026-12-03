"""Read expiring synthetic artifacts explicitly configured for local previews."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from services.ml.macro_bridge.interface import ensure_utc

FORECAST_PREFIX = "sd:forecast:v2:"
HEALTH_KEY = "sd:mlops:health:v2"


def artifact_path(folder: Path, key: str) -> Path:
    """Map the reader key to a fixed or hashed file name without traversal."""
    if key == HEALTH_KEY:
        return folder / "health.json"
    if key.startswith(FORECAST_PREFIX):
        product = key.removeprefix(FORECAST_PREFIX)
        return folder / (hashlib.sha256(product.encode()).hexdigest() + ".json")
    raise ValueError("Unknown artifact key")


class LocalSyntheticArtifactReader:
    """Read only explicitly synthetic forecasts and health with an expiry clock."""

    def __init__(self, folder: Path, clock: Callable[[], datetime] | None = None) -> None:
        self.folder = folder
        self.clock = clock or (lambda: datetime.now(UTC))

    def get_cached_json(self, key: str) -> Any:
        try:
            envelope = json.loads(artifact_path(self.folder, key).read_text(encoding="utf-8"))
            if not isinstance(envelope, dict) or envelope.get("schema_version") != 1:
                return None
            expires_at = ensure_utc(datetime.fromisoformat(envelope["expires_at"]))
            payload = envelope["payload"]
            flag = "is_synthetic" if key == HEALTH_KEY else "is_sample"
            if (isinstance(payload, dict) and payload.get(flag) is True
                    and ensure_utc(self.clock()) < expires_at):
                return payload
        except (OSError, ValueError, UnicodeError, KeyError, TypeError):
            return None
        return None
