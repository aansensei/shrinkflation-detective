"""Split the browser suite across parallel CI jobs without dropping a test."""

from __future__ import annotations

import os
import re
from typing import Any

import pytest

SHARD_ENV = "SD_BROWSER_SHARD"


def shard_bounds(value: str) -> tuple[int, int]:
    """Parse '2/4' into (2, 4) and reject anything that would silently skip tests."""
    match = re.fullmatch(r"([1-9]\d*)/([1-9]\d*)", value)
    if match is None or int(match[1]) > int(match[2]):
        raise pytest.UsageError(f"{SHARD_ENV} must look like 1/4, got {value!r}")
    return int(match[1]), int(match[2])


def pytest_collection_modifyitems(config: pytest.Config, items: list[Any]) -> None:
    """Keep every total-th browser test, starting at this shard's offset."""
    value = os.getenv(SHARD_ENV, "")
    if not value:
        return
    index, total = shard_bounds(value)
    browser = [item for item in items if item.nodeid.startswith("e2e/")]
    keep = {item.nodeid for item in browser[index - 1 :: total]}
    skipped = [item for item in browser if item.nodeid not in keep]
    if skipped:
        config.hook.pytest_deselected(items=skipped)
        items[:] = [item for item in items if item not in skipped]
