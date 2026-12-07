"""Reject malformed producer artifacts and preserve the pilot's unavailable gates."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from services.ml.matching.schema import MatchingQueueArtifact, QueueUnavailablePayload

PREVIEW = Path("services/ml/matching/sample_queue_preview.v1.json")


def test_generated_pilot_preview_has_no_deployment_probability_or_precision_bound() -> None:
    artifact = MatchingQueueArtifact.model_validate_json(PREVIEW.read_text(encoding="utf-8"))
    assert artifact.gate_status == "shadow_only"
    assert artifact.probability_calibrated is False
    assert artifact.evaluation_summary.high_priority_lcb_95 is None
    assert all(item.calibrated_probability is None for item in artifact.items)
    status = QueueUnavailablePayload.model_validate_json(
        Path("apps/web/public/matching-queue.json").read_text(encoding="utf-8")
    )
    assert status.availability == "unavailable"


@pytest.mark.parametrize("corruption", ["metrics", "probability", "identity", "rank", "expiry"])
def test_producer_artifact_rejects_contract_violations(corruption: str) -> None:
    value = json.loads(PREVIEW.read_text(encoding="utf-8"))
    if corruption == "metrics":
        value["evaluation_summary"] = {}
    elif corruption == "probability":
        value["items"][0]["calibrated_probability"] = 0.9
    elif corruption == "identity":
        value["items"][0]["pair_id"] = "1::2"
    elif corruption == "rank":
        value["items"][1]["rank"] = value["items"][0]["rank"]
    else:
        value["expires_at"] = value["generated_at"]
    with pytest.raises(ValidationError):
        MatchingQueueArtifact.model_validate(value)
