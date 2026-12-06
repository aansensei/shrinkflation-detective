"""Pure package transitions and row-locked PostgreSQL SCD Type 2 writes."""

from __future__ import annotations

import math
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol

from services.streaming.events import PreparedEvent
from services.streaming.sketches import utc_day


class Cursor(Protocol):
    def fetchone(self) -> tuple[Any, ...] | None: ...
    def fetchall(self) -> list[tuple[Any, ...]]: ...


class Connection(Protocol):
    def execute(self, query: str, params: tuple[Any, ...] = ()) -> Cursor: ...
    def transaction(self) -> AbstractContextManager[Any]: ...


@dataclass(frozen=True)
class PackageState:
    weight_raw: str
    weight_normalized: float
    base_unit: str
    valid_from: datetime
    source_sha256: str


@dataclass(frozen=True)
class Transition:
    action: Literal["NOOP", "OPEN_FIRST", "CLOSE_AND_OPEN"]
    reason: str


def plan_scd2_transition(current: PackageState | None, observed: PackageState) -> Transition:
    utc_day(observed.valid_from)
    if not math.isfinite(observed.weight_normalized) or observed.weight_normalized <= 0:
        raise ValueError("Package weight must be finite and positive")
    if observed.base_unit not in {"g", "ml", "ct"}:
        raise ValueError("Unsupported base unit")
    if current is None:
        return Transition("OPEN_FIRST", "first_observation")
    utc_day(current.valid_from)
    if observed.valid_from < current.valid_from:
        return Transition("NOOP", "older_than_current")
    if observed.source_sha256 == current.source_sha256:
        return Transition("NOOP", "source_replay")
    if observed.base_unit == current.base_unit and math.isclose(
        observed.weight_normalized, current.weight_normalized, rel_tol=1e-6, abs_tol=1e-4
    ):
        return Transition("NOOP", "equivalent_package")
    if observed.valid_from == current.valid_from:
        return Transition("NOOP", "conflicting_event_time")
    return Transition("CLOSE_AND_OPEN", "package_changed")


@dataclass(frozen=True)
class WriteResult:
    product_id: int
    transition: Transition


class Scd2Writer:
    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def resolve_product_id(self, prepared: PreparedEvent) -> int:
        """Resolve and lock the product until the caller's transaction completes."""
        event = prepared.event
        row = self.connection.execute(
            "INSERT INTO products (external_sku, retailer, canonical_name, brand, category) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (retailer, external_sku) DO UPDATE "
            "SET updated_at = NOW() RETURNING product_id",
            (event.external_sku, event.retailer, event.name, event.brand, event.category),
        ).fetchone()
        assert row is not None
        return int(row[0])

    def write(self, prepared: PreparedEvent, *, product_id: int | None = None) -> WriteResult:
        """Write under a product lock, optionally resolved in the outer transaction."""
        event = prepared.event
        observed = PackageState(
            event.weight_raw,
            prepared.weight_normalized,
            prepared.base_unit,
            event.observed_at,
            event.source_sha256,
        )
        with self.connection.transaction():
            if product_id is None:
                product_id = self.resolve_product_id(prepared)
            # The product upsert serializes first-version creation, even without a package row.
            row = self.connection.execute(
                "SELECT weight_raw, weight_normalized, base_unit, valid_from, source_sha256 "
                "FROM product_package_scd2 WHERE product_id = %s AND is_current = TRUE FOR UPDATE",
                (product_id,),
            ).fetchone()
            current = (
                PackageState(str(row[0]), float(row[1]), str(row[2]), row[3], str(row[4]))
                if row
                else None
            )
            plan = plan_scd2_transition(current, observed)
            if plan.action == "CLOSE_AND_OPEN":
                self.connection.execute(
                    "UPDATE product_package_scd2 SET valid_to = %s, is_current = FALSE "
                    "WHERE product_id = %s AND is_current = TRUE",
                    (event.observed_at, product_id),
                )
            if plan.action != "NOOP":
                self.connection.execute(
                    "INSERT INTO product_package_scd2 (product_id, weight_raw, weight_normalized, "
                    "base_unit, valid_from, source_sha256) VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        product_id,
                        observed.weight_raw,
                        observed.weight_normalized,
                        observed.base_unit,
                        observed.valid_from,
                        observed.source_sha256,
                    ),
                )
        return WriteResult(product_id, plan)
