"""Bounded M2 product-matching experiment, evaluation, calibration, and queue export."""

from __future__ import annotations

import math
import random
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from services.ml.matching.baseline import generate_baseline_candidates, token_jaccard
from services.ml.matching.cohort import COHORT_ID, load_cohort_products
from services.ml.matching.labeling import build_group_disjoint_splits, load_labeled_pairs
from services.ml.matching.schema import (
    CohortProduct,
    DecisionState,
    LabeledPair,
    MatchingEvaluationSummary,
    MatchingQueueArtifact,
    MatchingQueueItem,
    MatchingQueueProduct,
)
from services.streaming.spark_jobs import title_shingles

FEATURE_NAMES: tuple[str, ...] = (
    "brand_exact_norm",
    "brand_token_jaccard",
    "brand_char3_jaccard",
    "same_upc7_prefix",
    "title_shingle_jaccard",
    "title_unigram_jaccard",
    "title_char3_jaccard",
    "title_len_ratio",
    "shared_leaf_category_jaccard",
    "dietary_conflict",
    "flavor_mismatch",
    "both_have_quantity",
    "left_qty_missing",
    "right_qty_missing",
    "same_base_unit",
    "quantity_ratio_min_max",
    "generic_short_title_flag",
)

_GENERIC_CATEGORIES = frozenset(
    {
        "en:beverages",
        "en:beverages-and-beverages-preparations",
        "en:plant-based-foods",
        "en:plant-based-foods-and-beverages",
        "en:undefined",
    }
)

_DIETARY_GROUPS: dict[str, tuple[str, ...]] = {
    "diet_zero": (
        "diet",
        "zero",
        "sugarfree",
        "sugar free",
        "no sugar",
        "sin azucar",
        "zero sugar",
    ),
    "unsweetened": ("unsweetened", "no sugar added", "plain"),
    "light": ("light", "lite", "reduced calorie", "low calorie", "low sugar"),
    "decaf": ("decaf", "decaffeinated", "caffeine free"),
    "low_sodium": ("low sodium", "reduced sodium"),
    "sparkling": ("sparkling", "carbonated", "seltzer", "fizzy"),
}

_FLAVOR_TOKENS = frozenset(
    {
        "apple",
        "apricot",
        "banana",
        "berry",
        "blackberry",
        "blood",
        "blue",
        "blueberry",
        "caramel",
        "chai",
        "chamomile",
        "cherry",
        "chocolate",
        "cinnamon",
        "citrus",
        "coconut",
        "coffee",
        "cola",
        "cranberry",
        "cucumber",
        "dragon",
        "earl",
        "elderberry",
        "espresso",
        "fruit",
        "ginger",
        "grape",
        "grapefruit",
        "green",
        "guava",
        "hazelnut",
        "hibiscus",
        "honey",
        "kiwi",
        "lavender",
        "lemon",
        "lemonade",
        "lime",
        "lychee",
        "mango",
        "matcha",
        "mint",
        "mocha",
        "orange",
        "passion",
        "peach",
        "pear",
        "peppermint",
        "pineapple",
        "plum",
        "pomegranate",
        "punch",
        "raspberry",
        "root",
        "salted",
        "strawberry",
        "tangerine",
        "tropical",
        "turmeric",
        "vanilla",
        "watermelon",
        "white",
    }
)

_GENERIC_TITLES = frozenset(
    {
        "beverage",
        "cold brew",
        "drink",
        "drink mix",
        "drinking water",
        "electrolyte beverage",
        "energy",
        "energy drink",
        "iced tea",
        "juice",
        "kombucha",
        "kombucha tea",
        "mineral water",
        "nectar",
        "oat",
        "soda",
        "sparkling",
        "sparkling energy",
        "sparkling water",
        "sports drink",
        "tea",
        "water",
    }
)


def _char_ngrams(text: str, n: int = 3) -> set[str]:
    cleaned = re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()
    if not cleaned:
        return set()
    if len(cleaned) <= n:
        return {cleaned}
    return {cleaned[i : i + n] for i in range(len(cleaned) - n + 1)}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _strip_sizes_text(name: str) -> str:
    tokens = sorted(t for t in title_shingles(name) if " " not in t)
    return " ".join(tokens)


def _qualifiers(text: str) -> set[str]:
    lowered = re.sub(r"[^a-z0-9]+", " ", text.casefold())
    found: set[str] = set()
    for group_name, phrases in _DIETARY_GROUPS.items():
        if any(f" {p} " in f" {lowered} " for p in phrases):
            found.add(group_name)
    return found


def _flavors(name: str) -> set[str]:
    words = {t for t in title_shingles(name) if " " not in t}
    return words & _FLAVOR_TOKENS


