"""Strict retail events and safe unit-normalization boundaries."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from services.streaming.unit_normalizer import normalize


class RetailEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    retailer: str = Field(min_length=1, max_length=64)
    external_sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1)
    brand: str = ""
    category: str = Field(min_length=1, max_length=64)
    shelf_price: float | None = Field(default=None, ge=0)
    promo_price: float | None = Field(default=None, ge=0)
    weight_raw: str = Field(min_length=1)
    observed_at: datetime
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    region: str = Field(default="unknown", min_length=1)
    is_synthetic: bool = False

    @field_validator("retailer", "external_sku", "name", "category", "region")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Blank identifiers are not valid")
        return value

    @field_validator("observed_at")
    @classmethod
    def event_time(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Observation time must include a timezone")
        value = value.astimezone(UTC)
        return value.replace(microsecond=(value.microsecond // 1000) * 1000)


class PreparedEvent(BaseModel):
    model_config = ConfigDict(frozen=True)
    event: RetailEvent
    weight_normalized: float = Field(gt=0)
    base_unit: Literal["g", "ml", "ct"]

    def fingerprint(self) -> str:
        body = json.dumps(self.event.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()


def normalize_fields(weight_raw: str | None, price: float | None) -> dict[str, Any]:
    try:
        measurement = normalize(weight_raw, price)
        return {"weight": measurement.weight_normalized, "base_unit": measurement.base_unit}
    except (ValueError, OverflowError):
        return {"weight": None, "base_unit": None}


def prepare_event(
    raw: str, allow_synthetic: bool = False
) -> tuple[PreparedEvent | None, str | None]:
    try:
        event = RetailEvent.model_validate_json(raw)
    except ValidationError:
        return None, "invalid_contract"
    if event.is_synthetic and not allow_synthetic:
        return None, "synthetic_disabled"
    if event.is_synthetic and (event.region != "synthetic" or event.retailer != "synthetic"):
        return None, "synthetic_provenance_mismatch"
    if not event.is_synthetic and (event.region == "synthetic" or event.retailer == "synthetic"):
        return None, "synthetic_label_missing"
    fields = normalize_fields(event.weight_raw, event.shelf_price)
    if fields["weight"] is None or fields["weight"] <= 0 or fields["base_unit"] is None:
        return None, "unparseable_size"
    return PreparedEvent(
        event=event, weight_normalized=fields["weight"], base_unit=fields["base_unit"]
    ), None
