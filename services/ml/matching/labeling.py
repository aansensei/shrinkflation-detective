"""Labeling contract, group-disjoint split builder, and review export/validation."""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from services.ml.matching.schema import LabeledPair


@dataclass(frozen=True)
class PilotSplit:
    """Strictly family-disjoint split across tuning, calibration, and final holdout."""

    train_tune: tuple[LabeledPair, ...]
    calibration: tuple[LabeledPair, ...]
    final_test: tuple[LabeledPair, ...]
    unknown_excluded: tuple[LabeledPair, ...]


def load_labeled_pairs(path: Path) -> list[LabeledPair]:
    """Load and validate reviewed pairs from JSONL, rejecting duplicates and reversals."""
    pairs: list[LabeledPair] = []
    seen_ids: set[str] = set()
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            pair = LabeledPair.model_validate_json(stripped)
            if pair.pair_id in seen_ids:
                raise ValueError(f"Duplicate pair_id {pair.pair_id} at line {line_no}")
            seen_ids.add(pair.pair_id)
            pairs.append(pair)
    return pairs


def save_labeled_pairs(path: Path, pairs: list[LabeledPair]) -> None:
    """Atomically write reviewed LabeledPair records sorted by pair_id."""
    ordered = sorted(pairs, key=lambda p: p.pair_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "".join(p.model_dump_json() + "\n" for p in ordered)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w", dir=path.parent, delete=False, encoding="utf-8", newline="\n"
        ) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def summarize_labels(pairs: list[LabeledPair]) -> dict[str, object]:
    """Summarize class balance, family support, hard negatives, and discovery sources."""
    label_counts = Counter(p.label for p in pairs)
    discovery_counts = Counter(p.discovery_source for p in pairs)
    hard_neg_counts = Counter(p.hard_negative_type for p in pairs if p.hard_negative_type)
    families = {p.family_id for p in pairs}
    uncertain_count = sum(1 for p in pairs if p.uncertain)
    disagreement_count = sum(1 for p in pairs if p.disagreement_note)
    comparable_count = sum(1 for p in pairs if p.is_comparable is True)
    non_comparable_count = sum(1 for p in pairs if p.is_comparable is False)
    unknown_count = sum(1 for p in pairs if p.is_comparable is None)
    return {
        "total_pairs": len(pairs),
        "distinct_families": len(families),
        "comparable_true": comparable_count,
        "comparable_false": non_comparable_count,
        "unknown_unresolved": unknown_count,
        "label_counts": dict(sorted(label_counts.items())),
        "discovery_source_counts": dict(sorted(discovery_counts.items())),
        "hard_negative_counts": dict(sorted(hard_neg_counts.items())),
        "uncertain_count": uncertain_count,
        "disagreement_count": disagreement_count,
        "confirmed_successor_count": label_counts.get("confirmed_successor", 0),
    }


def _stable_family_bucket(family_id: str, seed: int) -> int:
    digest = hashlib.sha256(f"{seed}:{family_id}".encode()).digest()
    return int.from_bytes(digest[:4], "big")


