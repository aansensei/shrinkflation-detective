"""FastAPI application exposing health, product wall, inspector, and macro-health endpoints."""

from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from services.api.forecast_routes import router as forecast_router
from services.api.postgres_store import PostgresHistoryReader, PriceHistoryStatus
from services.api.redis_store import RedisFeatureReader
from services.api.sample_data import (
    get_sample_inspector,
    get_sample_macro_health,
    get_sample_wall_of_shame,
)
from services.api.schemas import (
    HealthResponse,
    MacroHealthResponse,
    ProductInspectorResponse,
    WallOfShameResponse,
)

app = FastAPI(
    title="Shrinkflation Detective API",
    version="0.1.0",
    description="Real-Time Retail Price Integrity and Unit-Economics Engine.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

_redis_reader = RedisFeatureReader()
_history_reader = PostgresHistoryReader()
app.include_router(forecast_router)


@app.get("/api/v1/history/status", response_model=PriceHistoryStatus)
def price_history_status() -> PriceHistoryStatus:
    return _history_reader.read_status()


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    redis_ok = _redis_reader.ping()
    return HealthResponse(
        status="ok",
        environment=os.getenv("APP_ENV", "development"),
        sample_mode=True,
        redis_connected=redis_ok,
    )


@app.get("/api/v1/products/wall-of-shame", response_model=WallOfShameResponse)
def wall_of_shame(
    retailer: str | None = Query(default=None),
    category: str | None = Query(default=None),
) -> WallOfShameResponse:
    cached = _redis_reader.get_cached_json("sd:wall:24h")
    if cached is not None:
        return WallOfShameResponse.model_validate(cached)

    payload = get_sample_wall_of_shame()
    items = payload.items
    if retailer:
        items = [i for i in items if i.retailer.lower() == retailer.lower()]
    if category:
        items = [i for i in items if i.category.lower() == category.lower()]
    return WallOfShameResponse(
        is_sample=payload.is_sample,
        freshness=payload.freshness,
        items=items,
    )


@app.get("/api/v1/products/{product_id}/inspector", response_model=ProductInspectorResponse)
def product_inspector(product_id: str) -> ProductInspectorResponse:
    cached = _redis_reader.get_cached_json(f"sd:forecast:v1:{product_id}")
    if cached is not None:
        return ProductInspectorResponse.model_validate(cached)

    inspector = get_sample_inspector(product_id)
    if inspector is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    return inspector


@app.get("/api/v1/macro-health", response_model=MacroHealthResponse)
def macro_health() -> MacroHealthResponse:
    cached = _redis_reader.get_cached_json("sd:mlops:health")
    if cached is not None:
        return MacroHealthResponse.model_validate(cached)
    return get_sample_macro_health()
