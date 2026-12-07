"""Pure-Python frozen logistic bundle verification and inference with zero sklearn/numpy imports."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from services.ml.matching.experiment import FEATURE_NAMES, extract_pair_features
from services.ml.matching.model_bundle import (
    DEFAULT_FROZEN_BUNDLE_PATH,
    FEATURE_CODE_PATHS,
    SPLIT_KEYS,
    FrozenModelBundle,
    compute_bundle_content_sha256,
    compute_bundle_model_parameters_sha256,
    compute_feature_implementation_digest_from_map,
    compute_feature_implementation_sha256,
    compute_split_assignments_sha256,
)
from services.ml.matching.prospective_eval import compute_feature_schema_sha256
from services.ml.matching.schema import CohortProduct

_FORBIDDEN_BINARY_EXTENSIONS = frozenset({".pkl", ".pickle", ".joblib", ".npy", ".npz"})


class FrozenScoringError(ValueError):
    """Raised when a frozen model bundle or feature vector fails integrity checks."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class VerifiedFrozenBundle:
    """Verified frozen logistic bundle paired with the SHA-256 digest of its file bytes."""

    bundle: FrozenModelBundle
    bundle_file_sha256: str


def _compute_live_feature_digests(repo_root: Path | None) -> tuple[str, dict[str, str]]:
    try:
        return compute_feature_implementation_sha256(repo_root=repo_root)
    except FileNotFoundError as exc:
        raise FrozenScoringError("missing_feature_code_file", str(exc)) from exc


def verify_frozen_bundle(
    bundle: FrozenModelBundle,
    *,
    expected_model_parameters_sha256: str | None = None,
    expected_model_version: str | None = None,
    expected_cohort: str | None = "US:en:beverages",
    verify_code_digests: bool = False,
    repo_root: Path | None = None,
) -> None:
    """Verify schema alignment, canonical parameter/content hashes, and optional code digests."""
    if bundle.feature_names != FEATURE_NAMES:
        raise FrozenScoringError(
            "feature_names_mismatch",
            f"Bundle feature_names drifted from runtime FEATURE_NAMES ({bundle.feature_names!r})",
        )
    expected_schema_sha = compute_feature_schema_sha256(FEATURE_NAMES)
    if bundle.feature_schema_sha256 != expected_schema_sha:
        raise FrozenScoringError(
            "feature_schema_mismatch",
            "Bundle feature_schema_sha256 does not match frozen FEATURE_NAMES",
        )
    if set(bundle.provenance.split_assignments.keys()) != set(SPLIT_KEYS):
        raise FrozenScoringError(
            "invalid_split_assignments",
            "Bundle split_assignments keys do not match expected split structure",
        )
    actual_split_sha = compute_split_assignments_sha256(bundle.provenance.split_assignments)
    if bundle.provenance.split_assignments_sha256 != actual_split_sha:
        raise FrozenScoringError(
            "split_assignments_hash_mismatch",
            "Bundle split_assignments_sha256 does not match recorded split_assignments",
        )
    if set(bundle.provenance.code_file_digests.keys()) != set(FEATURE_CODE_PATHS):
        raise FrozenScoringError(
            "invalid_code_digests",
            "Bundle code_file_digests does not cover exact FEATURE_CODE_PATHS",
        )
    actual_impl_from_map = compute_feature_implementation_digest_from_map(
        bundle.provenance.code_file_digests
    )
    if bundle.provenance.feature_implementation_sha256 != actual_impl_from_map:
        raise FrozenScoringError(
            "feature_implementation_hash_mismatch",
            "Bundle feature_implementation_sha256 does not match code_file_digests",
        )

    actual_params_sha = compute_bundle_model_parameters_sha256(bundle)
    if bundle.model_parameters_sha256 != actual_params_sha:
        raise FrozenScoringError(
            "model_parameters_hash_mismatch",
            "Bundle model_parameters_sha256 does not match canonical model parameters",
        )

    actual_content_sha = compute_bundle_content_sha256(bundle)
    if bundle.bundle_content_sha256 != actual_content_sha:
        raise FrozenScoringError(
            "bundle_content_hash_mismatch",
            "Bundle bundle_content_sha256 does not match canonical bundle payload",
        )

    if (
        expected_model_parameters_sha256 is not None
        and bundle.model_parameters_sha256 != expected_model_parameters_sha256
    ):
        raise FrozenScoringError(
            "expected_model_parameters_hash_mismatch",
            f"Expected model_parameters_sha256 {expected_model_parameters_sha256}, "
            f"got {bundle.model_parameters_sha256}",
        )
    if expected_model_version is not None and bundle.model_version != expected_model_version:
        raise FrozenScoringError(
            "model_version_mismatch",
            f"Expected model_version {expected_model_version!r}, got {bundle.model_version!r}",
        )
    if expected_cohort is not None and bundle.cohort != expected_cohort:
        raise FrozenScoringError(
            "cohort_mismatch",
            f"Expected cohort {expected_cohort!r}, got {bundle.cohort!r}",
        )

    if verify_code_digests:
        live_impl_sha, live_digests = _compute_live_feature_digests(repo_root)
        if (
            live_digests != bundle.provenance.code_file_digests
            or live_impl_sha != bundle.provenance.feature_implementation_sha256
        ):
            raise FrozenScoringError(
                "code_digest_mismatch",
                "Live feature/scoring source files differ from bundle provenance digests",
            )