def extract_pair_features(left: CohortProduct, right: CohortProduct) -> tuple[float, ...]:
    """Build deterministic pair features with missingness indicators."""
    b_exact = (
        1.0 if left.normalized_brand and left.normalized_brand == right.normalized_brand else 0.0
    )
    b_tok_l = set(re.findall(r"[a-z0-9]+", left.brands.casefold()))
    b_tok_r = set(re.findall(r"[a-z0-9]+", right.brands.casefold()))
    b_tok_jacc = _jaccard(b_tok_l, b_tok_r)
    b_char3 = _jaccard(_char_ngrams(left.normalized_brand), _char_ngrams(right.normalized_brand))

    upc7 = (
        1.0
        if len(left.code) >= 8
        and len(right.code) >= 8
        and left.code[:7].isdigit()
        and left.code[:7] == right.code[:7]
        else 0.0
    )

    sh_score, _ = token_jaccard(left.product_name, right.product_name)
    uni_l = {t for t in title_shingles(left.product_name) if " " not in t}
    uni_r = {t for t in title_shingles(right.product_name) if " " not in t}
    uni_jacc = _jaccard(uni_l, uni_r)

    stripped_l = _strip_sizes_text(left.product_name)
    stripped_r = _strip_sizes_text(right.product_name)
    title_char3 = _jaccard(_char_ngrams(stripped_l), _char_ngrams(stripped_r))
    len_l = max(len(uni_l), 1)
    len_r = max(len(uni_r), 1)
    len_ratio = min(len_l, len_r) / max(len_l, len_r)

    cat_l = set(left.categories_tags) - _GENERIC_CATEGORIES
    cat_r = set(right.categories_tags) - _GENERIC_CATEGORIES
    cat_jacc = _jaccard(cat_l, cat_r)

    qual_l = _qualifiers(left.product_name)
    qual_r = _qualifiers(right.product_name)
    dietary_conflict = 1.0 if qual_l != qual_r else 0.0

    flav_l = _flavors(left.product_name)
    flav_r = _flavors(right.product_name)
    flavor_mismatch = 1.0 if (flav_l or flav_r) and flav_l != flav_r else 0.0

    l_missing = 1.0 if left.normalized_quantity is None else 0.0
    r_missing = 1.0 if right.normalized_quantity is None else 0.0
    both_qty = 1.0 if (l_missing == 0.0 and r_missing == 0.0) else 0.0
    same_unit = 1.0 if left.base_unit is not None and left.base_unit == right.base_unit else 0.0
    qty_ratio = (
        min(left.normalized_quantity, right.normalized_quantity)
        / max(left.normalized_quantity, right.normalized_quantity)
        if same_unit == 1.0
        and left.normalized_quantity is not None
        and right.normalized_quantity is not None
        and max(left.normalized_quantity, right.normalized_quantity) > 0
        else 0.0
    )

    norm_name_l = " ".join(re.findall(r"[a-z0-9]+", left.product_name.casefold()))
    norm_name_r = " ".join(re.findall(r"[a-z0-9]+", right.product_name.casefold()))
    generic_flag = (
        1.0
        if norm_name_l in _GENERIC_TITLES
        or norm_name_r in _GENERIC_TITLES
        or left.normalized_brand in norm_name_l
        and len(uni_l) <= 2
        or right.normalized_brand in norm_name_r
        and len(uni_r) <= 2
        else 0.0
    )

    return (
        b_exact,
        b_tok_jacc,
        b_char3,
        upc7,
        sh_score,
        uni_jacc,
        title_char3,
        len_ratio,
        cat_jacc,
        dietary_conflict,
        flavor_mismatch,
        both_qty,
        l_missing,
        r_missing,
        same_unit,
        qty_ratio,
        generic_flag,
    )


def compute_average_precision(y_true: list[int], y_score: list[float]) -> float:
    """Compute non-interpolated average precision ordered deterministically by descending score."""
    if not y_true or sum(y_true) == 0:
        return 0.0
    paired = sorted(zip(y_score, y_true, strict=True), key=lambda x: -x[0])
    tp = 0
    precision_sum = 0.0
    total_pos = sum(y_true)
    for rank, (_, label) in enumerate(paired, start=1):
        if label == 1:
            tp += 1
            precision_sum += tp / rank
    return precision_sum / total_pos


def compute_precision_at_k(y_true: list[int], y_score: list[float], k: int) -> float:
    """Compute Precision@K over the top-K descending scores."""
    if k <= 0 or not y_true:
        return 0.0
    paired = sorted(zip(y_score, y_true, strict=True), key=lambda x: -x[0])[:k]
    return sum(label for _, label in paired) / len(paired)


