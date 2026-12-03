"""Generate the artifact web contract from API models and deterministic examples."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from services.api.forecast_routes import (
    ForecastArtifact,
    ForecastResponse,
    ModelHealthResponse,
)
from services.ml.cqr import ConformalInterval
from services.ml.monitoring import ModelHealthReport


def render_contract() -> str:
    """Render the same schemas that are returned through FastAPI."""
    origin = datetime(2026, 1, 1, tzinfo=UTC)
    sections = [
        "# Web artifact contract",
        "",
        "Generated with `python -m scripts.render_web_contract`.",
        "",
        "Both endpoints return HTTP 200 for application readiness states. Use reason_code",
        "for localization. The message field is a human-readable fallback. All numbers",
        "below are invented contract examples. A false sample flag illustrates the",
        "production response shape and does not assert a production artifact exists.",
        "",
        "| Reason code | Meaning |",
        "| --- | --- |",
        "| artifact_available | A validated artifact can be displayed. |",
        "| synthetic_artifact | A validated fictional artifact needs a visible sample label. |",
        "| artifact_missing | No artifact was supplied. |",
        "| artifact_invalid | An artifact failed validation. |",
        "| artifact_not_yet_available | The artifact issue time is after the current time. |",
        "| artifact_expired | The artifact is past its validity window. |",
    ]
    for endpoint, model, field in (
        ("GET /api/v1/forecasts/{product_id}", ForecastResponse, "forecast"),
        ("GET /api/v1/model/health", ModelHealthResponse, "report"),
    ):
        sections += ["", f"## {endpoint}", "", "### Schema", "", "```json",
                     json.dumps(model.model_json_schema(), indent=2), "```"]
        for label, sample in (("Ready", False), ("Synthetic", True), ("Not ready", None)):
            payload = None
            common = {"product_id": "fixture-001"} if field == "forecast" else {}
            if sample is not None:
                if field == "forecast":
                    payload = ForecastArtifact(
                        product_id="fixture-001", model_version="example-v1",
                        forecast_at=origin, target_at=origin + timedelta(days=14),
                        currency="USD", base_unit="g", is_sample=sample,
                        interval=ConformalInterval(0.02, 0.03, 0.04, 0.001, 0.8),
                    )
                else:
                    payload = ModelHealthReport(
                        "example-v1", origin, 0.003, 0.8, 0.7, 0.88, False, None,
                        [], 100, sample,
                    )
            state = "not_ready" if sample is None else "ready"
            reason = ("artifact_missing" if sample is None else
                      "synthetic_artifact" if sample else "artifact_available")
            response = model.model_validate({
                "status": state, "reason_code": reason, field: payload, **common,
                "message": "Artifact unavailable." if payload is None else "Artifact available.",
            })
            sections += ["", f"### {label}", "", "```json",
                         response.model_dump_json(indent=2), "```"]
    return "\n".join(sections) + "\n"


if __name__ == "__main__":
    Path("docs/WEB_CONTRACT.md").write_text(render_contract(), encoding="utf-8")
