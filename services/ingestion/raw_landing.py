"""Content-addressed raw bronze landing layer with JSONL run manifest.

Pattern adapted from Macro Event Lab (`raw_store.py`): every upstream API payload is
persisted gzipped under its SHA-256 digest before any downstream database or broker touch.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SECRET_KEYS = {"api_key", "apikey", "token", "client_secret", "authorization", "password"}


@dataclass(frozen=True)
class RawLandingRecord:
    """Manifest entry for a single landed upstream response."""

    source: str
    url: str
    params: dict[str, Any]
    fetched_at_utc: str
    sha256: str
    relative_path: str
    meta: dict[str, Any] = field(default_factory=dict)


def redact_params(params: dict[str, Any] | None) -> dict[str, Any]:
    """Replace sensitive query parameter values before writing to disk."""
    return {
        k: ("***" if k.lower() in SECRET_KEYS else v)
        for k, v in (params or {}).items()
    }


def save_raw_payload(
    raw_dir: Path,
    source: str,
    url: str,
    params: dict[str, Any] | None,
    body: bytes,
    meta: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> RawLandingRecord:
    """Persist raw bytes gzipped under their SHA-256 digest and append to manifest.jsonl."""
    timestamp = now or datetime.now(UTC)
    digest = hashlib.sha256(body).hexdigest()
    rel_path = Path(source) / timestamp.strftime("%Y-%m-%d") / f"{digest}.json.gz"
    target = raw_dir / rel_path

    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(gzip.compress(body))

    record = RawLandingRecord(
        source=source,
        url=url,
        params=redact_params(params),
        fetched_at_utc=timestamp.isoformat(),
        sha256=digest,
        relative_path=rel_path.as_posix(),
        meta=meta or {},
    )
    manifest_path = raw_dir / "manifest.jsonl"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(asdict(record), sort_keys=True) + "\n")
    return record
