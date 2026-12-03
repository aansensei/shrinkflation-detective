"""Compare synthetic holdout quantiles against an interval around the last known price."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime
from typing import Any

from services.ml.train import QUANTILES, TrainingObservation, pinball_loss


def rolling_holdout(
    rows: list[TrainingObservation],
    predictions: dict[float, list[float]],
    model_adjustment: float,
    baseline_radius: float,
    *,
    origin_window: int = 7,
) -> dict[str, Any]:
    """Report both methods on identical target rows and rolling origin dates."""
    if not rows or origin_window < 1 or not math.isfinite(model_adjustment):
        raise ValueError("A usable holdout and finite model adjustment are required")
    if not math.isfinite(baseline_radius) or baseline_radius < 0:
        raise ValueError("The baseline interval radius must be finite and nonnegative")
    if any(row.last_value is None for row in rows):
        raise ValueError("Held-out rows require a point-in-time last price")
    by_origin: dict[datetime, list[int]] = defaultdict(list)
    for i, row in enumerate(rows):
        by_origin[row.as_of_utc].append(i)

    def metrics(indices: list[int]) -> dict[str, Any]:
        targets = [rows[i].target for i in indices]
        last = [float(rows[i].last_value or 0) for i in indices]
        raw = {q: [predictions[q][i] for i in indices] for q in QUANTILES}
        model_cover = sum(
            min(low, high) - model_adjustment <= y <= max(low, high) + model_adjustment
            for y, low, high in zip(targets, raw[0.10], raw[0.90], strict=True)
        ) / len(indices)
        naive_cover = sum(
            abs(y - baseline) <= baseline_radius
            for y, baseline in zip(targets, last, strict=True)
        ) / len(indices)
        return {
            "observations": len(indices),
            "model": {"coverage": model_cover,
                      "pinball": {str(q): pinball_loss(targets, raw[q], q) for q in QUANTILES}},
            "last_value": {"coverage": naive_cover,
                           "pinball": {str(q): pinball_loss(targets, last, q) for q in QUANTILES}},
        }

    origins = sorted(by_origin)
    windows = []
    for end in range(origin_window, len(origins) + 1):
        window = origins[end - origin_window:end]
        windows.append({
            "first_origin": window[0].isoformat(), "last_origin": window[-1].isoformat(),
            **metrics([i for origin in window for i in by_origin[origin]]),
        })
    return {"is_synthetic": True, "baseline_interval_radius": baseline_radius,
            "origin_window": origin_window, "overall": metrics(list(range(len(rows)))),
            "windows": windows}
