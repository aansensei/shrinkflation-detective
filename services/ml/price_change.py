"""Will the chain price of a package differ two weeks from now?

One row is a UPC in a week. Features use only that week and earlier ones. The label
compares the chain price two weeks later with the current one. A later week is a
test week only if it was never used for fitting or early stopping.
"""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

from services.package_sizes.dominicks import WeekPrice

HORIZON = 2
CHANGE_TOLERANCE = 0.01
HISTORY = 13
LONG_HISTORY = 26
DISCOUNT = 0.03
USEFUL_SKILL = 0.05
FEATURES = (
    "price", "ounces", "category", "week_of_year", "stores", "sale_share",
    "to_median", "to_max", "weeks_since_change", "recent_changes",
    "long_change_rate", "category_change_share",
)


@dataclass(frozen=True)
class Row:
    upc: str
    week: int
    features: tuple[float, ...]
    discounted: bool
    long_change_rate: float
    changed: int


def _differs(later: float, now: float) -> bool:
    return abs(later / now - 1) > CHANGE_TOLERANCE


def build_rows(
    prices: dict[str, dict[int, WeekPrice]], ounces: dict[str, float], category: int
) -> list[Row]:
    """Rows for every UPC week with enough history and an observed price at the horizon."""
    moved: Counter[int] = Counter()
    compared: Counter[int] = Counter()
    for weeks in prices.values():
        for week, point in weeks.items():
            if week - 1 in weeks:
                compared[week] += 1
                moved[week] += _differs(point.price, weeks[week - 1].price)
    rows = []
    for upc, weeks in prices.items():
        if upc not in ounces:
            continue
        ordered = sorted(weeks)
        changes: list[int] = []
        since = 0
        for index, week in enumerate(ordered):
            if index:
                changed = _differs(weeks[week].price, weeks[ordered[index - 1]].price)
                changes.append(int(changed))
                since = 0 if changed else since + week - ordered[index - 1]
            later = weeks.get(week + HORIZON)
            if index < HISTORY or later is None:
                continue
            now = weeks[week]
            past = sorted(weeks[w].price for w in ordered[index - HISTORY + 1 : index + 1])
            to_median = now.price / past[len(past) // 2]
            to_max = now.price / past[-1]
            long = changes[-LONG_HISTORY:]
            rate = sum(long) / len(long)
            rows.append(Row(
                upc=upc,
                week=week,
                features=(
                    now.price, ounces[upc], float(category), float(week % 52),
                    float(now.stores), now.sale_share, to_median, to_max, float(since),
                    float(sum(changes[-HISTORY:])), rate,
                    moved[week] / compared[week] if compared[week] else 0.0,
                ),
                discounted=to_max < 1 - DISCOUNT,
                long_change_rate=rate,
                changed=int(_differs(later.price, now.price)),
            ))
    return rows


def split_by_week(
    rows: list[Row], validation_start: int, test_start: int
) -> tuple[list[Row], list[Row], list[Row]]:
    """Chronological blocks, leaving out rows whose label reaches into the next block."""
    train = [r for r in rows if r.week + HORIZON < validation_start]
    validation = [
        r for r in rows if validation_start <= r.week and r.week + HORIZON < test_start
    ]
    test = [r for r in rows if r.week >= test_start]
    return train, validation, test


def baselines(history: list[Row], test: list[Row]) -> dict[str, list[float]]:
    """Three forecasts that need no model."""
    overall = sum(r.changed for r in history) / len(history)
    by_discount = {}
    for flag in (False, True):
        group = [r.changed for r in history if r.discounted is flag]
        by_discount[flag] = sum(group) / len(group) if group else overall
    return {
        "base_rate": [overall] * len(test),
        "discount_rule": [by_discount[r.discounted] for r in test],
        "own_history": [r.long_change_rate for r in test],
    }


def brier(labels: list[int], forecast: list[float]) -> float:
    return sum((p - y) ** 2 for y, p in zip(labels, forecast, strict=True)) / len(labels)


def log_loss(labels: list[int], forecast: list[float]) -> float:
    total = 0.0
    for y, p in zip(labels, forecast, strict=True):
        p = min(max(p, 1e-6), 1 - 1e-6)
        total -= math.log(p if y else 1 - p)
    return total / len(labels)


def average_precision(labels: list[int], forecast: list[float]) -> float:
    """Area under the precision recall steps, with tied forecasts taken together."""
    groups: dict[float, list[int]] = defaultdict(list)
    for y, p in zip(labels, forecast, strict=True):
        groups[p].append(y)
    positives = sum(labels)
    hits = seen = 0
    area = 0.0
    for score in sorted(groups, reverse=True):
        found = sum(groups[score])
        hits += found
        seen += len(groups[score])
        area += found / positives * hits / seen
    return area


def skill_interval(
    rows: list[Row], model: list[float], reference: list[float],
    *, replicates: int = 1000, seed: int = 42,
) -> tuple[float, float]:
    """95 percent interval for Brier skill, resampling whole test weeks."""
    weeks: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for row, p, q in zip(rows, model, reference, strict=True):
        weeks[row.week][0] += (p - row.changed) ** 2
        weeks[row.week][1] += (q - row.changed) ** 2
    blocks = list(weeks.values())
    rng = random.Random(seed)
    draws = []
    for _ in range(replicates):
        sample = rng.choices(blocks, k=len(blocks))
        draws.append(1 - sum(b[0] for b in sample) / sum(b[1] for b in sample))
    draws.sort()
    return draws[int(0.025 * replicates)], draws[int(0.975 * replicates) - 1]


def evaluate(rows: list[Row], validation_start: int, test_start: int) -> dict[str, Any]:
    """Fit on the early weeks, stop on the middle ones, score once on the late ones.

    The model counts as useful only if its Brier skill over the best baseline on the
    test weeks reaches USEFUL_SKILL.
    """
    import lightgbm as lgb
    import numpy as np

    train, validation, test = split_by_week(rows, validation_start, test_start)
    if not (train and validation and test):
        raise ValueError("Every time block needs rows")

    def matrix(block: list[Row]) -> Any:
        return np.asarray([r.features for r in block], dtype=float)

    labels = [r.changed for r in test]
    fit = lgb.Dataset(matrix(train), [r.changed for r in train], feature_name=list(FEATURES))
    stop = lgb.Dataset(matrix(validation), [r.changed for r in validation], reference=fit)
    model = lgb.train(
        {
            "objective": "binary", "learning_rate": 0.05, "num_leaves": 63,
            "min_data_in_leaf": 200, "seed": 42, "deterministic": True,
            "force_col_wise": True, "verbosity": -1,
        },
        fit,
        num_boost_round=2000,
        valid_sets=[stop],
        callbacks=[lgb.early_stopping(100, verbose=False)],
    )
    forecasts = {"lightgbm": [float(p) for p in model.predict(matrix(test))]}
    forecasts |= baselines(train + validation, test)
    scores = {
        name: {
            "brier": brier(labels, forecast),
            "log_loss": log_loss(labels, forecast),
            "average_precision": average_precision(labels, forecast),
        }
        for name, forecast in forecasts.items()
    }
    best = min((n for n in forecasts if n != "lightgbm"), key=lambda n: scores[n]["brier"])
    skill = 1 - scores["lightgbm"]["brier"] / scores[best]["brier"]
    low, high = skill_interval(test, forecasts["lightgbm"], forecasts[best])
    gain = model.feature_importance(importance_type="gain")
    total_gain = float(sum(gain)) or 1.0
    return {
        "rows": {"train": len(train), "validation": len(validation), "test": len(test)},
        "weeks": {
            "train": [min(r.week for r in train), max(r.week for r in train)],
            "validation": [validation_start, max(r.week for r in validation)],
            "test": [test_start, max(r.week for r in test)],
        },
        "test_change_rate": sum(labels) / len(labels),
        "rounds": model.best_iteration,
        "scores": scores,
        "best_baseline": best,
        "brier_skill_over_best_baseline": skill,
        "brier_skill_interval": [low, high],
        "useful_threshold": USEFUL_SKILL,
        "useful": skill >= USEFUL_SKILL,
        "feature_gain_share": {
            name: round(float(value) / total_gain, 3)
            for name, value in sorted(zip(FEATURES, gain, strict=True), key=lambda i: -i[1])
        },
    }
