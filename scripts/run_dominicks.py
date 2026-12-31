"""Find downsizes and score the two week price change model on local Dominick's files.

Run from the repository root with the movement zips and UPC tables in data/dominicks/:

    python scripts/run_dominicks.py
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from string import capwords
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.ml.price_change import build_rows, evaluate  # noqa: E402
from services.package_sizes.dominicks import (  # noqa: E402
    Downsize,
    WeekPrice,
    find_downsizes,
    read_products,
    read_weekly_prices,
)

CATEGORIES = {"cer": "cereals", "coo": "cookies", "fre": "frozen entrees"}
VALIDATION_START, TEST_START = 289, 341
CHART_WEEKS = 26
WEEK_ONE = date(1989, 9, 14)
SOURCE = (
    "Dominick's data, James M. Kilts Center, University of Chicago Booth School of "
    "Business. Academic research only."
)


def example(category: str, found: Downsize, prices: dict[str, dict[int, WeekPrice]]) -> dict:
    """One downsize with the regular unit price around the switch."""
    points = []
    for product, weeks in (
        (found.old, range(found.switch_week - CHART_WEEKS, found.switch_week)),
        (found.new, range(found.switch_week, found.switch_week + CHART_WEEKS)),
    ):
        for week in weeks:
            price = prices[product.upc].get(week)
            if price and price.regular_price is not None:
                points.append([week, round(price.regular_price / product.ounces, 4)])
    return {
        "category": category,
        "description": found.old.description,
        "old_upc": found.old.upc,
        "new_upc": found.new.upc,
        "old_ounces": found.old.ounces,
        "new_ounces": found.new.ounces,
        "old_price": round(found.old_price, 2),
        "new_price": round(found.new_price, 2),
        "size_change_pct": round(100 * found.size_change, 1),
        "unit_price_change_pct": round(100 * found.unit_price_change, 1),
        "switch_week": found.switch_week,
        "unit_price_by_week": points,
    }


def week_start(week: int) -> date:
    """Calendar start of a database week, from the decode table in the data manual."""
    return WEEK_ONE + timedelta(weeks=week - 1)


def chart_svg(found: dict) -> str:
    """Price per ounce around one downsize, one line for each package size."""
    points, switch = found["unit_price_by_week"], found["switch_week"]
    first, last = points[0][0], points[-1][0]
    top = max(value for _, value in points) * 1.2

    def x(week: int) -> float:
        return 70 + 560 * (week - first) / max(last - first, 1)

    def y(value: float) -> float:
        return 300 - 230 * value / top

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 660 370" '
        'font-family="sans-serif" font-size="13" fill="#1d1d1f">',
        '<rect width="660" height="370" fill="#ffffff"/>',
        f'<text x="20" y="28" font-size="16">{escape(found["description"])}: '
        f'USD per ounce, {found["old_ounces"]:g} oz then {found["new_ounces"]:g} oz</text>',
    ]
    for step in range(5):
        value = top * step / 4
        parts.append(f'<path d="M70 {y(value):.1f}H630" stroke="#e3e3e6"/>')
        parts.append(f'<text x="62" y="{y(value) + 4:.1f}" text-anchor="end">{value:.2f}</text>')
    for color, keep in (("#6e6e73", lambda w: w < switch), ("#c0392b", lambda w: w >= switch)):
        line = " ".join(f"{x(w):.1f},{y(v):.1f}" for w, v in points if keep(w))
        parts.append(f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2.5"/>')
    for week, anchor in ((first, "start"), (switch, "middle"), (last, "end")):
        parts.append(f'<text x="{x(week):.1f}" y="320" text-anchor="{anchor}">'
                     f'{week_start(week):%b %Y}</text>')
    parts.append('<text x="20" y="356" font-size="11">Regular shelf price, weekly median across '
                 'stores. Dominick\'s data, Kilts Center, Chicago Booth. Academic use.</text>')
    return "\n".join([*parts, "</svg>", ""])


def web_summary(downsizes: dict, model: dict, largest: dict) -> dict:
    """The figures the website shows, with chart weeks turned into dates."""
    scores = model["scores"]
    low, high = model["brier_skill_interval"]
    first, last = (week_start(week) for week in model["weeks"]["test"])
    return {
        "name": capwords(largest["description"]),
        "oldOunces": largest["old_ounces"],
        "newOunces": largest["new_ounces"],
        "oldPrice": largest["old_price"],
        "newPrice": largest["new_price"],
        "unitPriceChangePct": largest["unit_price_change_pct"],
        "switchDate": week_start(largest["switch_week"]).isoformat(),
        "points": [[week_start(w).isoformat(), v] for w, v in largest["unit_price_by_week"]],
        "found": downsizes["found"],
        "unitPriceUp": downsizes["unit_price_up"],
        "testRows": model["rows"]["test"],
        "testChangePct": round(100 * model["test_change_rate"], 1),
        "testFrom": first.year,
        "testTo": last.year,
        "brier": {
            key: round(scores[name]["brier"], 3)
            for key, name in (("lightgbm", "lightgbm"), ("discountRule", "discount_rule"),
                              ("ownHistory", "own_history"), ("sameRate", "base_rate"))
        },
        "skillPct": round(100 * model["brier_skill_over_best_baseline"], 1),
        "skillLowPct": round(100 * low, 1),
        "skillHighPct": round(100 * high, 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/dominicks")
    parser.add_argument("--out", type=Path, default=ROOT / "docs/evidence")
    args = parser.parse_args()
    examples, rows, products_total = [], [], 0
    for index, (code, category) in enumerate(CATEGORIES.items()):
        products = read_products(args.data / f"upc{code}.csv")
        prices = read_weekly_prices(args.data / f"w{code}.zip")
        products_total += sum(upc in prices for upc in products)
        examples += [example(category, d, prices) for d in find_downsizes(products, prices)]
        rows += build_rows(prices, {u: p.ounces for u, p in products.items()}, index)
    downsizes = {
        "source": SOURCE,
        "rule": "same maker and name, 2 to 25 percent lighter, sold after the older UPC",
        "products_with_weight": products_total,
        "found": len(examples),
        "unit_price_up": sum(e["unit_price_change_pct"] > 0 for e in examples),
        "examples": examples,
    }
    model = {"source": SOURCE, "categories": list(CATEGORIES.values())}
    model |= evaluate(rows, VALIDATION_START, TEST_START)
    for name, payload in (("dominicks_downsizes", downsizes), ("dominicks_price_change", model)):
        (args.out / f"{name}.json").write_text(
            json.dumps(payload, indent=1) + "\n", encoding="utf-8"
        )
    largest = max(examples, key=lambda e: e["unit_price_change_pct"])
    (args.out / "dominicks_downsize_example.svg").write_text(chart_svg(largest), encoding="utf-8")
    web = json.dumps(web_summary(downsizes, model, largest), separators=(",", ":"))
    (ROOT / "apps/web/src/data/dominicks.v1.json").write_text(web + "\n", encoding="utf-8")
    print(json.dumps(model, indent=2))
    print("test weeks", week_start(TEST_START), week_start(rows and max(r.week for r in rows)))
    for e in examples:
        print("switch", e["description"], week_start(e["switch_week"]))
    for e in examples:
        print(e["category"], e["description"], e["old_ounces"], "->", e["new_ounces"],
              e["old_price"], "->", e["new_price"], e["unit_price_change_pct"])


if __name__ == "__main__":
    main()
