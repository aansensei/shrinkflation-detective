"""Typed routes validate cached artifacts and never manufacture production forecasts."""

import json
import re
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.render_web_contract import render_contract
from services.api.forecast_routes import (
    ForecastResponse,
    ModelHealthResponse,
    forecast_for_product,
    model_health_status,
)
from services.ml.cqr import ConformalInterval
from services.ml.monitoring import ModelHealthReport

NOW = datetime(2026, 12, 3, tzinfo=UTC)


class Cache:
    def __init__(self, payload):
        self.payload = payload

    def get_cached_json(self, key):
        return self.payload


def forecast(**changes):
    return {
        "product_id": "fictional", "model_version": "fixture-v1",
        "forecast_at": NOW, "target_at": NOW + timedelta(days=14),
        "currency": "USD", "base_unit": "g", "is_sample": True,
        "interval": asdict(ConformalInterval(1, 2, 3, 0, 0.8)), **changes,
    }


def test_forecast_cache_is_typed_and_missing_state_is_explicit():
    missing = forecast_for_product("fictional", Cache(None), as_of=NOW)
    assert (missing.status, missing.reason_code) == ("not_ready", "artifact_missing")
    response = forecast_for_product("fictional", Cache(forecast()), as_of=NOW)
    assert response.status == "ready" and response.forecast.is_sample
    assert response.reason_code == "synthetic_artifact"
    assert response.forecast.interval.p50 == 2


def test_invalid_crossed_wrong_product_future_and_expired_forecasts_are_not_served():
    payloads = [
        forecast(product_id="another"), forecast(target_at=NOW + timedelta(days=15)),
        forecast(interval=asdict(ConformalInterval(3, 2, 1, 0, 0.8))),
        forecast(forecast_at=NOW + timedelta(days=1), target_at=NOW + timedelta(days=15)),
        forecast(forecast_at=NOW - timedelta(days=15), target_at=NOW - timedelta(days=1)),
    ]
    reasons = ["artifact_invalid"] * 3 + ["artifact_not_yet_available", "artifact_expired"]
    for payload, reason in zip(payloads, reasons, strict=True):
        response = forecast_for_product("fictional", Cache(payload), as_of=NOW)
        assert (response.status, response.reason_code) == ("not_ready", reason)


def test_health_preserves_unknown_drift_and_empty_health_is_not_healthy():
    assert model_health_status(Cache(None), as_of=NOW).status == "not_ready"
    report = ModelHealthReport("fixture-v1", NOW, 0.1, 0.8, 0.7, 0.9,
                               False, None, [], 100, True)
    response = model_health_status(Cache(asdict(report)), as_of=NOW)
    assert response.status == "ready" and response.report.is_synthetic
    assert response.report.data_drift_detected is None
    invalid = {**asdict(report), "empirical_coverage": 2}
    assert model_health_status(Cache(invalid), as_of=NOW).status == "not_ready"


def test_openapi_exposes_typed_forecast_and_model_health_routes():
    from services.api.main import app

    spec = app.openapi()
    forecast_route = spec["paths"]["/api/v1/forecasts/{product_id}"]["get"]
    assert forecast_route["responses"]["200"]["content"]["application/json"]["schema"]
    assert "/api/v1/model/health" in spec["paths"]


def test_documented_examples_validate_and_schemas_match():
    contract = Path("docs/WEB_CONTRACT.md").read_text(encoding="utf-8")
    assert contract == render_contract()
    blocks = re.findall(r"```json\n(.*?)\n```", contract, re.S)
    assert len(blocks) == 8
    for model, start in ((ForecastResponse, 0), (ModelHealthResponse, 4)):
        assert json.loads(blocks[start]) == model.model_json_schema()
        examples = [model.model_validate_json(block) for block in blocks[start + 1:start + 4]]
        assert [example.reason_code for example in examples] == [
            "artifact_available", "synthetic_artifact", "artifact_missing",
        ]