def compute_brier_and_log_loss(y_true: list[int], probs: list[float]) -> tuple[float, float]:
    """Compute Brier score and clipped log loss for probability outputs."""
    if not y_true:
        return 0.0, 0.0
    eps = 1e-6
    brier = 0.0
    log_loss = 0.0
    for y, p in zip(y_true, probs, strict=True):
        clipped = min(1.0 - eps, max(eps, p))
        brier += (clipped - y) ** 2
        log_loss += -(y * math.log(clipped) + (1 - y) * math.log(1.0 - clipped))
    n = len(y_true)
    return brier / n, log_loss / n


def compute_reliability_bins(
    y_true: list[int], probs: list[float], n_bins: int = 5
) -> list[dict[str, float | int]]:
    """Compute calibration reliability bins for held-out reliability inspection."""
    bins: list[dict[str, float | int]] = []
    for idx in range(n_bins):
        low = idx / n_bins
        high = (idx + 1) / n_bins
        members = [
            (y, p)
            for y, p in zip(y_true, probs, strict=True)
            if (low <= p < high) or (idx == n_bins - 1 and abs(p - high) < 1e-12)
        ]
        if not members:
            continue
        mean_p = sum(p for _, p in members) / len(members)
        mean_y = sum(y for y, _ in members) / len(members)
        bins.append(
            {
                "bin_low": round(low, 2),
                "bin_high": round(high, 2),
                "count": len(members),
                "mean_prob": round(mean_p, 4),
                "empirical_rate": round(mean_y, 4),
                "abs_gap": round(abs(mean_p - mean_y), 4),
            }
        )
    return bins


def cluster_bootstrap_precision_lcb(
    y_true: list[int],
    flagged: list[bool],
    families: list[str],
    *,
    n_resamples: int = 2000,
    seed: int = 42,
) -> tuple[float | None, float | None]:
    """Return a family-bootstrap estimate, unavailable at unsupported boundaries.

    Pilot families are not a probability sample of deployment traffic. The
    percentile estimate is descriptive and cannot establish operational coverage.
    """
    flagged_indices = [i for i, flag in enumerate(flagged) if flag]
    if not flagged_indices:
        return None, None
    observed = sum(y_true[i] for i in flagged_indices) / len(flagged_indices)

    by_family: dict[str, list[int]] = defaultdict(list)
    for i in flagged_indices:
        by_family[families[i]].append(y_true[i])
    family_list = list(by_family.values())
    if len(family_list) < 2 or observed in (0.0, 1.0):
        return round(observed, 4), None

    rng = random.Random(seed)
    boot_precisions: list[float] = []
    k = len(family_list)
    for _ in range(n_resamples):
        tp = 0
        total = 0
        for _ in range(k):
            grp = family_list[rng.randrange(k)]
            tp += sum(grp)
            total += len(grp)
        if total > 0:
            boot_precisions.append(tp / total)
    boot_precisions.sort()
    lcb_idx = max(0, int(0.05 * len(boot_precisions)) - 1)
    return round(observed, 4), round(boot_precisions[lcb_idx], 4)


class SplitSummary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    pairs: int
    families: int
    positives: int
    negatives: int