def load_and_verify_frozen_bundle(
    bundle_path: Path = DEFAULT_FROZEN_BUNDLE_PATH,
    *,
    expected_bundle_sha256: str | None = None,
    expected_model_parameters_sha256: str | None = None,
    expected_model_version: str | None = None,
    expected_cohort: str | None = "US:en:beverages",
    verify_code_digests: bool = False,
    repo_root: Path | None = None,
) -> VerifiedFrozenBundle:
    """Load, parse, and cryptographically verify a frozen JSON logistic model bundle.

    Note: ``expected_bundle_sha256`` validates ``bundle_file_sha256`` (raw file bytes),
    while ``bundle.bundle_content_sha256`` and ``bundle.model_parameters_sha256`` are
    always verified unconditionally against the canonical bundle content.
    """
    if bundle_path.suffix.lower() in _FORBIDDEN_BINARY_EXTENSIONS:
        raise FrozenScoringError(
            "unsupported_bundle_serialization",
            f"Binary or pickle serialization is forbidden for frozen bundles: {bundle_path}",
        )
    if not bundle_path.is_file():
        raise FrozenScoringError(
            "bundle_not_found", f"Frozen model bundle not found: {bundle_path}"
        )

    raw_bytes = bundle_path.read_bytes()
    file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    if expected_bundle_sha256 is not None and file_sha256 != expected_bundle_sha256:
        raise FrozenScoringError(
            "bundle_hash_mismatch",
            f"Bundle file SHA-256 mismatch: expected {expected_bundle_sha256}, got {file_sha256}",
        )

    try:
        decoded = raw_bytes.decode("utf-8")
        parsed = json.loads(decoded)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FrozenScoringError(
            "invalid_bundle_format",
            f"Bundle is not valid UTF-8 JSON ({bundle_path}): {exc}",
        ) from exc

    if not isinstance(parsed, dict):
        raise FrozenScoringError(
            "invalid_bundle_format",
            f"Bundle JSON root must be an object ({bundle_path})",
        )

    try:
        bundle = FrozenModelBundle.model_validate(parsed)
    except ValidationError as exc:
        raise FrozenScoringError(
            "invalid_bundle_schema", f"Invalid frozen bundle schema: {exc}"
        ) from exc

    verify_frozen_bundle(
        bundle,
        expected_model_parameters_sha256=expected_model_parameters_sha256,
        expected_model_version=expected_model_version,
        expected_cohort=expected_cohort,
        verify_code_digests=verify_code_digests,
        repo_root=repo_root,
    )
    return VerifiedFrozenBundle(bundle=bundle, bundle_file_sha256=file_sha256)


def _stable_sigmoid(logit: float) -> float:
    if logit >= 0.0:
        return 1.0 / (1.0 + math.exp(-logit))
    exp_val = math.exp(logit)
    return exp_val / (1.0 + exp_val)


