"""Parser comparison aligned to the primary US package size rules after reconciliation.

Uses its own regex size parser and a NumPy cluster bootstrap against the raw USDA
FDC zip without importing `services.package_sizes`. Event agreement describes this
alignment; it does not confirm the method or establish event precision.

Usage: python scripts/recheck_package_sizes.py path/to/FoodData_Central_branded_food_csv.zip
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sqlite3
import zipfile
from collections import defaultdict
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
SQLITE_PATH = ROOT / "data" / "package_sizes" / "fdc_package_sizes.sqlite3"
STUDY_JSON = ROOT / "apps" / "web" / "public" / "data" / "package-size-study.json"

G_FACTORS = {
    "g": 1.0, "gm": 1.0, "gms": 1.0, "gr": 1.0, "gram": 1.0, "grams": 1.0, "grm": 1.0,
    "kg": 1000.0, "kgs": 1000.0, "kgm": 1000.0, "kilogram": 1000.0, "kilograms": 1000.0,
    "oz": 28.3495, "ozs": 28.3495, "onz": 28.3495, "ounce": 28.3495, "ounces": 28.3495,
    "lb": 453.592, "lbs": 453.592, "lbr": 453.592, "pound": 453.592, "pounds": 453.592,
}
ML_FACTORS = {
    "ml": 1.0, "mlt": 1.0, "milliliter": 1.0, "milliliters": 1.0,
    "l": 1000.0, "ltr": 1000.0, "liter": 1000.0, "liters": 1000.0,
    "litre": 1000.0, "litres": 1000.0,
    "fl oz": 29.5735, "fl. oz": 29.5735, "fl. oz.": 29.5735, "floz": 29.5735, "oza": 29.5735,
    "fl.oz": 29.5735, "fl.oz.": 29.5735, "fluid oz": 29.5735, "fluid ozs": 29.5735,
    "fluid ounce": 29.5735, "fluid ounces": 29.5735,
    "gal": 3785.41, "gll": 3785.41, "gallon": 3785.41, "gallons": 3785.41,
    "qt": 946.353, "qts": 946.353, "quart": 946.353, "quarts": 946.353,
    "pt": 473.176, "pts": 473.176, "pint": 473.176, "pints": 473.176,
}
CT_FACTORS = {
    "ct": 1.0, "count": 1.0, "ea": 1.0, "each": 1.0, "h87": 1.0, "1n": 1.0,
    "pack": 1.0, "packs": 1.0, "pk": 1.0, "pc": 1.0, "pcs": 1.0, "piece": 1.0, "pieces": 1.0,
    "roll": 1.0, "rolls": 1.0, "rl": 1.0, "sheet": 1.0, "sheets": 1.0, "bar": 1.0, "bars": 1.0,
    "bag": 1.0, "bags": 1.0, "can": 1.0, "cans": 1.0, "bottle": 1.0, "bottles": 1.0,
    "pouch": 1.0, "pouches": 1.0, "packet": 1.0, "packets": 1.0, "cups": 1.0, "pods": 1.0,
    "pod": 1.0, "wipes": 1.0, "wipe": 1.0, "slices": 1.0, "slice": 1.0, "tablets": 1.0,
    "tablet": 1.0, "boxes": 1.0, "box": 1.0, "sachets": 1.0, "sachet": 1.0, "capsules": 1.0,
    "capsule": 1.0,
}

ALL_UNITS = sorted(set(G_FACTORS) | set(ML_FACTORS) | set(CT_FACTORS), key=len, reverse=True)
PHYS_UNITS = sorted(set(G_FACTORS) | set(ML_FACTORS), key=len, reverse=True)
CT_UNITS = sorted(CT_FACTORS, key=len, reverse=True)
UNIT_ALT = "|".join(re.escape(u) for u in ALL_UNITS)
PHYS_ALT = "|".join(re.escape(u) for u in PHYS_UNITS)
CT_ALT = "|".join(re.escape(u) for u in CT_UNITS)

COMPOUND_LB_OZ_RE = re.compile(
    r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:lbs?|lbr|pounds?)\s*(?:/|\s)\s*"
    r"(\d+(?:\.\d+)?)\s*(?:ozs?|onz|ounces?)(?=$|[^a-z])",
    re.I,
)
MULTIPACK_X_RE = re.compile(
    rf"(?<![\d.])(\d+(?:\.\d+)?)\s*[x\u00d7]\s*((?:\d+\s*/\s*\d+|\d+(?:\.\d+)?|\.\d+))\s*({UNIT_ALT})(?=$|[^a-z])",
    re.I,
)
SLASH_PACK_RE = re.compile(
    rf"(?<![\d.])(\d+)\s*(?:{CT_ALT})\s*/\s*((?:\d+\s*/\s*\d+|\d+(?:\.\d+)?|\.\d+))\s*({PHYS_ALT})(?=$|[^a-z])",
    re.I,
)
PACK_OF_SUFFIX_RE = re.compile(
    rf"(?<![\d.])((?:\d+\s*/\s*\d+|\d+(?:\.\d+)?|\.\d+))\s*({PHYS_ALT})\s*\(\s*pack\s+of\s*(\d+)\s*\)",
    re.I,
)
SIMPLE_RE = re.compile(
    rf"(?<![\d.])(?<!\d/)(?<!\d\s/)((?:\d+\s*/\s*\d+|\d+(?:\.\d+)?|\.\d+))\s*({UNIT_ALT})(?=$|[^a-z])",
    re.I,
)


def to_num(s: str) -> float | None:
    s = s.strip()
    if "/" in s:
        a, b = s.split("/", 1)
        denom = float(b)
        return float(a) / denom if denom > 0 else None
    return float(s)


def convert_unit(amt: float, u: str) -> tuple[float, str] | None:
    if amt <= 0:
        return None
    if u in G_FACTORS:
        return (amt * G_FACTORS[u], "g")
    if u in ML_FACTORS:
        return (amt * ML_FACTORS[u], "ml")
    if u in CT_FACTORS:
        return (amt, "ct")
    return None


METRIC_TOKENS = set(G_FACTORS) - {
    "oz", "ozs", "onz", "ounce", "ounces", "lb", "lbs", "lbr", "pound", "pounds"
} | {u for u in ML_FACTORS if u.startswith(("ml", "mill", "lit")) or u in {"l", "ltr"}}
VOLUME_COMPOUND = re.compile(
    r"(\d+(?:\.\d+)?)\s*(quarts?|qts?|pints?|pts?)\s*(/|\s)\s*"
    r"(\d+(?:\.\d+)?)\s*(?:fl\.?\s*ozs?|fluid\s+ozs?|oza)(?=$|[^a-z])", re.I
)


def extract_forms(raw: str) -> list[tuple[float, str, bool]]:
    """Parse in aligned code, retaining the metric origin required by the protocol."""
    txt = re.sub(r"\s+", " ", raw.strip().lower())
    txt = re.sub(r"(?<![\d,])\d+,\d{1,2}(?![\d,])",
                 lambda match: match[0].replace(",", "."), txt)
    txt = re.sub(r"(?<![\d,])\d{1,3}(?:,\d{3})+(?![\d,])",
                 lambda match: match[0].replace(",", ""), txt)
    txt = re.sub(
        r"(?<![\d./])(\d+)[ -]([1-9])/(2|3|4|8|16)(?=\s*[a-z])",
        lambda m: str(int(m[1]) + int(m[2]) / int(m[3]))
        if int(m[2]) < int(m[3]) else m[0], txt,
    )
    for words, numeric in (("half gallon", "0.5 gallon"), ("half gal", "0.5 gal"),
                           ("one gallon", "1 gallon"), ("one quart", "1 quart"),
                           ("one pint", "1 pint")):
        txt = re.sub(r"\b" + words + r"\b", numeric, txt)
    if re.search(r"(?:^|\s)-\s*\d|\be[+\-]?\d", txt):
        return []
    out: list[tuple[float, str, bool]] = []
    masked = txt
    for m in COMPOUND_LB_OZ_RE.finditer(txt):
        pounds, ounces = float(m[1]), float(m[2])
        slash = "/" in m[0]
        if pounds <= 0 or ounces <= 0:
            continue
        if slash and not (ounces < 16 and abs(pounds * 16 - ounces) / (pounds * 16) > .05):
            continue
        out.append((round((pounds * 16 + ounces) * 28.3495, 4), "g", False))
        masked = masked.replace(m[0], " ")
    for m in VOLUME_COMPOUND.finditer(masked):
        big, small = float(m[1]), float(m[4])
        factor = 32 if m[2].startswith("q") else 16
        if big <= 0 or small <= 0:
            continue
        if m[3] == "/" and not (
            small < factor and abs(big * factor - small) / (big * factor) > .05
        ):
            continue
        out.append((round((big * factor + small) * 29.5735, 4), "ml", False))
        masked = masked.replace(m[0], " ")
    for regex in (MULTIPACK_X_RE, SLASH_PACK_RE):
        for m in regex.finditer(masked):
            n, amt = float(m[1]), to_num(m[2])
            if amt is not None and n > 0:
                conv = convert_unit(n * amt, m[3].lower())
                if conv:
                    out.append((round(conv[0], 4), conv[1], m[3].lower() in METRIC_TOKENS))
            masked = masked.replace(m[0], " ")
    for m in PACK_OF_SUFFIX_RE.finditer(masked):
        amt, n = to_num(m[1]), float(m[3])
        if amt is not None and n > 0:
            conv = convert_unit(n * amt, m[2].lower())
            if conv:
                out.append((round(conv[0], 4), conv[1], m[2].lower() in METRIC_TOKENS))
        masked = masked.replace(m[0], " ")
    for m in SIMPLE_RE.finditer(masked):
        amt = to_num(m[1])
        if amt is None:
            continue
        conv = convert_unit(amt, m[2].lower())
        if conv:
            out.append((round(conv[0], 4), conv[1], m[2].lower() in METRIC_TOKENS))
    return out


def compare_forms(
    a: list[tuple[float, str, bool]], b: list[tuple[float, str, bool]]
) -> tuple[bool, bool, float | None]:
    """Return comparable, changed and signed change using physical and metric priority."""
    pairs = [(x, y) for x in a for y in b if x[1] == y[1] and x[0] > 0 and y[0] > 0]
    if not pairs:
        return False, False, None
    physical = [(x, y) for x, y in pairs if x[1] in ("g", "ml")]
    pairs = physical or pairs
    if any(abs(y[0] / x[0] - 1) < .02 for x, y in pairs):
        return True, False, None
    x, y = min(pairs, key=lambda pair: (
        not (pair[0][2] and pair[1][2]), not (pair[0][2] or pair[1][2]),
        abs((pair[1][0] - pair[0][0]) / pair[0][0]),
    ))
    return True, True, (y[0] - x[0]) / x[0]


def main() -> None:
    import numpy as np

    cli = argparse.ArgumentParser(description="Recompute the package size headline numbers.")
    cli.add_argument("zip_path", type=Path)
    cli.add_argument("--events-json", type=Path)
    args = cli.parse_args()
    zip_path = args.zip_path
    us_rows = 0
    empty_w = 0
    readable_w = 0
    all_barcodes: set[str] = set()
    needed_ids: dict[int, tuple[str, str, str, str, str, list[tuple[float, str, bool]]]] = {}

    with zipfile.ZipFile(zip_path) as zf:
        bf_name = next(n for n in zf.namelist() if n.endswith("branded_food.csv"))
        fd_name = next(n for n in zf.namelist() if n.endswith("food.csv"))

        with zf.open(bf_name) as fh:
            for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace")):
                if row["market_country"].strip() != "United States":
                    continue
                us_rows += 1
                gtin = row["gtin_upc"].strip().lstrip("0")
                if not gtin:
                    continue
                all_barcodes.add(gtin)
                pw = row["package_weight"].strip()
                if not pw:
                    empty_w += 1
                    continue
                forms = extract_forms(pw)
                if not forms:
                    continue
                readable_w += 1
                needed_ids[int(row["fdc_id"])] = (
                    gtin,
                    row["modified_date"].strip(),
                    row["available_date"].strip(),
                    row["brand_owner"].strip(),
                    pw,
                    forms,
                )

        pub_dates: dict[int, str] = {}
        with zf.open(fd_name) as fh:
            for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace")):
                fid = int(row["fdc_id"])
                if fid in needed_ids:
                    pub_dates[fid] = row["publication_date"].strip()

    by_gtin: dict[
        str, list[tuple[str, str, str, int, str, list[tuple[float, str, bool]]]]
    ] = defaultdict(list)
    for fid, (gtin, mod_d, avail_d, bo, _, forms) in needed_ids.items():
        by_gtin[gtin].append((mod_d, avail_d, pub_dates.get(fid, ""), fid, bo, forms))

    events: list[tuple[int, str, str, float]] = []
    event_details: list[dict] = []
    for gtin, recs in by_gtin.items():
        # One record per modified date: the newest publication, since copies are not updates.
        newest = {r[0]: r for r in sorted(recs, key=lambda r: (r[0], r[2], r[3]))}
        recs = [newest[date] for date in sorted(newest)]
        if len(recs) < 2:
            continue
        stack: list[tuple[tuple, tuple, float]] = []
        for idx in range(1, len(recs)):
            prev = recs[idx - 1]
            cur = recs[idx]
            comp, chg, pct = compare_forms(prev[5], cur[5])
            if not comp or not chg or pct is None:
                continue
            if stack:
                b_comp, b_chg, _ = compare_forms(stack[-1][0][5], cur[5])
                if b_comp and not b_chg:
                    stack.pop()
                    continue
            stack.append((prev, cur, pct))
        for prev, cur, pct in stack:
            if 0.02 <= abs(pct) <= 0.25 and len(cur[0]) >= 4 and cur[0][:4].isdigit():
                yr = int(cur[0][:4])
                cluster = cur[4] if cur[4] else f"__missing__:{gtin}"
                direction = "reduction" if pct < 0 else "enlargement"
                events.append((yr, cluster, direction, abs(pct) * 100.0))
                event_details.append({
                    "event_id": f"{gtin}:{prev[3]}:{cur[3]}",
                    "raw_before": needed_ids[prev[3]][4],
                    "raw_after": needed_ids[cur[3]][4],
                    "pct_change": pct,
                    "direction": direction,
                })

    if args.events_json:
        args.events_json.parent.mkdir(parents=True, exist_ok=True)
        args.events_json.write_text(json.dumps(event_details, indent=2) + "\n", encoding="utf-8")

    by_year: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    med_22_23: list[float] = []
    med_all: list[float] = []
    for yr, _, d, ap in events:
        by_year[yr][0 if d == "reduction" else 1] += 1
        if d == "reduction":
            med_all.append(ap)
            if yr in (2022, 2023):
                med_22_23.append(ap)

    print(
        f"Aligned US rows: {us_rows:,}, barcodes: {len(all_barcodes):,}, "
        f"readable: {readable_w:,}"
    )
    for yr in sorted(by_year):
        r, e = by_year[yr]
        sh = 100.0 * r / (r + e)
        print(f"  {yr}: reductions={r}, enlargements={e}, share={sh:.2f}%")
    tot_r = sum(v[0] for v in by_year.values())
    tot_e = sum(v[1] for v in by_year.values())
    r22_23 = by_year[2022][0] + by_year[2023][0]
    e22_23 = by_year[2022][1] + by_year[2023][1]
    print(
        f"Aligned total: red={tot_r}, enl={tot_e}, "
        f"share={100.0 * tot_r / (tot_r + tot_e):.2f}%, median_red={median(med_all):.2f}%"
    )
    print(
        f"Aligned 2022-2023: red={r22_23}, enl={e22_23}, "
        f"share={100.0 * r22_23 / (r22_23 + e22_23):.2f}%, "
        f"median_red={median(med_22_23):.2f}%"
    )

    # Verify against the study SQLite file and JSON with a NumPy bootstrap.
    conn = sqlite3.connect(f"file:///{SQLITE_PATH.as_posix()}?mode=ro", uri=True)
    db_rows = conn.execute(
        "SELECT modified_year, brand_owner, gtin_normalized, direction FROM fdc_package_size_events"
    ).fetchall()
    conn.close()
    clusters_22_23: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for yr, bo, gtin, d in db_rows:
        if yr in (2022, 2023):
            key = bo.strip() if bo and bo.strip() else f"__missing__:{gtin}"
            clusters_22_23[key][0 if d == "reduction" else 1] += 1
    arr = np.array(list(clusters_22_23.values()), dtype=np.int64)
    rng = np.random.default_rng(12345)
    idx = rng.integers(0, len(arr), size=(1000, len(arr)))
    draws = arr[idx].sum(axis=1)
    shares = 100.0 * draws[:, 0] / (draws[:, 0] + draws[:, 1])
    lo, hi = np.percentile(shares, [2.5, 97.5])
    study = json.loads(STUDY_JSON.read_text("utf-8"))
    study_tot = study["headline"]["total_reductions"] + study["headline"]["total_enlargements"]
    print(f"SQLite events={len(db_rows)} vs study={study_tot}")
    ci_lo = study["headline"]["ci_2022_2023_low"]
    ci_hi = study["headline"]["ci_2022_2023_high"]
    print(
        f"NumPy 1000-draw CI for 2022-2023 share: [{lo:.2f}%, {hi:.2f}%] "
        f"vs study=[{ci_lo}%, {ci_hi}%]"
    )


if __name__ == "__main__":
    main()
