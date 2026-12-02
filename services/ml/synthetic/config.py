"""Validated simulation inputs, including a self-contained seeded macro array."""

from __future__ import annotations

import math
from datetime import date
from random import Random
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Category = Literal["snacks", "dairy", "beverages", "household", "personal care"]


class SyntheticConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    seed: int = Field(default=42, ge=0)
    num_skus: int = Field(default=100, ge=1)
    days: int = Field(default=90, ge=1)
    start_date: date = date(2026, 1, 1)
    categories: tuple[Category, ...] = (
        "snacks",
        "dairy",
        "beverages",
        "household",
        "personal care",
    )
    shrinkflation_rate: float = Field(default=0.3, ge=0, le=1)
    promo_rate: float = Field(default=0.35, ge=0, le=1)
    fake_sale_rate: float = Field(default=0.2, ge=0, le=1)
    macro_shift_rate: float = Field(default=0.25, ge=0, le=1)
    repricing_noise: float = Field(default=0.0015, ge=0, le=0.1)
    holiday_discount: float = Field(default=0.04, ge=0, le=0.5)
    macro_series: tuple[float, ...] = ()

    @model_validator(mode="after")
    def validate_horizon(self) -> SyntheticConfig:
        if not self.categories or len(set(self.categories)) != len(self.categories):
            raise ValueError("Categories must be nonempty and unique")
        if not self.macro_series:
            rng = Random(self.seed ^ 0x4D4143524F)
            pressure = 0.03
            values = []
            for _ in range(self.days):
                pressure += rng.uniform(-0.0001, 0.0003)
                values.append(round(pressure, 6))
            object.__setattr__(self, "macro_series", tuple(values))
        if len(self.macro_series) != self.days:
            raise ValueError("Macro series must have one value per simulated day")
        if any(not math.isfinite(value) or value <= -1 for value in self.macro_series):
            raise ValueError("Macro pressure values must be finite and greater than -1")
        return self
