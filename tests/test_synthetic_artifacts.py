"""Local synthetic previews are typed, explicitly labeled and time limited."""

from datetime import UTC, datetime, timedelta

import pytest

from services.api.forecast_routes import ForecastArtifact, forecast_for_product, model_health_status
from services.api.local_artifacts import LocalSyntheticArtifactReader
from services.ml.cqr import ConformalInterval
from services.ml.monitoring import ModelHealthReport
from services.ml.synthetic_artifacts import write_synthetic_forecast, write_synthetic_health
from services.ml.synthetic_backtest import rolling_holdout
from services.ml.synthetic_bridge import build_training_rows

NOW = datetime(2026, 12, 3, tzinfo=UTC)


def test_local_forecast_and_health_use_same_validated_reader_contract(tmp_path):
    artifact = ForecastArtifact(
        product_id="../fixture", model_version="synthetic-v1", forecast_at=NOW,
        target_at=NOW + timedelta(days=14), currency="USD", base_unit="g", is_sample=True,
        interval=ConformalInterval(1, 2, 3, 0.1, 0.8),
    )
    write_synthetic_forecast(tmp_path, artifact)
    report = ModelHealthReport("synthetic-v1", NOW, 0.1, 0.8, 0.7, 0.9, False, None, [], 20, True)
    write_synthetic_health(tmp_path, report)
    reader = LocalSyntheticArtifactReader(tmp_path, lambda: NOW)
    forecast = forecast_for_product("../fixture", reader, as_of=NOW)
    assert forecast.forecast == artifact and forecast.reason_code == "synthetic_artifact"
    assert model_health_status(reader, as_of=NOW).reason_code == "synthetic_artifact"
    assert len(list(tmp_path.glob("*.json"))) == 2
    expired = LocalSyntheticArtifactReader(tmp_path, lambda: NOW + timedelta(days=14))
    assert forecast_for_product("../fixture", expired, as_of=NOW).status == "not_ready"
    assert model_health_status(expired, as_of=NOW).status == "not_ready"
    with pytest.raises(ValueError, match="sample data"):
        write_synthetic_forecast(tmp_path, artifact.model_copy(update={"is_sample": False}))


def test_rolling_backtest_compares_equal_rows_and_reports_window_average():
    source = [{
        "is_synthetic": True, "region": "synthetic", "external_sku": "fixture",
        "observed_at": (NOW + timedelta(days=day)).isoformat(),
        "shelf_price": 10 if day < 44 else 15, "weight_raw": "100 g",
    } for day in range(46)]
    rows = build_training_rows(source, base_unit="g")
    report = rolling_holdout(
        rows, {0.10: [0.12, 0.13], 0.50: [0.15, 0.15], 0.90: [0.18, 0.16]},
        model_adjustment=0, baseline_radius=0.02, origin_window=1,
    )
    assert report["is_synthetic"] and len(report["windows"]) == 2
    assert report["overall"]["model"]["coverage"] == 1
    assert report["overall"]["last_value"]["coverage"] == 0
    assert report["overall"]["last_value"]["pinball"]["0.5"] == pytest.approx(0.025)
