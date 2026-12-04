"""Convert deterministic fictional shelf observations into temporal training rows."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path
from typing import Any, Literal

from services.ml.features import RetailFeatureObservation, build_feature_frame
from services.ml.macro_bridge.interface import MacroObservation, ensure_utc
from services.ml.train import TrainingObservation
from services.streaming.unit_normalizer import normalize

BaseUnit = Literal["g", "ml", "ct"]


class _NoMacroEvidence:
    def get_asof(self, series_id: str, forecast_time: datetime) -> list[MacroObservation]:
        return []


class _History:
    def __init__(self, rows: list[RetailFeatureObservation]) -> None:
        self.rows = rows

    def price_history(
        self, product_id: str, forecast_time: datetime
    ) -> list[RetailFeatureObservation]:
        return self.rows

    def reprice_count(self, product_id: str, forecast_time: datetime) -> None:
        return None


def build_training_rows(
    events: Iterable[dict[str, Any]], *, base_unit: BaseUnit
) -> list[TrainingObservation]:
    """Use only known feature prices and exact future labels, one currency and basis."""
    cohorts: dict[str, dict[datetime, RetailFeatureObservation]] = defaultdict(dict)
    for event in events:
        if event.get("is_synthetic") is not True or event.get("region") != "synthetic":
            raise ValueError("All input events must belong to the fictional corpus")
        if event.get("currency", "USD") != "USD":
            raise ValueError("The deterministic corpus is priced in simulated USD")
        sku = event["external_sku"]
        if not isinstance(sku, str) or not sku:
            raise ValueError("Synthetic events require a SKU")
        observed = ensure_utc(datetime.fromisoformat(event["observed_at"]))
        available = ensure_utc(datetime.fromisoformat(event.get("available_at",
                                                                  event["observed_at"])))
        if observed != observed.replace(hour=0, minute=0, second=0, microsecond=0):
            raise ValueError("Synthetic events must be dated at UTC midnight")
        if available < observed:
            raise ValueError("A price cannot become available before it was observed")
        price = float(event["shelf_price"])
        measured = normalize(event["weight_raw"], price)
        size = measured.weight_normalized
        if size is None or size <= 0 or not isfinite(price) or price <= 0:
            raise ValueError("Synthetic prices and quantities must be positive")
        if measured.base_unit != base_unit:
            continue
        row = RetailFeatureObservation(sku, observed, available, price / size, size, base_unit)
        if observed in cohorts[sku] and cohorts[sku][observed] != row:
            raise ValueError("Conflicting synthetic observations for the same SKU and date")
        cohorts[sku][observed] = row

    results = []
    lookback = timedelta(days=30)
    for sku, observations in cohorts.items():
        for origin, current in sorted(observations.items()):
            target = observations.get(origin + timedelta(days=14))
            if target is None:
                continue
            history = [observations[day] for offset in range(1, lookback.days + 1)
                       if (day := origin - timedelta(days=offset)) in observations]
            features = build_feature_frame(
                [sku], origin, _NoMacroEvidence(), store=_History(history)
            )
            if features:
                last_value = (current.unit_price if current.available_at <= origin
                              else history[0].unit_price)
                results.append(TrainingObservation(
                    **asdict(features[0]), target_at=target.observed_at,
                    target_available_at=target.available_at, target=target.unit_price,
                    currency="USD", base_unit=base_unit, is_synthetic=True, last_value=last_value,
                ))
    return sorted(results, key=lambda row: (row.as_of_utc, row.product_id))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path, help="Corpus directory containing events.jsonl")
    parser.add_argument("--unit", choices=("g", "ml", "ct"), default="g")
    args = parser.parse_args()
    manifest = json.loads((args.corpus / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("is_synthetic") is not True:
        parser.error("Corpus manifest must label the source synthetic")
    with (args.corpus / "events.jsonl").open(encoding="utf-8") as source:
        rows = build_training_rows((json.loads(line) for line in source if line.strip()),
                                   base_unit=args.unit)
    if not rows:
        parser.error("No training rows with complete history and exact 14-day targets")

    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ModuleNotFoundError:
        parser.error(
            'Parquet output requires pyarrow. Use a Python 3.11 environment and '
            'python -m pip install -e ".[api,ml]".'
        )

    output = Path("data/synthetic/training") / f"{args.corpus.resolve().name}-{args.unit}.parquet"
    output.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist([row.model_dump(mode="python") for row in rows])
    pq.write_table(table, output)
    print(f"Synthetic rows: {len(rows)}. Output: {output.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
