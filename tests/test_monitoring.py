"""Coverage health uses observed outcomes and keeps absent drift results unknown."""

import json
from datetime import UTC, datetime, timedelta
from statistics import NormalDist

import pytest

from services.ml.monitoring import (
    DriftResult,
    EvidentlyDriftDetector,
    evaluate_model_health,
    wilson_interval,
)

NOW = datetime(2026, 12, 3, tzinfo=UTC)


def test_wilson_matches_closed_form_and_boundaries():
    confidence = 2 * NormalDist().cdf(2) - 1
    low, high = wilson_interval(5, 10, confidence=confidence)
    assert low == pytest.approx(0.5 - (0.14 ** 0.5) / 1.4)
    assert high == pytest.approx(0.5 + (0.14 ** 0.5) / 1.4)
    assert wilson_interval(0, 10)[0] == pytest.approx(0)
    assert wilson_interval(10, 10)[1] == pytest.approx(1)


def dataset(path, targets):
    path.write_text("\n".join(json.dumps({
        "model_version": "fixture-v1", "forecast_at": (NOW - timedelta(days=15)).isoformat(),
        "target_at": (NOW - timedelta(days=1)).isoformat(), "target_available_at": NOW.isoformat(),
        "target": y, "p10": 1, "p50": 2, "p90": 3, "features": {"lag_7d": 2},
        "currency": "USD", "base_unit": "g", "is_synthetic": True,
    }) for y in targets) + "\n")


def test_health_uses_coverage_upper_bound_for_alert_and_does_not_fake_drift(tmp_path):
    reference, current = tmp_path / "reference.jsonl", tmp_path / "current.jsonl"
    dataset(reference, [2] * 10)
    dataset(current, [4] * 100)
    report = evaluate_model_health(str(reference), str(current), "fixture-v1", evaluated_at=NOW)
    assert report.empirical_coverage == 0 and report.coverage_alert
    assert report.data_drift_detected is None and report.drifted_features == []
    assert report.evaluation_count == 100 and report.is_synthetic


def test_drift_detector_is_injected_after_wilson_evaluation(tmp_path):
    reference, current = tmp_path / "reference.jsonl", tmp_path / "current.jsonl"
    dataset(reference, [2] * 10)
    dataset(current, [2] * 10)

    class Detector:
        def evaluate(self, reference, current):
            assert len(reference) == len(current) == 10
            return DriftResult(True, ("lag_7d",))

    report = evaluate_model_health(str(reference), str(current), "fixture-v1",
                                   evaluated_at=NOW, drift_detector=Detector())
    assert report.data_drift_detected is True and report.drifted_features == ["lag_7d"]
    assert report.empirical_coverage == 1 and not report.coverage_alert


def test_unavailable_targets_and_mixed_model_versions_are_rejected(tmp_path):
    reference, current = tmp_path / "reference.jsonl", tmp_path / "current.jsonl"
    dataset(reference, [2])
    dataset(current, [2])
    with pytest.raises(ValueError, match="available"):
        evaluate_model_health(str(reference), str(current), "fixture-v1",
                              evaluated_at=NOW - timedelta(hours=1))
    with pytest.raises(ValueError, match="model"):
        evaluate_model_health(str(reference), str(current), "another-model", evaluated_at=NOW)


@pytest.mark.parametrize("successes,total", [(0, 0), (-1, 10), (11, 10), (True, 10)])
def test_invalid_coverage_counts_fail(successes, total):
    with pytest.raises(ValueError):
        wilson_interval(successes, total)


def test_evidently_adapter_excludes_unobservable_columns_and_reports_target_drift():
    class Detector(EvidentlyDriftDetector):
        def _report(self, reference, current, columns):
            assert columns == ["lag_7d", "observed_target"]
            return {"metrics": [
                {"metric": "DatasetDriftMetric", "result": {"dataset_drift": True}},
                {"metric": "DataDriftTable", "result": {"drift_by_columns": {
                    "lag_7d": {"drift_detected": False},
                    "observed_target": {"drift_detected": True},
                }}},
            ]}

    reference = [{"lag_7d": 1, "observed_target": 1, "missing": None}]
    current = [{"lag_7d": 1, "observed_target": 9, "missing": None}]
    assert Detector().evaluate(reference, current) == DriftResult(True, ("observed_target",))
    assert Detector().evaluate([{"missing": None}], [{"missing": 1}]) is None