def _assert_scoring_bundle_ready(bundle: FrozenModelBundle) -> None:
    if bundle.classes != (0, 1) or bundle.positive_class != 1:
        raise FrozenScoringError("invalid_bundle_classes", "Bundle classes must be (0, 1)")
    if bundle.probability_calibrated is not False:
        raise FrozenScoringError(
            "invalid_calibration_flag", "Frozen bundle cannot mark uncalibrated scores calibrated"
        )
    if bundle.feature_names != FEATURE_NAMES:
        raise FrozenScoringError("feature_names_mismatch", "Bundle feature_names mismatch")
    if bundle.feature_schema_sha256 != compute_feature_schema_sha256(FEATURE_NAMES):
        raise FrozenScoringError("feature_schema_mismatch", "Bundle feature_schema_sha256 mismatch")
    if bundle.model_parameters_sha256 != compute_bundle_model_parameters_sha256(bundle):
        raise FrozenScoringError(
            "model_parameters_hash_mismatch", "Bundle model_parameters_sha256 mismatch"
        )
    if bundle.bundle_content_sha256 != compute_bundle_content_sha256(bundle):
        raise FrozenScoringError(
            "bundle_content_hash_mismatch", "Bundle bundle_content_sha256 mismatch"
        )


def _score_validated_features(bundle: FrozenModelBundle, features: Sequence[float]) -> float:
    n_expected = len(bundle.feature_names)
    if len(features) != n_expected:
        raise FrozenScoringError(
            "feature_dimension_mismatch",
            f"Expected {n_expected} features, received {len(features)}",
        )
    logit = bundle.intercept
    for idx, (raw_val, mean, scale, coef) in enumerate(
        zip(
            features,
            bundle.scaler_mean,
            bundle.scaler_scale,
            bundle.coefficients,
            strict=True,
        )
    ):
        if isinstance(raw_val, bool) or not isinstance(raw_val, int | float):
            raise FrozenScoringError(
                "invalid_feature_value",
                f"Feature index {idx} must be a real number, got {type(raw_val).__name__}",
            )
        val = float(raw_val)
        if not math.isfinite(val):
            raise FrozenScoringError(
                "non_finite_feature_value",
                f"Feature index {idx} is not finite: {raw_val!r}",
            )
        if not math.isfinite(scale) or scale <= 0.0:
            raise FrozenScoringError(
                "invalid_scaler_scale",
                f"Bundle scaler_scale[{idx}] must be finite and > 0.0",
            )
        logit += coef * ((val - mean) / scale)
    if not math.isfinite(logit):
        raise FrozenScoringError("non_finite_logit", "Computed logit is not finite")
    return _stable_sigmoid(logit)


def score_feature_vector(bundle: FrozenModelBundle, features: Sequence[float]) -> float:
    """Score a single raw feature vector using the verified standardized logistic bundle."""
    _assert_scoring_bundle_ready(bundle)
    return _score_validated_features(bundle, features)


def score_cohort_pair(
    bundle: FrozenModelBundle, left: CohortProduct, right: CohortProduct
) -> float:
    """Extract deterministic pair features and return the uncalibrated logistic score."""
    feats = extract_pair_features(left, right)
    return score_feature_vector(bundle, feats)


def score_cohort_pairs(
    bundle: FrozenModelBundle,
    pairs: Sequence[tuple[CohortProduct, CohortProduct]],
) -> list[float]:
    """Score a batch of cohort product pairs deterministically in pure Python."""
    _assert_scoring_bundle_ready(bundle)
    return [
        _score_validated_features(bundle, extract_pair_features(l_prod, r_prod))
        for l_prod, r_prod in pairs
    ]


__all__ = [
    "DEFAULT_FROZEN_BUNDLE_PATH",
    "FrozenModelBundle",
    "FrozenScoringError",
    "VerifiedFrozenBundle",
    "compute_feature_implementation_sha256",
    "load_and_verify_frozen_bundle",
    "score_cohort_pair",
    "score_cohort_pairs",
    "score_feature_vector",
    "verify_frozen_bundle",
]
