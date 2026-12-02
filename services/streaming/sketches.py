"""Deterministic nonnegative Count-Min sketches with UTC day windows."""

from __future__ import annotations

import hashlib
import math
from datetime import UTC, date, datetime, timedelta
from random import Random

PRIME = (1 << 127) - 1


class CountMinSketch:
    """Hash strings into a field, then use independent affine hash rows.

    The usual epsilon/confidence bound assumes distinct keys do not collide in
    the initial 120-bit digest. Hash seeds must match when merging sketches.
    """

    def __init__(self, width: int = 2048, depth: int = 5, seed: int = 42) -> None:
        if width < 1 or depth < 1:
            raise ValueError("Sketch dimensions must be positive")
        self.width, self.depth, self.seed = width, depth, seed
        rng = Random(seed)
        self.hashes = [(rng.randrange(1, PRIME), rng.randrange(PRIME)) for _ in range(depth)]
        self.rows = [[0] * width for _ in range(depth)]
        self.total = 0

    @classmethod
    def from_error(cls, error: float, confidence: float, seed: int = 42) -> CountMinSketch:
        if not 0 < error < 1 or not 0 < confidence < 1:
            raise ValueError("Error and confidence must lie strictly between zero and one")
        return cls(math.ceil(math.e / error), math.ceil(-math.log1p(-confidence)), seed)

    def _buckets(self, key: str) -> list[int]:
        value = int.from_bytes(hashlib.blake2b(key.encode(), digest_size=15).digest(), "big")
        return [((a * value + b) % PRIME) % self.width for a, b in self.hashes]

    def add(self, key: str, count: int = 1) -> None:
        if not isinstance(count, int) or count < 0:
            raise ValueError("Only nonnegative integer increments are supported")
        for row, bucket in zip(self.rows, self._buckets(key), strict=True):
            row[bucket] += count
        self.total += count

    def estimate(self, key: str) -> int:
        return min(row[b] for row, b in zip(self.rows, self._buckets(key), strict=True))

    def merge(self, other: CountMinSketch) -> None:
        if (self.width, self.depth, self.seed) != (other.width, other.depth, other.seed):
            raise ValueError("Sketch dimensions and seeds must match")
        for row, incoming in zip(self.rows, other.rows, strict=True):
            for i, value in enumerate(incoming):
                row[i] += value
        self.total += other.total


def utc_day(when: datetime) -> date:
    if when.tzinfo is None or when.utcoffset() is None:
        raise ValueError("Event times must be timezone-aware")
    return when.astimezone(UTC).date()


class WindowedCounter:
    """Keep the as-of UTC date and its preceding window_days minus one dates."""

    def __init__(
        self, window_days: int = 30, width: int = 2048, depth: int = 5, seed: int = 42
    ) -> None:
        if window_days < 1:
            raise ValueError("Window length must be positive")
        self.window_days, self.width, self.depth, self.seed = window_days, width, depth, seed
        self.shape = CountMinSketch(width, depth, seed)
        self.buckets: dict[date, CountMinSketch] = {}
        self.as_of: datetime | None = None

    def advance(self, when: datetime) -> None:
        utc_day(when)
        if self.as_of is None or when > self.as_of:
            self.as_of = when.astimezone(UTC)
        cutoff = utc_day(self.as_of) - timedelta(days=self.window_days - 1)
        self.buckets = {day: value for day, value in self.buckets.items() if day >= cutoff}

    def add(self, key: str, when: datetime, count: int = 1) -> None:
        if not isinstance(count, int) or count < 0:
            raise ValueError("Only nonnegative integer increments are supported")
        self.advance(when)
        assert self.as_of is not None
        day = utc_day(when)
        if day < utc_day(self.as_of) - timedelta(days=self.window_days - 1):
            return
        if day not in self.buckets:
            self.buckets[day] = CountMinSketch(self.width, self.depth, self.seed)
        self.buckets[day].add(key, count)

    def estimate(self, key: str) -> int:
        return min(
            sum(bucket.rows[row][column] for bucket in self.buckets.values())
            for row, column in enumerate(self.shape._buckets(key))
        )

    def merge(self, other: WindowedCounter) -> None:
        if (self.window_days, self.width, self.depth, self.seed) != (
            other.window_days,
            other.width,
            other.depth,
            other.seed,
        ):
            raise ValueError("Window and sketch parameters must match")
        if other.as_of is None:
            return
        self.advance(other.as_of)
        assert self.as_of is not None
        cutoff = utc_day(self.as_of) - timedelta(days=self.window_days - 1)
        for day, bucket in other.buckets.items():
            if day >= cutoff:
                if day not in self.buckets:
                    self.buckets[day] = CountMinSketch(self.width, self.depth, self.seed)
                self.buckets[day].merge(bucket)
