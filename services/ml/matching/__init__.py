"""Bounded product-matching cohort extraction, labeling contracts, and M2 experiment."""

from __future__ import annotations

from services.ml.matching.schema import (
    CandidatePair,
    CohortCoverage,
    CohortProduct,
    LabeledPair,
    MatchingEvaluationSummary,
    MatchingQueueArtifact,
    MatchingQueueItem,
    RelationLabel,
)

__all__ = [
    "CandidatePair",
    "CohortCoverage",
    "CohortProduct",
    "LabeledPair",
    "MatchingEvaluationSummary",
    "MatchingQueueArtifact",
    "MatchingQueueItem",
    "RelationLabel",
]
