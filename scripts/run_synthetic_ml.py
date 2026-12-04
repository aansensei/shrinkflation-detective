"""Run the native synthetic pipeline and write evaluation evidence locally."""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict
from importlib.util import find_spec
from pathlib import Path

from services.ml.features import ProductFeatureVector
from services.ml.monitoring import EvidentlyDriftDetector, ModelHealthReport, wilson_interval
from services.ml.shap import explain_unit_price_treeshap
from services.ml.train import (
    FEATURE_NAMES,
    TrainingClock,
    TrainingObservation,
    reserve_evaluation_windows,
    train_quantile_lightgbm,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table", type=Path)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--splits", type=int, default=3)
    args = parser.parse_args()

    required = ("pyarrow", "lightgbm", "optuna", "mlflow", "evidently", "numpy", "pandas",
                "fastapi", "redis")
    missing = [name for name in required if find_spec(name) is None]
    if missing:
        parser.error(
            "Native dependencies missing: " + ", ".join(missing)
            + '. Use a Python 3.11 environment and python -m pip install -e ".[api,ml]".'
        )

    import pyarrow.parquet as pq

    directory = Path("data/synthetic/model-preview")
    training = train_quantile_lightgbm(
        str(args.table), n_trials=args.trials, n_splits=args.splits, report_dir=directory,
    )
    rows = sorted((TrainingObservation.model_validate(row)
                   for row in pq.read_table(args.table).to_pylist()),
                  key=lambda row: row.as_of_utc)
    clocks = [TrainingClock(row.as_of_utc, row.target_at, row.target_available_at) for row in rows]
    _, calibration, holdout = reserve_evaluation_windows(clocks)
    row = rows[holdout[0]]
    features = ProductFeatureVector(
        product_id=row.product_id, as_of_utc=row.as_of_utc,
        **{name: getattr(row, name) for name in FEATURE_NAMES},
    )
    attribution = explain_unit_price_treeshap(training.median_model_uri, features)
    error = abs(math.fsum((attribution.base_value, attribution.macro_cost_push,
                          attribution.package_shrinkage,
                          attribution.retailer_repricing_seasonality))
                - attribution.predicted_unit_price)

    def numeric_rows(indices: list[int]) -> list[dict[str, float | None]]:
        return [
            {**{name: getattr(rows[i], name) for name in FEATURE_NAMES},
             "observed_target": rows[i].target} for i in indices
        ]

    drift = EvidentlyDriftDetector().evaluate(numeric_rows(calibration), numeric_rows(holdout))
    from services.ml.synthetic_artifacts import write_synthetic_health

    count = training.holdout_count
    low, high = wilson_interval(round(training.holdout_coverage * count), count)
    write_synthetic_health(directory, ModelHealthReport(
        training.model_version, max(rows[i].target_available_at for i in holdout),
        training.mean_pinball_loss, training.holdout_coverage, low, high, high < 0.8,
        None if drift is None else drift.detected,
        [] if drift is None else list(drift.features), count, True,
    ))
    summary = {
        "is_synthetic": True, "training": asdict(training), "treeshap_additivity_error": error,
        "drift": asdict(drift) if drift is not None else None,
    }
    report = json.dumps(summary, allow_nan=False, indent=2) + "\n"
    (directory / "native-run.json").write_text(report, encoding="utf-8")
    print(report, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
