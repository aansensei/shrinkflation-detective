"""Deterministic blocking and token-similarity baseline for product-pair matching."""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass

from services.ml.matching.schema import CandidatePair, CohortProduct, DiscoverySource
from services.streaming.spark_jobs import title_shingles


@dataclass(frozen=True)
class BaselineRunSummary:
    """Measured candidate generation volume, runtime, and blocking diagnostics."""

    cohort: str
    product_count: int
    brand_blocks_non_empty: int
    brand_block_pairs_total: int
    outside_probe_pairs_total: int
    emitted_candidates: int
    runtime_seconds: float
    min_score: float


def token_jaccard(left_name: str, right_name: str) -> tuple[float, tuple[str, ...]]:
    """Compute stripped-size title Jaccard similarity reusing streaming title_shingles."""
    left_shingles = title_shingles(left_name)
    right_shingles = title_shingles(right_name)
    if not left_shingles or not right_shingles:
        return 0.0, ()
    inter = left_shingles & right_shingles
    union = left_shingles | right_shingles
    return len(inter) / len(union), tuple(sorted(inter))[:8]


def _make_candidate(
    left: CohortProduct,
    right: CohortProduct,
    discovery_source: DiscoverySource,
    score: float,
    shared: tuple[str, ...],
) -> CandidatePair:
    if left.product_id > right.product_id:
        left, right = right, left
    return CandidatePair(
        pair_id=f"{left.product_id}::{right.product_id}",
        cohort="US:en:beverages",
        left_product_id=left.product_id,
        right_product_id=right.product_id,
        left_code=left.code,
        right_code=right.code,
        left_name=left.product_name,
        right_name=right.product_name,
        left_brand=left.brands,
        right_brand=right.brands,
        left_quantity=left.quantity_raw,
        right_quantity=right.quantity_raw,
        family_id=left.family_id if left.family_id == right.family_id else f"{left.family_id}",
        discovery_source=discovery_source,
        baseline_score=round(score, 6),
        shared_shingles=shared,
    )


def generate_baseline_candidates(
    products: list[CohortProduct],
    *,
    min_score: float = 0.0,
    max_pairs_per_block: int = 250,
    include_outside_probes: bool = True,
) -> tuple[list[CandidatePair], BaselineRunSummary]:
    """Generate deterministic blocked candidate pairs without an all-pairs catalog scan."""
    start = time.perf_counter()
    ordered = sorted(products, key=lambda p: p.product_id)

    brand_blocks: dict[str, list[CohortProduct]] = defaultdict(list)
    upc7_blocks: dict[str, list[CohortProduct]] = defaultdict(list)
    shingle_index: dict[str, list[CohortProduct]] = defaultdict(list)

    for prod in ordered:
        if prod.normalized_brand:
            brand_blocks[prod.normalized_brand].append(prod)
        if len(prod.code) >= 8 and prod.code[:7].isdigit():
            upc7_blocks[prod.code[:7]].append(prod)
        # Index rare/meaningful title unigrams for bounded outside-block recall audit.
        for tok in sorted(
            t for t in title_shingles(prod.product_name) if " " not in t and len(t) >= 4
        ):
            shingle_index[tok].append(prod)

    seen_pairs: dict[str, CandidatePair] = {}
    brand_pair_count = 0

    for _brand, group in sorted(brand_blocks.items()):
        if len(group) < 2:
            continue
        block_scored: list[CandidatePair] = []
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                brand_pair_count += 1
                score, shared = token_jaccard(group[i].product_name, group[j].product_name)
                if score >= min_score:
                    cand = _make_candidate(group[i], group[j], "brand_block", score, shared)
                    block_scored.append(cand)
        block_scored.sort(key=lambda c: (-c.baseline_score, c.pair_id))
        for cand in block_scored[:max_pairs_per_block]:
            seen_pairs[cand.pair_id] = cand

    outside_pair_count = 0
    if include_outside_probes:
        # Probe cross-brand pairs via 7-digit UPC prefix for spelling variants/rebrands.
        for _pfx, group in sorted(upc7_blocks.items()):
            if not 2 <= len(group) <= 60:
                continue
            for i in range(len(group)):
                for j in range(i + 1, len(group)):
                    if group[i].normalized_brand == group[j].normalized_brand:
                        continue
                    pair_id = f"{group[i].product_id}::{group[j].product_id}"
                    if pair_id in seen_pairs:
                        continue
                    outside_pair_count += 1
                    score, shared = token_jaccard(group[i].product_name, group[j].product_name)
                    if score >= max(0.15, min_score):
                        seen_pairs[pair_id] = _make_candidate(
                            group[i], group[j], "outside_block_upc_prefix", score, shared
                        )

        # Probe cross-brand high title-shingle overlap for non-UPC variants.
        cooccurrence: dict[tuple[int, int], int] = defaultdict(int)
        by_id = {p.product_id: p for p in ordered}
        for _tok, group in shingle_index.items():
            if not 2 <= len(group) <= 25:
                continue
            for i in range(len(group)):
                for j in range(i + 1, len(group)):
                    if group[i].normalized_brand != group[j].normalized_brand:
                        cooccurrence[(group[i].product_id, group[j].product_id)] += 1
        for (lid, rid), hits in sorted(cooccurrence.items()):
            if hits < 2:
                continue
            pair_id = f"{lid}::{rid}"
            if pair_id in seen_pairs:
                continue
            left, right = by_id[lid], by_id[rid]
            score, shared = token_jaccard(left.product_name, right.product_name)
            if score >= 0.45:
                outside_pair_count += 1
                seen_pairs[pair_id] = _make_candidate(
                    left, right, "outside_block_title_shingle", score, shared
                )

    candidates = sorted(seen_pairs.values(), key=lambda c: (-c.baseline_score, c.pair_id))
    elapsed = time.perf_counter() - start
    summary = BaselineRunSummary(
        cohort="US:en:beverages",
        product_count=len(ordered),
        brand_blocks_non_empty=sum(1 for g in brand_blocks.values() if len(g) >= 2),
        brand_block_pairs_total=brand_pair_count,
        outside_probe_pairs_total=outside_pair_count,
        emitted_candidates=len(candidates),
        runtime_seconds=round(elapsed, 4),
        min_score=min_score,
    )
    return candidates, summary