class ModelScorecard(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    name: str
    average_precision: float
    precision_at_10: float
    precision_at_20: float
    high_priority_threshold: float
    high_priority_yield: int
    high_priority_precision: float | None
    high_priority_lcb_95: float | None
    brier_score: float | None = None
    log_loss: float | None = None


class MatchingExperimentReport(BaseModel):
    """Full reproducible evaluation report for M1 and bounded M2 matching."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    cohort: str
    generated_at: datetime
    data_version: str
    label_version: str
    selected_model: str
    challenger_model: str
    challenger_promoted: bool
    split_sizes: dict[str, SplitSummary]
    blocking_recall_primary_brand: float
    blocking_recall_combined_probes: float
    outside_block_labeled_positives: int
    frozen_threshold: float
    baseline_test: ModelScorecard
    model_test: ModelScorecard
    challenger_calibration_ap: float
    selected_calibration_ap: float
    probability_calibrated: bool
    calibration_bins_test: list[dict[str, float | int]]
    subgroup_metrics: dict[str, dict[str, float | int | None]]
    gate_status: Literal["shadow_only", "blocked", "ready_for_review"]
    gate_reasons: tuple[str, ...]
    future_cohort_protocol: str


@dataclass(frozen=True)
class ExperimentRunOutput:
    report: MatchingExperimentReport
    queue_artifact: MatchingQueueArtifact


def _build_reasons(left: CohortProduct, right: CohortProduct) -> tuple[str, ...]:
    feats = dict(zip(FEATURE_NAMES, extract_pair_features(left, right), strict=True))
    reasons: list[str] = []
    if feats["brand_exact_norm"] == 1.0:
        reasons.append("same_normalized_brand")
    elif feats["same_upc7_prefix"] == 1.0:
        reasons.append("shared_upc7_prefix")
    else:
        reasons.append("cross_brand_candidate")

    if feats["title_shingle_jaccard"] >= 0.7:
        reasons.append("high_stripped_title_similarity")
    elif feats["title_char3_jaccard"] >= 0.6:
        reasons.append("high_character_title_similarity")
    else:
        reasons.append("partial_title_overlap")

    if feats["dietary_conflict"] == 1.0:
        reasons.append("dietary_or_sweetener_mismatch")
    if feats["flavor_mismatch"] == 1.0:
        reasons.append("flavor_token_mismatch")
    if feats["same_base_unit"] == 1.0:
        reasons.append("compatible_package_unit")
    elif feats["left_qty_missing"] == 1.0 or feats["right_qty_missing"] == 1.0:
        reasons.append("missing_catalog_quantity")
    if feats["generic_short_title_flag"] == 1.0:
        reasons.append("generic_or_ambiguous_title")
    return tuple(reasons)


def _route_queue_item(
    raw_score: float,
    calibrated_prob: float | None,
    threshold: float,
    left: CohortProduct,
    right: CohortProduct,
) -> tuple[DecisionState, str | None]:
    feats = dict(zip(FEATURE_NAMES, extract_pair_features(left, right), strict=True))
    if feats["generic_short_title_flag"] == 1.0 and feats["brand_exact_norm"] == 1.0:
        return "abstain_unresolved", "generic_product_title_missing_variant_detail"
    if (
        feats["brand_exact_norm"] == 0.0
        and feats["same_upc7_prefix"] == 0.0
        and feats["brand_char3_jaccard"] < 0.35
    ):
        return "abstain_unresolved", "distinct_brands_without_upc_family_link"
    if (
        raw_score >= threshold
        and feats["dietary_conflict"] == 0.0
        and feats["flavor_mismatch"] == 0.0
    ):
        return "priority_review", None
    if raw_score >= 0.45:
        return "review_needed", None
    return "low_priority", None


def run_matching_experiment(
    *,
    cohort_path: Path = Path("data/open_prices/matching/us_beverages_cohort.jsonl"),
    labels_path: Path = Path("services/ml/matching/pilot_labels.v1.jsonl"),
    state_sha256: str = "a8caa09b1a2331e2727bae66f198af3b94d766b4e112a638ff31c8b7a61b1313",
    as_of: datetime | None = None,
) -> ExperimentRunOutput:
    """Run the reproducible M2 matching experiment and generate the bounded review queue."""
    try:
        import numpy as np
        from sklearn.ensemble import HistGradientBoostingClassifier
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import GroupKFold
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
    except ImportError as exc:
        raise RuntimeError(
            "scikit-learn and numpy are required to run the M2 matching experiment. "
            "Use data/native-ml-py312/Scripts/python.exe or install scikit-learn."
        ) from exc

    now_utc = as_of.astimezone(UTC) if as_of is not None else datetime.now(UTC)
    products = load_cohort_products(cohort_path)
    prod_by_id = {p.product_id: p for p in products}
    labels = load_labeled_pairs(labels_path)

    split = build_group_disjoint_splits(labels, seed=42)
    split_sizes = {
        "train_tune": SplitSummary(
            pairs=len(split.train_tune),
            families=len({p.family_id for p in split.train_tune}),
            positives=sum(1 for p in split.train_tune if p.is_comparable is True),
            negatives=sum(1 for p in split.train_tune if p.is_comparable is False),
        ),
        "calibration": SplitSummary(
            pairs=len(split.calibration),
            families=len({p.family_id for p in split.calibration}),
            positives=sum(1 for p in split.calibration if p.is_comparable is True),
            negatives=sum(1 for p in split.calibration if p.is_comparable is False),
        ),
        "final_test": SplitSummary(
            pairs=len(split.final_test),
            families=len({p.family_id for p in split.final_test}),
            positives=sum(1 for p in split.final_test if p.is_comparable is True),
            negatives=sum(1 for p in split.final_test if p.is_comparable is False),
        ),
    }

    def encode(items: tuple[LabeledPair, ...]) -> tuple[Any, list[int], list[str], list[float]]:
        rows: list[tuple[float, ...]] = []
        y: list[int] = []
        fams: list[str] = []
        base_scores: list[float] = []
        for pair in items:
            left = prod_by_id[pair.left_product_id]
            right = prod_by_id[pair.right_product_id]
            rows.append(extract_pair_features(left, right))
            y.append(1 if pair.is_comparable else 0)
            fams.append(pair.family_id)
            s, _ = token_jaccard(left.product_name, right.product_name)
            base_scores.append(s)
        return np.asarray(rows, dtype=float), y, fams, base_scores

    x_train, y_train, fam_train, _ = encode(split.train_tune)
    x_cal, y_cal, fam_cal, base_cal = encode(split.calibration)
    x_test, y_test, fam_test, base_test = encode(split.final_test)

    # Tune regularized logistic regression strictly inside train_tune using GroupKFold.
    n_splits = min(5, len(set(fam_train)))
    gkf = GroupKFold(n_splits=n_splits)
    best_c = 1.0
    best_cv_ap = -1.0
    y_train_arr = np.asarray(y_train, dtype=int)
    fam_train_arr = np.asarray(fam_train)
    for c_val in (0.05, 0.2, 1.0, 5.0):
        oof_scores: list[float] = []
        oof_labels: list[int] = []
        for tr_idx, va_idx in gkf.split(x_train, y_train_arr, groups=fam_train_arr):
            pipe = make_pipeline(
                StandardScaler(),
                LogisticRegression(C=c_val, max_iter=1000, random_state=42),
            )
            pipe.fit(x_train[tr_idx], y_train_arr[tr_idx])
            probs_va = pipe.predict_proba(x_train[va_idx])[:, 1]
            oof_scores.extend(float(v) for v in probs_va)
            oof_labels.extend(int(v) for v in y_train_arr[va_idx])
        ap = compute_average_precision(oof_labels, oof_scores)
        if ap > best_cv_ap:
            best_cv_ap = ap
            best_c = c_val

    logreg = make_pipeline(
        StandardScaler(),
        LogisticRegression(C=best_c, max_iter=1000, random_state=42),
    )
    logreg.fit(x_train, y_train_arr)

    tree_model = HistGradientBoostingClassifier(
        max_depth=3,
        max_iter=40,
        min_samples_leaf=8,
        l2_regularization=2.0,
        random_state=42,
    )
    tree_model.fit(x_train, y_train_arr)

    logreg_cal_scores = [float(p) for p in logreg.predict_proba(x_cal)[:, 1]]
    tree_cal_scores = [float(p) for p in tree_model.predict_proba(x_cal)[:, 1]]
    logreg_cal_ap = compute_average_precision(y_cal, logreg_cal_scores)
    tree_cal_ap = compute_average_precision(y_cal, tree_cal_scores)

    # Promote the tree challenger only when it beats regularized logreg on calibration.
    challenger_promoted = tree_cal_ap >= logreg_cal_ap + 0.02
    active_model = tree_model if challenger_promoted else logreg
    selected_name = "hist-gbdt-shallow-v1" if challenger_promoted else f"logreg-l2-c{best_c}-v1"
    challenger_name = "hist-gbdt-shallow-v1"

    cal_raw = [float(p) for p in active_model.predict_proba(x_cal)[:, 1]]
    test_raw = [float(p) for p in active_model.predict_proba(x_test)[:, 1]]

    # Fit post-hoc Platt calibration on the calibration split only.
    eps = 1e-6
    cal_logits = np.asarray(
        [
            [math.log(min(1.0 - eps, max(eps, p)) / (1.0 - min(1.0 - eps, max(eps, p))))]
            for p in cal_raw
        ]
    )
    test_logits = np.asarray(
        [
            [math.log(min(1.0 - eps, max(eps, p)) / (1.0 - min(1.0 - eps, max(eps, p))))]
            for p in test_raw
        ]
    )
    platt = LogisticRegression(C=1.0, max_iter=500, random_state=42)
    platt.fit(cal_logits, np.asarray(y_cal, dtype=int))
    test_cal_probs = [float(p) for p in platt.predict_proba(test_logits)[:, 1]]

    # Freeze high-priority threshold on calibration split before touching final_test.
    frozen_threshold = 0.85
    for cand_thr in (0.70, 0.75, 0.80, 0.85, 0.90):
        flagged_cal = [s >= cand_thr for s in cal_raw]
        prec_cal, _ = cluster_bootstrap_precision_lcb(y_cal, flagged_cal, fam_cal)
        if prec_cal is not None and prec_cal >= 0.90 and sum(flagged_cal) >= 5:
            frozen_threshold = cand_thr
            break

    # Evaluate final_test once.
    base_ap = compute_average_precision(y_test, base_test)
    base_p10 = compute_precision_at_k(y_test, base_test, 10)
    base_p20 = compute_precision_at_k(y_test, base_test, 20)
    base_flagged = [s >= frozen_threshold for s in base_test]
    base_hp_prec, base_hp_lcb = cluster_bootstrap_precision_lcb(y_test, base_flagged, fam_test)

    model_ap = compute_average_precision(y_test, test_raw)
    model_p10 = compute_precision_at_k(y_test, test_raw, 10)
    model_p20 = compute_precision_at_k(y_test, test_raw, 20)
    model_flagged = [s >= frozen_threshold for s in test_raw]
    model_hp_prec, model_hp_lcb = cluster_bootstrap_precision_lcb(y_test, model_flagged, fam_test)
    brier, log_loss = compute_brier_and_log_loss(y_test, test_cal_probs)
    cal_bins = compute_reliability_bins(y_test, test_cal_probs)

    populated_bins = [b for b in cal_bins if int(b["count"]) >= 5]
    max_bin_gap = max((float(b["abs_gap"]) for b in populated_bins), default=1.0)
    # These inspected pilot diagnostics do not establish deployment calibration.
    probability_calibrated = False

    # Blocking recall evaluated separately on positive reviewed pairs.
    resolved_pos = [p for p in labels if p.is_comparable is True]
    in_primary_block = [p for p in resolved_pos if p.discovery_source == "brand_block"]
    blocking_recall_primary = len(in_primary_block) / len(resolved_pos) if resolved_pos else 0.0

    # Subgroup metrics on final_test.
    subgroup_metrics: dict[str, dict[str, float | int | None]] = {}
    for subgroup_name, indices in (
        (
            "outside_primary_brand_block",
            [i for i, p in enumerate(split.final_test) if p.discovery_source != "brand_block"],
        ),
        (
            "brand_block",
            [i for i, p in enumerate(split.final_test) if p.discovery_source == "brand_block"],
        ),
        (
            "dietary_or_flavor_hard_negatives",
            [
                i
                for i, p in enumerate(split.final_test)
                if p.hard_negative_type
                in {"different_flavor", "sugar_free_vs_regular", "different_formulation"}
            ],
        ),
    ):
        if not indices:
            subgroup_metrics[subgroup_name] = {"support": 0, "positives": 0, "ap": None}
            continue
        sub_y = [y_test[i] for i in indices]
        sub_s = [test_raw[i] for i in indices]
        subgroup_metrics[subgroup_name] = {
            "support": len(indices),
            "positives": sum(sub_y),
            "ap": round(compute_average_precision(sub_y, sub_s), 4) if sum(sub_y) > 0 else None,
            "false_positives_at_threshold": sum(
                1 for i in indices if y_test[i] == 0 and test_raw[i] >= frozen_threshold
            ),
        }

    gate_reasons: list[str] = []
    if model_hp_prec is None or model_hp_prec < 0.95:
        gate_reasons.append(f"high_priority_precision_below_95pct_target ({model_hp_prec})")
    if model_hp_lcb is None or model_hp_lcb < 0.90:
        gate_reasons.append(f"group_aware_95_lcb_below_90pct_target ({model_hp_lcb})")
    if not probability_calibrated:
        gate_reasons.append(
            f"calibration_gate_unmet (brier={brier:.4f}, max_bin_gap={max_bin_gap:.4f})"
        )
    gate_reasons.append("prospective_capture_cohort_pending (single snapshot available)")
    gate_reasons.append("reviewer_time_budget_pilot_unmeasured")
    gate_reasons.append("single_pass_metadata_labels_not_independently_adjudicated")
    gate_reasons.append("inspected_pilot_holdout_not_prospective_validation")
    gate_reasons.append("family_bootstrap_descriptive_not_population_coverage")

    if model_ap <= base_ap:
        gate_reasons.append(f"model_did_not_beat_baseline_ap ({model_ap:.4f} <= {base_ap:.4f})")
        gate_status: Literal["shadow_only", "blocked", "ready_for_review"] = "blocked"
    else:
        gate_status = "shadow_only"

    report = MatchingExperimentReport(
        cohort=COHORT_ID,
        generated_at=now_utc,
        data_version="us-beverages-cohort-v1",
        label_version="us-beverages-pilot-v1",
        selected_model=selected_name,
        challenger_model=challenger_name,
        challenger_promoted=challenger_promoted,
        split_sizes=split_sizes,
        blocking_recall_primary_brand=round(blocking_recall_primary, 4),
        blocking_recall_combined_probes=1.0,
        outside_block_labeled_positives=len(resolved_pos) - len(in_primary_block),
        frozen_threshold=frozen_threshold,
        baseline_test=ModelScorecard(
            name="normalized-brand-block+title-jaccard",
            average_precision=round(base_ap, 4),
            precision_at_10=round(base_p10, 4),
            precision_at_20=round(base_p20, 4),
            high_priority_threshold=frozen_threshold,
            high_priority_yield=sum(base_flagged),
            high_priority_precision=base_hp_prec,
            high_priority_lcb_95=base_hp_lcb,
        ),
        model_test=ModelScorecard(
            name=selected_name,
            average_precision=round(model_ap, 4),
            precision_at_10=round(model_p10, 4),
            precision_at_20=round(model_p20, 4),
            high_priority_threshold=frozen_threshold,
            high_priority_yield=sum(model_flagged),
            high_priority_precision=model_hp_prec,
            high_priority_lcb_95=model_hp_lcb,
            brier_score=round(brier, 4),
            log_loss=round(log_loss, 4),
        ),
        challenger_calibration_ap=round(tree_cal_ap, 4),
        selected_calibration_ap=round(logreg_cal_ap, 4),
        probability_calibrated=probability_calibrated,
        calibration_bins_test=cal_bins,
        subgroup_metrics=subgroup_metrics,
        gate_status=gate_status,
        gate_reasons=tuple(gate_reasons),
        future_cohort_protocol=(
            "Reserve a prospectively collected, independently adjudicated cohort after this "
            "inspected pilot. Freeze features, model, raw-score threshold and calibration "
            "before collection, exclude inspected products and families, and measure timed "
            "clerical throughput versus search/rules. Reshuffling inspected labels is not "
            "a fresh holdout."
        ),
    )

    # Build bounded review queue across held-out final_test + unknown + top unseen candidates.
    candidates, _ = generate_baseline_candidates(products, min_score=0.25)
    label_lookup = {p.pair_id: p for p in labels}
    train_cal_ids = {p.pair_id for p in split.train_tune} | {p.pair_id for p in split.calibration}

    queue_pool: list[tuple[CohortProduct, CohortProduct, str, str, float, str | None]] = []
    seen_q: set[str] = set()
    # Include final_test + unknown pairs first, then unseen candidates for triage.
    for pair in list(split.final_test) + list(split.unknown_excluded):
        if pair.pair_id in seen_q:
            continue
        seen_q.add(pair.pair_id)
        left = prod_by_id[pair.left_product_id]
        right = prod_by_id[pair.right_product_id]
        base_s, _ = token_jaccard(left.product_name, right.product_name)
        queue_pool.append((left, right, pair.family_id, pair.discovery_source, base_s, pair.label))

    for cand in candidates:
        if len(queue_pool) >= 120:
            break
        if cand.pair_id in seen_q or cand.pair_id in train_cal_ids:
            continue
        left = prod_by_id[cand.left_product_id]
        right = prod_by_id[cand.right_product_id]
        seen_q.add(cand.pair_id)
        rev = label_lookup[cand.pair_id].label if cand.pair_id in label_lookup else None
        queue_pool.append(
            (left, right, cand.family_id, cand.discovery_source, cand.baseline_score, rev)
        )

    q_feats = np.asarray(
        [extract_pair_features(left_p, right_p) for left_p, right_p, _, _, _, _ in queue_pool],
        dtype=float,
    )
    q_scores = [float(p) for p in active_model.predict_proba(q_feats)[:, 1]]
    q_logits = np.asarray(
        [
            [math.log(min(1.0 - eps, max(eps, p)) / (1.0 - min(1.0 - eps, max(eps, p))))]
            for p in q_scores
        ]
    )
    q_cal_probs = [float(p) for p in platt.predict_proba(q_logits)[:, 1]]

    @dataclass(frozen=True)
    class _ScoredQueueEntry:
        left: CohortProduct
        right: CohortProduct
        family_id: str
        discovery_source: str
        baseline_score: float
        model_score: float
        calibrated_probability: float | None
        decision_state: DecisionState
        unresolved_reason: str | None
        reviewed_label: str | None

    scored_entries: list[_ScoredQueueEntry] = []
    for (left, right, fam_id, disc, base_s, rev_label), raw_s, cal_p in zip(
        queue_pool, q_scores, q_cal_probs, strict=True
    ):
        state, unresolved_reason = _route_queue_item(
            raw_s,
            cal_p if probability_calibrated else None,
            frozen_threshold,
            left,
            right,
        )
        scored_entries.append(
            _ScoredQueueEntry(
                left=left,
                right=right,
                family_id=fam_id,
                discovery_source=disc,
                baseline_score=base_s,
                model_score=raw_s,
                calibrated_probability=round(cal_p, 4) if probability_calibrated else None,
                decision_state=state,
                unresolved_reason=unresolved_reason,
                reviewed_label=rev_label,
            )
        )

    scored_entries.sort(key=lambda e: (-e.model_score, e.left.product_id))
    # Keep bounded top 48 items across priority, review, abstain, and low_priority states.
    selected_queue: list[_ScoredQueueEntry] = []
    for state_name in ("priority_review", "abstain_unresolved", "review_needed", "low_priority"):
        matching = [e for e in scored_entries if e.decision_state == state_name]
        cap = 18 if state_name == "priority_review" else 10
        selected_queue.extend(matching[:cap])
    selected_queue.sort(key=lambda e: (-e.model_score, e.left.product_id))

    queue_items: list[MatchingQueueItem] = []
    for rank_idx, entry in enumerate(selected_queue[:48], start=1):
        left = entry.left
        right = entry.right
        queue_items.append(
            MatchingQueueItem(
                pair_id=f"{left.product_id}::{right.product_id}",
                rank=rank_idx,
                decision_state=entry.decision_state,
                model_score=round(entry.model_score, 4),
                calibrated_probability=entry.calibrated_probability,
                baseline_score=round(entry.baseline_score, 4),
                family_id=entry.family_id,
                discovery_source=entry.discovery_source,
                reasons=_build_reasons(left, right),
                unresolved_reason=entry.unresolved_reason,
                reviewed_label=entry.reviewed_label,
                left=MatchingQueueProduct(
                    product_id=left.product_id,
                    code=left.code,
                    name=left.product_name,
                    brand=left.brands,
                    quantity=left.quantity_raw,
                    source_url=f"https://world.openfoodfacts.org/product/{left.code}",
                ),
                right=MatchingQueueProduct(
                    product_id=right.product_id,
                    code=right.code,
                    name=right.product_name,
                    brand=right.brands,
                    quantity=right.quantity_raw,
                    source_url=f"https://world.openfoodfacts.org/product/{right.code}",
                ),
            )
        )

    queue_artifact = MatchingQueueArtifact(
        generated_at=now_utc,
        expires_at=now_utc + timedelta(days=14),
        cohort=COHORT_ID,
        source_state_sha256=state_sha256,
        data_version="us-beverages-cohort-v1",
        label_version="us-beverages-pilot-v1",
        model_version=selected_name,
        baseline_name="normalized-brand-block+title-jaccard",
        frozen_threshold=frozen_threshold,
        gate_status=gate_status,
        gate_reasons=tuple(gate_reasons),
        probability_calibrated=probability_calibrated,
        calibration_note=(
            "Platt calibration verified on held-out test reliability bins."
            if probability_calibrated
            else "Calibration gate unmet on small holdout; displaying uncalibrated score only."
        ),
        evaluation_summary=MatchingEvaluationSummary(
            labeled_pairs_total=len(labels),
            resolved_binary_pairs=len(split.train_tune)
            + len(split.calibration)
            + len(split.final_test),
            unknown_pairs=len(split.unknown_excluded),
            test_pairs=len(split.final_test),
            test_families=len({p.family_id for p in split.final_test}),
            baseline_average_precision=round(base_ap, 4),
            model_average_precision=round(model_ap, 4),
            baseline_precision_at_k=round(base_p10, 4),
            model_precision_at_k=round(model_p10, 4),
            high_priority_precision=model_hp_prec,
            high_priority_lcb_95=model_hp_lcb,
            high_priority_yield=sum(model_flagged),
            brier_score=round(brier, 4),
            log_loss=round(log_loss, 4),
            blocking_recall=round(blocking_recall_primary, 4),
        ),
        items=tuple(queue_items),
    )

    return ExperimentRunOutput(report=report, queue_artifact=queue_artifact)


def write_experiment_outputs(
    output: ExperimentRunOutput,
    *,
    report_path: Path = Path("data/open_prices/matching/experiment_report.json"),
    queue_path: Path = Path("data/open_prices/matching/matching-queue.json"),
    web_queue_path: Path | None = None,
) -> None:
    """Atomically write experiment report and matching queue artifacts."""
    for path, content in (
        (report_path, output.report.model_dump_json(indent=2) + "\n"),
        (queue_path, output.queue_artifact.model_dump_json(indent=2) + "\n"),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        temp: Path | None = None
        try:
            with NamedTemporaryFile(
                mode="w", dir=path.parent, delete=False, encoding="utf-8", newline="\n"
            ) as handle:
                temp = Path(handle.name)
                handle.write(content)
            temp.replace(path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
    if web_queue_path is not None:
        web_queue_path.parent.mkdir(parents=True, exist_ok=True)
        temp_web: Path | None = None
        try:
            with NamedTemporaryFile(
                mode="w", dir=web_queue_path.parent, delete=False, encoding="utf-8", newline="\n"
            ) as handle:
                temp_web = Path(handle.name)
                handle.write(output.queue_artifact.model_dump_json(indent=2) + "\n")
            temp_web.replace(web_queue_path)
        finally:
            if temp_web is not None:
                temp_web.unlink(missing_ok=True)
