"""Resolve the shared Postgres URL while accepting the legacy crawler setting."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def database_url(
    *, env_file: Path | None = None, environ: Mapping[str, str] | None = None
) -> str | None:
    process = os.environ if environ is None else environ
    sources: list[Mapping[str, str | None]] = [process]
    if env_file is not None and env_file.exists():
        sources.append(dotenv_values(env_file, interpolate=False))
    for values in sources:
        for name in ("DATABASE_URL", "NEON_DB_URL"):
            value = values.get(name, "")
            if value and value.strip():
                return value.strip()
    return None


def application_database_url() -> str | None:
    return database_url(env_file=PROJECT_ROOT / ".env") or database_url(
        env_file=PROJECT_ROOT / ".env.local"
    )
