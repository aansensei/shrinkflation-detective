"""Native CLI checks keep missing dependencies and measured health explicit."""

import json
import sys
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from scripts import run_synthetic_ml as runner
from services.api.forecast_routes import model_health_status
from services.api.local_artifacts import LocalSyntheticArtifactReader
from services.ml import synthetic_bridge
from services.ml.monitoring import DriftResult, ModelHealthReport, wilson_interval
from services.ml.shap import ShapAttribution
from services.ml.synthetic_artifacts import write_synthetic_health
from services.ml.train import FEATURE_NAMES, TrainingResult

START = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize("missing", [("pyarrow", "evidently"), ("evidently",), ("fastapi",)])
def test_native_runner_reports_missing_dependencies_before_training(
    tmp_path, monkeypatch, capsys, missing,
):
    table = tmp_path / "fixture.parquet"
    table.touch()
    monkeypatch.setattr(sys, "argv", ["run_synthetic_ml", str(table)])
    monkeypatch.setattr(runner, "find_spec", lambda name: None if name in missing else object(),
                        raising=False)
    monkeypatch.setitem(sys.modules, "pyarrow", None)
    with pytest.raises(SystemExit) as stopped:
        runner.main()
    assert stopped.value.code == 2
    error = capsys.readouterr().err
    assert all(name in error for name in missing) and "Python 3.11" in error
    assert ".[api,ml]" in error
    assert not (tmp_path / "mlruns").exists()


def test_bridge_reports_missing_parquet_dependency(tmp_path, monkeypatch, capsys):
    (tmp_path / "manifest.json").write_text('{"is_synthetic": true}', encoding="utf-8")
    events = [{
        "is_synthetic": True, "region": "synthetic", "external_sku": "fixture",
        "observed_at": (START + timedelta(days=day)).isoformat(),
        "shelf_price": 10, "weight_raw": "100 g",
    } for day in range(45)]
    (tmp_path / "events.jsonl").write_text(
        "\n".join(json.dumps(event) for event in events), encoding="utf-8",
    )
    monkeypatch.setattr(sys, "argv", ["synthetic_bridge", str(tmp_path)])
    monkeypatch.setitem(sys.modules, "pyarrow", None)
    with pytest.raises(SystemExit) as stopped:
        synthetic_bridge.main()
    assert stopped.value.code == 2
    error = capsys.readouterr().err
    assert "pyarrow" in error and "Python 3.11" in error and ".[api,ml]" in error


@pytest.mark.parametrize("drift", [DriftResult(True, ("lag_7d",)), None])
def test_native_drift_result_reaches_the_served_synthetic_health(
    tmp_path, monkeypatch, capsys, drift,
):
    table = tmp_path / "fixture.parquet"
    table.touch()
    rows = [dict(
        product_id="fixture", as_of_utc=START + timedelta(days=day),
        target_at=START + timedelta(days=day + 14),
        target_available_at=START + timedelta(days=day + 15),
        target=1, currency="USD", base_unit="g", is_synthetic=True,
        **dict.fromkeys(FEATURE_NAMES, 1),
    ) for day in range(160)]
    parquet = SimpleNamespace(read_table=lambda _: SimpleNamespace(to_pylist=lambda: rows))
    monkeypatch.setitem(sys.modules, "pyarrow", SimpleNamespace(parquet=parquet))
    monkeypatch.setitem(sys.modules, "pyarrow.parquet", parquet)
    monkeypatch.setattr(runner, "find_spec", lambda name: object(), raising=False)
    monkeypatch.setattr(sys, "argv", ["run_synthetic_ml", str(table)])
    monkeypatch.chdir(tmp_path)
    evaluated = rows[-1]["target_available_at"]
    low, high = wilson_interval(14, 14)

    def train(path, *, report_dir, **kwargs):
        write_synthetic_health(report_dir, ModelHealthReport(
            "fixture-run", evaluated, 0.1, 1.0, low, high, False, None, [], 14, True,
        ))
        return TrainingResult("fixture-run", "fixture-run", 0.1, {0.5: 0.1}, {}, 0, 1, 14,
                              "fixture:model")

    class Detector:
        def evaluate(self, reference, current):
            assert len(reference) == len(current) == 14
            assert all("observed_target" in row for row in current)
            return drift

    monkeypatch.setattr(runner, "train_quantile_lightgbm", train)
    monkeypatch.setattr(runner, "explain_unit_price_treeshap",
                        lambda *args: ShapAttribution(1, 0, 0, 0, 1))
    monkeypatch.setattr(runner, "EvidentlyDriftDetector", Detector)
    assert runner.main() == 0
    directory = tmp_path / "data/synthetic/model-preview"
    summary = json.loads((directory / "native-run.json").read_text(encoding="utf-8"))
    assert summary["is_synthetic"] and summary["treeshap_additivity_error"] == 0
    reader = LocalSyntheticArtifactReader(directory, lambda: evaluated)
    report = model_health_status(reader, as_of=evaluated).report
    assert report is not None and report.is_synthetic
    assert report.evaluated_at_utc == evaluated and report.evaluation_count == 14
    assert report.data_drift_detected == (None if drift is None else True)
    assert report.drifted_features == ([] if drift is None else ["lag_7d"])
    capsys.readouterr()