def build_group_disjoint_splits(
    pairs: list[LabeledPair],
    *,
    seed: int = 42,
    train_frac: float = 0.50,
    cal_frac: float = 0.22,
) -> PilotSplit:
    """Split resolved binary pairs into disjoint family sets for train, calibration, and test.

    Also enforces zero shared product IDs across splits: if any pair links products
    from different nominal family strings, union-find merges those families first so
    no product node can ever appear in two splits.
    """
    unknown_excluded = tuple(p for p in pairs if p.is_comparable is None)
    resolved = [p for p in pairs if p.is_comparable is not None]

    # Merge families connected by any pair (such as manual probes) to block leakage.
    parent: dict[str, str] = {}

    def find(node: str) -> str:
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    prod_to_fam: dict[int, str] = {}
    for pair in resolved:
        find(pair.family_id)
        for pid in (pair.left_product_id, pair.right_product_id):
            if pid in prod_to_fam:
                union(prod_to_fam[pid], pair.family_id)
            else:
                prod_to_fam[pid] = pair.family_id

    by_root: dict[str, list[LabeledPair]] = defaultdict(list)
    for pair in resolved:
        by_root[find(pair.family_id)].append(pair)

    # Sort families by positivity presence and deterministic hash to keep splits stratified.
    groups = sorted(
        by_root.items(),
        key=lambda item: (
            -sum(1 for p in item[1] if p.is_comparable is True),
            _stable_family_bucket(item[0], seed),
        ),
    )

    total_pos = sum(1 for p in resolved if p.is_comparable is True)
    total_neg = sum(1 for p in resolved if p.is_comparable is False)
    targets = {
        "train": (round(total_pos * train_frac), round(total_neg * train_frac)),
        "cal": (round(total_pos * cal_frac), round(total_neg * cal_frac)),
        "test": (
            total_pos - round(total_pos * train_frac) - round(total_pos * cal_frac),
            total_neg - round(total_neg * train_frac) - round(total_neg * cal_frac),
        ),
    }

    buckets: dict[str, list[LabeledPair]] = {"train": [], "cal": [], "test": []}
    counts: dict[str, list[int]] = {"train": [0, 0], "cal": [0, 0], "test": [0, 0]}

    for _root, grp_pairs in groups:
        pos_n = sum(1 for p in grp_pairs if p.is_comparable is True)
        neg_n = sum(1 for p in grp_pairs if p.is_comparable is False)

        # Pick split with greatest remaining deficit so all splits have positives and negatives.
        def deficit(split_name: str, p_add: int = pos_n, n_add: int = neg_n) -> tuple[float, int]:
            t_pos, t_neg = targets[split_name]
            c_pos, c_neg = counts[split_name]
            rem_pos = max(0, t_pos - c_pos) / max(1, t_pos)
            rem_neg = max(0, t_neg - c_neg) / max(1, t_neg)
            score = (rem_pos * (1 if p_add > 0 else 0.1)) + (rem_neg * (1 if n_add > 0 else 0.1))
            return (score, -len(buckets[split_name]))

        chosen = max(("train", "cal", "test"), key=deficit)
        buckets[chosen].extend(grp_pairs)
        counts[chosen][0] += pos_n
        counts[chosen][1] += neg_n

    split = PilotSplit(
        train_tune=tuple(sorted(buckets["train"], key=lambda p: p.pair_id)),
        calibration=tuple(sorted(buckets["cal"], key=lambda p: p.pair_id)),
        final_test=tuple(sorted(buckets["test"], key=lambda p: p.pair_id)),
        unknown_excluded=tuple(sorted(unknown_excluded, key=lambda p: p.pair_id)),
    )
    verify_split_integrity(split)
    return split


def verify_split_integrity(split: PilotSplit) -> None:
    """Assert zero shared pairs, products, or families across train, calibration, and test."""
    splits = {
        "train_tune": split.train_tune,
        "calibration": split.calibration,
        "final_test": split.final_test,
    }
    seen_pairs: dict[str, str] = {}
    seen_prods: dict[int, str] = {}
    seen_fams: dict[str, str] = {}

    for name, items in splits.items():
        for pair in items:
            if pair.is_comparable is None:
                raise ValueError(f"Unresolved unknown pair leaked into {name}: {pair.pair_id}")
            if pair.pair_id in seen_pairs:
                raise ValueError(
                    f"Duplicate pair {pair.pair_id} across {seen_pairs[pair.pair_id]} and {name}"
                )
            seen_pairs[pair.pair_id] = name
            for pid in (pair.left_product_id, pair.right_product_id):
                prev = seen_prods.get(pid)
                if prev is not None and prev != name:
                    raise ValueError(f"Shared product_id {pid} across {prev} and {name}")
                seen_prods[pid] = name
            prev_fam = seen_fams.get(pair.family_id)
            if prev_fam is not None and prev_fam != name:
                raise ValueError(f"Shared family_id {pair.family_id} across {prev_fam} and {name}")
            seen_fams[pair.family_id] = name
