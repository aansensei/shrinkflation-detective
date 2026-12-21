"""Check cross barcode rankings against ingredient lists the rankers never read."""

from __future__ import annotations

import argparse
import csv
import io
import json
import posixpath
import re
import zipfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from services.package_sizes.barcode_pairs import ROOT, build_pair_table
from services.package_sizes.barcode_reference import SCORE_FIELDS, reference_scores

OUTPUT = ROOT / "apps/web/public/data/barcode-pair-check.json"
KS = (50, 100, 200, 500)
NEAR_MIN_JACCARD = 0.9
SAMPLE_TOP_PER_METHOD = 35


def ingredient_tokens(text: str) -> tuple[str, ...]:
    """Lowercase word tokens in label order, without the leading field name."""
    cleaned = re.sub(r"^\s*ingredients?\s*:\s*", "", text.lower())
    return tuple(re.findall(r"[a-z0-9]+", cleaned))


def ingredient_match(older: str, newer: str) -> tuple[bool, bool] | None:
    """Return (identical, near) for two ingredient lists, or None when either is empty."""
    a, b = ingredient_tokens(older), ingredient_tokens(newer)
    if not a or not b:
        return None
    left, right = set(a), set(b)
    return a == b, len(left & right) / len(left | right) >= NEAR_MIN_JACCARD


def agreement(
    ranked: list[str], matches: dict[str, tuple[bool, bool]], owners: dict[str, str], k: int
) -> dict[str, Any]:
    """Share of the top k pairs whose ingredient lists agree."""
    top = ranked[:k]
    if not top or k < 1:
        raise ValueError("Ranking and cutoff must be nonempty")
    return {
        "k": len(top),
        "identical_pct": round(100 * sum(matches[i][0] for i in top) / len(top), 2),
        "near_pct": round(100 * sum(matches[i][1] for i in top) / len(top), 2),
        "owners": len({owners[i] for i in top}),
    }


def summarize(
    pairs: list[dict[str, Any]],
    scores: list[dict[str, Any]],
    ingredients: dict[int, str],
    *,
    ks: Iterable[int] = KS,
) -> dict[str, Any]:
    """Compare each ranking with the share of agreeing pairs across all comparable pairs."""
    matches: dict[str, tuple[bool, bool]] = {}
    for pair in pairs:
        result = ingredient_match(
            ingredients.get(pair["fdc_id_older"], ""), ingredients.get(pair["fdc_id_newer"], "")
        )
        if result is not None:
            matches[pair["pair_id"]] = result
    if not matches:
        raise ValueError("No pair has both ingredient lists")
    owners = {pair["pair_id"]: pair["owner_key"] for pair in pairs}
    by_id = {row["pair_id"]: row for row in scores}
    cutoffs = [k for k in ks if k <= len(matches)]
    methods: dict[str, Any] = {}
    tops: set[str] = set()
    for key in SCORE_FIELDS:
        everything = sorted(by_id, key=lambda i: (-by_id[i][key], i))
        tops.update(everything[:SAMPLE_TOP_PER_METHOD])
        ranked = [i for i in everything if i in matches]
        methods[key] = [agreement(ranked, matches, owners, k) for k in cutoffs]
    baseline = agreement(list(matches), matches, owners, len(matches))
    return {
        "eligible_pairs": len(pairs),
        "comparable_pairs": len(matches),
        "missing_ingredient_pairs": len(pairs) - len(matches),
        "near_min_jaccard": NEAR_MIN_JACCARD,
        "baseline": baseline,
        "methods": methods,
        "top_per_method": SAMPLE_TOP_PER_METHOD,
        "top_union": len(tops),
    }


def implementation_check(
    pairs: list[dict[str, Any]], scores: list[dict[str, Any]]
) -> dict[str, float]:
    """Compare the NumPy TF-IDF and SVD with the library scores on the real corpus."""
    import numpy as np

    from services.package_sizes.barcode_reference import SVD_RANK
    from services.package_sizes.matrix_methods import tfidf_matrix, truncated_svd_similarity

    documents: dict[int, str] = {}
    for pair in pairs:
        for side in ("older", "newer"):
            documents[pair[f"fdc_id_{side}"]] = pair[f"description_{side}"]
    ids = sorted(documents)
    index = {fid: i for i, fid in enumerate(ids)}
    matrix, _ = tfidf_matrix([documents[fid] for fid in ids])
    positions = [(index[p["fdc_id_older"]], index[p["fdc_id_newer"]]) for p in pairs]
    tfidf = np.array([matrix[a] @ matrix[b] for a, b in positions])
    svd = truncated_svd_similarity(matrix, positions, SVD_RANK)
    library = {row["pair_id"]: row for row in scores}
    library_tfidf = np.array([library[p["pair_id"]]["tfidf_cosine"] for p in pairs])
    library_svd = np.array([library[p["pair_id"]]["svd_cosine"] for p in pairs])
    order = sorted(range(len(pairs)), key=lambda i: (-svd[i], pairs[i]["pair_id"]))[:100]
    other = sorted(range(len(pairs)), key=lambda i: (-library_svd[i], pairs[i]["pair_id"]))[:100]
    return {
        "tfidf_max_abs_diff": float(f"{np.abs(tfidf - library_tfidf).max():.1e}"),
        "svd_mean_abs_diff": round(float(np.abs(svd - library_svd).mean()), 4),
        "svd_top100_shared": len(set(order) & set(other)),
    }


def load_ingredients(archive: Path, wanted: set[int]) -> dict[int, str]:
    """Stream the branded food table and keep ingredient text for the paired records."""
    found: dict[int, str] = {}
    with zipfile.ZipFile(archive) as bundle:
        member = next(
            n for n in bundle.namelist() if posixpath.basename(n) == "branded_food.csv"
        )
        with bundle.open(member) as handle:
            reader = csv.DictReader(
                io.TextIOWrapper(handle, encoding="utf-8", errors="replace")
            )
            for row in reader:
                fdc_id = int(row["fdc_id"])
                if fdc_id in wanted:
                    found[fdc_id] = row.get("ingredients") or ""
    return found


def build_check(archive: Path) -> dict[str, Any]:
    """Rebuild pairs and scores from the frozen archive and report ingredient agreement."""
    table = build_pair_table(archive)
    pairs = table["pairs"]
    scores = reference_scores(table)[0]["scores"]
    wanted = {pair[f"fdc_id_{side}"] for pair in pairs for side in ("older", "newer")}
    return {
        "schema_version": 1,
        "zip_sha256": table["zip_sha256"],
        **summarize(pairs, scores, load_ingredients(archive, wanted)),
        "implementation_check": implementation_check(pairs, scores),
        "human_labelled_pairs": 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    result = build_check(args.archive)
    if args.output.exists():
        previous = json.loads(args.output.read_text("utf-8"))
        if previous.get("zip_sha256") == result["zip_sha256"] and "labelled" in previous:
            result["labelled"] = previous["labelled"]
            result["human_labelled_pairs"] = previous["human_labelled_pairs"]
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
