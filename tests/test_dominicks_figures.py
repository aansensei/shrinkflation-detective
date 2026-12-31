"""The Dominick's study states the figures its artifacts hold."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    return json.loads((ROOT / "docs/evidence" / name).read_text("utf-8"))


def test_document_matches_artifacts():
    text = (ROOT / "docs/DOMINICKS.md").read_text("utf-8")
    pairs = load("dominicks_downsizes.json")
    model = load("dominicks_price_change.json")
    scores = model["scores"]
    low, high = model["brier_skill_interval"]
    for expected in (
        f"Among {pairs['products_with_weight']:,} products",
        f"{pairs['found']} pairs meet the rule",
        f"rose in {pairs['unit_price_up']} of them",
        f"{model['rows']['test']:,} rows",
        f"{100 * model['test_change_rate']:.1f} percent of them",
        f"by {100 * model['brier_skill_over_best_baseline']:.1f} percent",
        f"interval {100 * low:.1f} to {100 * high:.1f}",
        f"| LightGBM | {scores['lightgbm']['brier']:.3f} |",
        f"| {scores['discount_rule']['brier']:.3f} |",
        f"| {scores['own_history']['brier']:.3f} |",
        f"| {scores['base_rate']['brier']:.3f} |",
    ):
        assert expected in text
