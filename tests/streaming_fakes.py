"""Transactional test doubles for package and observation storage."""

from __future__ import annotations

import copy
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any


class Cursor:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self.rows = rows

    def fetchone(self) -> tuple[Any, ...] | None:
        return self.rows[0] if self.rows else None

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows


class Database:
    def __init__(self) -> None:
        self.products: dict[tuple[str, str], int] = {}
        self.packages: dict[int, list[dict[str, Any]]] = {}
        self.observations: dict[tuple[int, str, datetime], tuple[Any, ...]] = {}
        self.queries: list[str] = []
        self.fail_insert = False

    @contextmanager
    def transaction(self) -> Iterator[None]:
        saved = copy.deepcopy((self.products, self.packages, self.observations))
        try:
            yield
        except Exception:
            self.products, self.packages, self.observations = saved
            raise

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> Cursor:
        self.queries.append(query)
        if query.startswith("INSERT INTO products"):
            key = (params[1], params[0])
            if key not in self.products:
                self.products[key] = len(self.products) + 1
            return Cursor([(self.products[key],)])
        if query.startswith("SELECT weight_raw"):
            active = [row for row in self.packages.get(params[0], []) if row["current"]]
            return Cursor([active[0]["state"]] if active else [])
        if query.startswith("UPDATE product_package_scd2"):
            for row in self.packages[params[1]]:
                if row["current"]:
                    row["current"] = False
                    row["valid_to"] = params[0]
            return Cursor([])
        if query.startswith("INSERT INTO product_package_scd2"):
            if self.fail_insert:
                raise RuntimeError("Simulated package insert failure")
            self.packages.setdefault(params[0], []).append(
                {
                    "state": params[1:],
                    "current": True,
                    "valid_to": None,
                }
            )
            return Cursor([])
        if query.startswith("INSERT INTO stream_price_observations"):
            self.observations.setdefault(params[:3], params)
            return Cursor([])
        if query.startswith("SELECT event_fingerprint"):
            observation = self.observations.get(params)
            return Cursor([(observation[4],)] if observation is not None else [])
        if query.startswith("SELECT MAX"):
            return Cursor([(max((key[2] for key in self.observations), default=None),)])
        if query.startswith("SELECT product_id, region, shelf_price"):
            return Cursor(
                [(p[0], p[1], p[3], p[2]) for p in self.observations.values() if p[3] is not None]
            )
        if query.startswith("WITH history"):
            rows = []
            for pid, versions in self.packages.items():
                current = next(row for row in versions if row["current"])["state"]
                prior = versions[-2]["state"] if len(versions) > 1 else None
                delta = (
                    (current[1] / prior[1] - 1) * 100 if prior and current[2] == prior[2] else None
                )
                rows.append((pid, delta))
            return Cursor(rows)
        raise AssertionError(f"Unrecognized test query: {query}")


class Cassandra:
    def __init__(self) -> None:
        self.values: dict[tuple[Any, ...], tuple[Any, ...]] = {}
        self.fail_once = False

    def prepare(self, query: str) -> str:
        assert "USING TIMESTAMP" in query
        return query

    def execute(self, statement: Any, parameters: tuple[Any, ...]) -> None:
        if self.fail_once:
            self.fail_once = False
            raise RuntimeError("Simulated Cassandra outage")
        self.values[parameters[:3]] = parameters


class Redis:
    def __init__(self) -> None:
        self.values: dict[str, dict[str, str]] = {}
        self.ttls: dict[str, int] = {}

    def eval(self, script: str, numkeys: int, *args: Any) -> int:
        key, as_of, ttl, *fields = args
        current = self.values.get(key, {})
        if current.get("as_of_utc", "") > as_of:
            return 0
        self.values[key] = {"as_of_utc": as_of, **dict(zip(fields[::2], fields[1::2], strict=True))}
        self.ttls[key] = ttl
        return 1


class DeadLetters:
    def __init__(self) -> None:
        self.reasons: list[str] = []

    def write(self, record: Any, reason: str) -> None:
        self.reasons.append(reason)
