"""Frozen regularized logistic regression bundle schema, provenance, and training export."""

from __future__ import annotations

import hashlib
import json
import math
import platform
import subprocess
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from services.ml.matching.baseline import token_jaccard
from services.ml.matching.cohort import COHORT_ID, load_cohort_products
from services.ml.matching.experiment import (
    FEATURE_NAMES,
    cluster_bootstrap_precision_lcb,
    compute_average_precision,
    compute_precision_at_k,
    extract_pair_features,
)
from services.ml.matching.labeling import build_group_disjoint_splits, load_labeled_pairs
from services.ml.matching.prospective_eval import (
    FEATURE_VERSION,
    compute_feature_schema_sha256,
)
from services.ml.matching.schema import LabeledPair

if TYPE_CHECKING:
    from services.ml.matching.frozen_scoring import VerifiedFrozenBundle

BUNDLE_SCHEMA_VERSION: Literal[1] = 1
RAW_SCORE_TRANSFORM: Literal["logistic_sigmoid_on_standardized_features"] = (
    "logistic_sigmoid_on_standardized_features"
)
SCORE_KIND: Literal["uncalibrated_logistic_score"] = "uncalibrated_logistic_score"
DEFAULT_FROZEN_BUNDLE_PATH = Path("services/ml/matching/pilot_logreg_bundle.v1.json")
SPLIT_KEYS: tuple[str, ...] = ("train_tune", "calibration", "final_test", "unknown_excluded")
FEATURE_CODE_PATHS: tuple[str, ...] = (
    "services/ml/matching/experiment.py",
    "services/ml/matching/baseline.py",
    "services/ml/matching/cohort.py",
    "services/ml/matching/labeling.py",
    "services/ml/matching/schema.py",
    "services/streaming/spark_jobs.py",
    "services/ml/matching/model_bundle.py",
    "services/ml/matching/frozen_scoring.py",
)

_HEX64_RE = r"^[0-9a-f]{64}$"
_REPO_ROOT = Path(__file__).resolve().parents[3]


def resolve_repo_root(repo_root: Path | None = None) -> Path:
    """Return an explicit repo root or resolve it relative to this module."""
    return repo_root.resolve() if repo_root is not None else _REPO_ROOT


def sha256_file(path: Path) -> str:
    """Compute lowercase hexadecimal SHA-256 over raw file bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def compute_canonical_sha256(payload: Any) -> str:
    """Compute canonical SHA-256 over deterministic ASCII JSON."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_split_assignments_sha256(split_assignments: Mapping[str, Sequence[str]]) -> str:
    """Compute canonical SHA-256 over sorted split pair assignments."""
    normalized = {key: list(split_assignments[key]) for key in sorted(split_assignments)}
    return compute_canonical_sha256(normalized)


def compute_feature_implementation_digest_from_map(digests: Mapping[str, str]) -> str:
    """Compute canonical SHA-256 over sorted (path, sha256) pairs."""
    ordered_pairs = [[path, digests[path]] for path in sorted(digests)]
    return compute_canonical_sha256(ordered_pairs)


def compute_feature_implementation_sha256(
    repo_root: Path | None = None,
) -> tuple[str, dict[str, str]]:
    """Hash all feature-relevant source files and return (aggregate_sha256, per_file_digests)."""
    root = resolve_repo_root(repo_root)
    digests: dict[str, str] = {}
    for rel_path in sorted(FEATURE_CODE_PATHS):
        file_path = root / rel_path
        if not file_path.is_file():
            raise FileNotFoundError(f"Feature implementation file missing: {file_path}")
        digests[rel_path] = sha256_file(file_path)
    return compute_feature_implementation_digest_from_map(digests), digests


def compute_model_parameters_sha256(
    *,
    schema_version: int,
    model_family: str,
    feature_version: str,
    feature_names: Sequence[str],
    feature_schema_sha256: str,
    classes: Sequence[int],
    positive_class: int,
    raw_score_transform: str,
    score_kind: str,
    threshold_scale: str,
    probability_calibrated: bool,
    scaler_mean: Sequence[float],
    scaler_scale: Sequence[float],
    coefficients: Sequence[float],
    intercept: float,
    frozen_threshold: float,
) -> str:
    """Compute canonical SHA-256 binding parameters, feature schema, transform, and threshold."""
    payload = {
        "schema_version": schema_version,
        "model_family": model_family,
        "feature_version": feature_version,
        "feature_names": list(feature_names),
        "feature_schema_sha256": feature_schema_sha256,
        "classes": list(classes),
        "positive_class": positive_class,
        "raw_score_transform": raw_score_transform,
        "score_kind": score_kind,
        "threshold_scale": threshold_scale,
        "probability_calibrated": probability_calibrated,
        "scaler_mean": list(scaler_mean),
        "scaler_scale": list(scaler_scale),
        "coefficients": list(coefficients),
        "intercept": intercept,
        "frozen_threshold": frozen_threshold,
    }
    return compute_canonical_sha256(payload)


def compute_bundle_model_parameters_sha256(bundle: FrozenModelBundle) -> str:
    """Compute canonical parameter SHA-256 directly from a FrozenModelBundle."""
    return compute_model_parameters_sha256(
        schema_version=bundle.schema_version,
        model_family=bundle.model_family,
        feature_version=bundle.feature_version,
        feature_names=bundle.feature_names,
        feature_schema_sha256=bundle.feature_schema_sha256,
        classes=bundle.classes,
        positive_class=bundle.positive_class,
        raw_score_transform=bundle.raw_score_transform,
        score_kind=bundle.score_kind,
        threshold_scale=bundle.threshold_scale,
        probability_calibrated=bundle.probability_calibrated,
        scaler_mean=bundle.scaler_mean,
        scaler_scale=bundle.scaler_scale,
        coefficients=bundle.coefficients,
        intercept=bundle.intercept,
        frozen_threshold=bundle.frozen_threshold,
    )


def compute_bundle_content_sha256(bundle: FrozenModelBundle) -> str:
    """Compute canonical SHA-256 of the entire bundle payload excluding bundle_content_sha256."""
    payload = bundle.model_dump(mode="json")
    payload.pop("bundle_content_sha256", None)
    payload["provenance"]["trained_at"] = bundle.provenance.trained_at.astimezone(UTC).isoformat()
    return compute_canonical_sha256(payload)


class PilotModelDiagnostics(BaseModel):
    """Inspected pilot diagnostics recorded strictly for reference, never prospective proof."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    is_inspected_pilot_diagnostic: Literal[True] = True
    train_tune_pairs: int = Field(ge=0)
    calibration_pairs: int = Field(ge=0)
    final_test_pairs: int = Field(ge=0)
    final_test_families: int = Field(ge=0)
    logreg_calibration_ap: float = Field(ge=0.0, le=1.0)
    logreg_test_ap: float = Field(ge=0.0, le=1.0)
    logreg_test_p10: float = Field(ge=0.0, le=1.0)
    logreg_test_p20: float = Field(ge=0.0, le=1.0)
    logreg_test_hp_yield: int = Field(ge=0)
    logreg_test_hp_precision: float | None = Field(default=None, ge=0.0, le=1.0)
    logreg_test_hp_lcb_95: float | None = Field(default=None, ge=0.0, le=1.0)
    baseline_test_ap: float = Field(ge=0.0, le=1.0)
    offline_challenger_name: str = "hist-gbdt-shallow-v1"
    offline_challenger_test_ap: float | None = Field(default=None, ge=0.0, le=1.0)


class ModelBundleProvenance(BaseModel):
    """Immutable training provenance, dataset digests, code digests, and git status."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    trained_at: datetime
    cohort: str = Field(min_length=1)
    data_version: str = Field(min_length=1)
    label_version: str = Field(min_length=1)
    source_state_sha256: str = Field(pattern=_HEX64_RE)
    cohort_sha256: str = Field(pattern=_HEX64_RE)
    labels_sha256: str = Field(pattern=_HEX64_RE)
    split_seed: int
    split_assignments: dict[str, tuple[str, ...]]
    split_assignments_sha256: str = Field(pattern=_HEX64_RE)
    code_file_digests: dict[str, str]
    feature_implementation_sha256: str = Field(pattern=_HEX64_RE)
    base_git_commit: str = Field(pattern=r"^([0-9a-f]{40}|unknown)$")
    working_tree_dirty: bool
    dirty_paths: tuple[str, ...]
    training_environment: dict[str, str]
    hyperparameters: dict[str, str | int | float]
    pilot_diagnostics: PilotModelDiagnostics

    @field_validator("trained_at")
    @classmethod
    def _require_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("trained_at must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _validate_provenance(self) -> ModelBundleProvenance:
        if set(self.split_assignments.keys()) != set(SPLIT_KEYS):
            raise ValueError(f"split_assignments keys must equal {SPLIT_KEYS}")
        seen_pairs: set[str] = set()
        for split_name, pair_ids in self.split_assignments.items():
            if tuple(sorted(set(pair_ids))) != pair_ids:
                raise ValueError(f"split_assignments[{split_name!r}] must be sorted and unique")
            overlap = seen_pairs & set(pair_ids)
            if overlap:
                raise ValueError(f"Duplicate pair_id across splits: {sorted(overlap)[:3]}")
            seen_pairs.update(pair_ids)
        if set(self.code_file_digests.keys()) != set(FEATURE_CODE_PATHS):
            raise ValueError("code_file_digests must cover exact FEATURE_CODE_PATHS")
        for path_key, digest in self.code_file_digests.items():
            if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
                raise ValueError(f"Invalid SHA-256 digest for {path_key}")
        if self.working_tree_dirty and not self.dirty_paths:
            raise ValueError("dirty_paths cannot be empty when working_tree_dirty is True")
        if not self.working_tree_dirty and self.dirty_paths:
            raise ValueError("dirty_paths must be empty when working_tree_dirty is False")
        required_env = {"python_version", "sklearn_version", "numpy_version", "platform"}
        if not required_env.issubset(self.training_environment.keys()):
            raise ValueError(f"training_environment missing keys: {sorted(required_env)}")
        return self


class FrozenModelBundle(BaseModel):
    """Frozen standardized logistic model bundle for pure-Python scoring."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    schema_version: Literal[1] = 1
    bundle_id: str = Field(min_length=3, max_length=160)
    model_version: str = Field(min_length=3, max_length=120)
    model_family: Literal["standardized_logistic_regression"] = (
        "standardized_logistic_regression"
    )
    cohort: str = Field(min_length=1)
    feature_version: str = Field(min_length=1)
    feature_names: tuple[str, ...]
    feature_schema_sha256: str = Field(pattern=_HEX64_RE)
    classes: tuple[int, int] = (0, 1)
    positive_class: Literal[1] = 1
    raw_score_transform: Literal["logistic_sigmoid_on_standardized_features"] = (
        "logistic_sigmoid_on_standardized_features"
    )
    score_kind: Literal["uncalibrated_logistic_score"] = "uncalibrated_logistic_score"
    threshold_scale: Literal["uncalibrated_logistic_score"] = "uncalibrated_logistic_score"
    probability_calibrated: Literal[False] = False
    scaler_mean: tuple[float, ...]
    scaler_scale: tuple[float, ...]
    coefficients: tuple[float, ...]
    intercept: float
    frozen_threshold: float = Field(ge=0.0, le=1.0)
    gate_status: Literal["shadow_only", "blocked"] = "shadow_only"
    gate_reasons: tuple[str, ...]
    provenance: ModelBundleProvenance
    model_parameters_sha256: str = Field(pattern=_HEX64_RE)
    bundle_content_sha256: str = Field(pattern=_HEX64_RE)

    @model_validator(mode="after")
    def _validate_bundle(self) -> FrozenModelBundle:
        if self.classes != (0, 1):
            raise ValueError("classes must equal (0, 1)")
        n_features = len(self.feature_names)
        if n_features == 0:
            raise ValueError("feature_names cannot be empty")
        if len(self.scaler_mean) != n_features:
            raise ValueError("scaler_mean length must match feature_names")
        if len(self.scaler_scale) != n_features:
            raise ValueError("scaler_scale length must match feature_names")
        if len(self.coefficients) != n_features:
            raise ValueError("coefficients length must match feature_names")
        for val in (*self.scaler_mean, *self.coefficients, self.intercept, self.frozen_threshold):
            if not math.isfinite(val):
                raise ValueError("Model parameters must be finite")
        for scale in self.scaler_scale:
            if not math.isfinite(scale) or scale <= 0.0:
                raise ValueError("scaler_scale entries must be finite and strictly positive")
        if not self.gate_reasons:
            raise ValueError(
                "gate_reasons cannot be empty while gate_status is shadow_only/blocked"
            )
        if self.provenance.cohort != self.cohort:
            raise ValueError("provenance.cohort must match bundle.cohort")
        return self


def _inspect_git_state(repo_root: Path) -> tuple[str, bool, tuple[str, ...]]:
    head_proc = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    commit = head_proc.stdout.strip() if head_proc.returncode == 0 else "unknown"
    if len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit):
        commit = "unknown"

    status_proc = subprocess.run(
        ["git", "status", "--porcelain=v1", "-z", "-uall"],
        cwd=repo_root,
        capture_output=True,
        text=False,
        check=False,
    )
    if status_proc.returncode != 0:
        return commit, True, ("<git_status_unavailable>",)

    raw_entries = status_proc.stdout.split(b"\x00")
    dirty: list[str] = []
    idx = 0
    while idx < len(raw_entries):
        entry = raw_entries[idx]
        idx += 1
        if not entry:
            continue
        decoded = entry.decode("utf-8", errors="replace")
        if len(decoded) < 4:
            continue
        status_code = decoded[:2]
        rel_path = decoded[3:].replace("\\", "/")
        dirty.append(rel_path)
        if status_code[0] in {"R", "C"} and idx < len(raw_entries):
            # Rename or copy records carry a second NUL-delimited path.
            extra = raw_entries[idx].decode("utf-8", errors="replace").replace("\\", "/")
            if extra:
                dirty.append(extra)
            idx += 1

    unique_dirty = tuple(sorted(set(dirty)))
    return commit, bool(unique_dirty), unique_dirty


def _write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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


def train_and_export_logistic_bundle(
    *,
    cohort_path: Path,
    labels_path: Path,
    state_sha256: str,
    out_path: Path = DEFAULT_FROZEN_BUNDLE_PATH,
    seed: int = 42,
    as_of: datetime | None = None,
    repo_root: Path | None = None,
    data_version: str = "us-beverages-cohort-v1",
    label_version: str = "us-beverages-pilot-v1",
) -> VerifiedFrozenBundle:
    """Fit the real GroupKFold-tuned logistic pipeline and export a verified JSON bundle."""
    if not cohort_path.is_file():
        raise FileNotFoundError(f"Cohort file not found: {cohort_path}")
    if not labels_path.is_file():
        raise FileNotFoundError(f"Labels file not found: {labels_path}")
    if len(state_sha256) != 64 or any(c not in "0123456789abcdef" for c in state_sha256):
        raise ValueError("state_sha256 must be a 64-character lowercase hexadecimal digest")

    try:
        import numpy as np
        import sklearn
        from sklearn.ensemble import HistGradientBoostingClassifier
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import GroupKFold
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
    except ImportError as exc:
        raise RuntimeError(
            "scikit-learn and numpy are required to train and export the frozen logistic bundle. "
            "Run with data/native-ml-py312/Scripts/python.exe."
        ) from exc

    now_utc = as_of.astimezone(UTC) if as_of is not None else datetime.now(UTC)
    resolved_root = resolve_repo_root(repo_root)
    products = load_cohort_products(cohort_path)
    prod_by_id = {p.product_id: p for p in products}
    labels = load_labeled_pairs(labels_path)
    split = build_group_disjoint_splits(labels, seed=seed)

    def encode(items: tuple[LabeledPair, ...]) -> tuple[Any, list[int], list[str], list[float]]:
        rows: list[tuple[float, ...]] = []
        y: list[int] = []
        fams: list[str] = []
        base_scores: list[float] = []
        for pair in items:
            if pair.left_product_id not in prod_by_id or pair.right_product_id not in prod_by_id:
                raise ValueError(
                    f"Labeled pair {pair.pair_id} references product missing from {cohort_path}"
                )
            left = prod_by_id[pair.left_product_id]
            right = prod_by_id[pair.right_product_id]
            rows.append(extract_pair_features(left, right))
            y.append(1 if pair.is_comparable else 0)
            fams.append(pair.family_id)
            score, _ = token_jaccard(left.product_name, right.product_name)
            base_scores.append(score)
        return np.asarray(rows, dtype=float), y, fams, base_scores

    x_train, y_train, fam_train, _ = encode(split.train_tune)
    x_cal, y_cal, fam_cal, _ = encode(split.calibration)
    x_test, y_test, fam_test, base_test = encode(split.final_test)

    if len(set(y_train)) < 2 or len(set(fam_train)) < 2:
        raise ValueError("train_tune split requires at least two classes and two families")

    n_splits = min(5, len(set(fam_train)))
    gkf = GroupKFold(n_splits=n_splits)
    c_grid = (0.05, 0.2, 1.0, 5.0)
    best_c = 1.0
    best_cv_ap = -1.0
    y_train_arr = np.asarray(y_train, dtype=int)
    fam_train_arr = np.asarray(fam_train)
    for c_val in c_grid:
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

    # Fit offline HistGBDT challenger only to record reference separation from logistic serving.
    tree_model = HistGradientBoostingClassifier(
        max_depth=3,
        max_iter=40,
        min_samples_leaf=8,
        l2_regularization=2.0,
        random_state=42,
    )
    tree_model.fit(x_train, y_train_arr)

    logreg_cal_scores = [float(p) for p in logreg.predict_proba(x_cal)[:, 1]]
    logreg_test_scores = [float(p) for p in logreg.predict_proba(x_test)[:, 1]]
    tree_test_scores = [float(p) for p in tree_model.predict_proba(x_test)[:, 1]]

    # Freeze logistic high-priority threshold strictly on calibration split before final_test.
    frozen_threshold = 0.85
    for cand_thr in (0.70, 0.75, 0.80, 0.85, 0.90):
        flagged_cal = [s >= cand_thr for s in logreg_cal_scores]
        prec_cal, _ = cluster_bootstrap_precision_lcb(y_cal, flagged_cal, fam_cal)
        if prec_cal is not None and prec_cal >= 0.90 and sum(flagged_cal) >= 5:
            frozen_threshold = cand_thr
            break

    base_ap = compute_average_precision(y_test, base_test)
    logreg_cal_ap = compute_average_precision(y_cal, logreg_cal_scores)
    logreg_test_ap = compute_average_precision(y_test, logreg_test_scores)
    logreg_test_p10 = compute_precision_at_k(y_test, logreg_test_scores, 10)
    logreg_test_p20 = compute_precision_at_k(y_test, logreg_test_scores, 20)
    logreg_flagged = [s >= frozen_threshold for s in logreg_test_scores]
    logreg_hp_prec, logreg_hp_lcb = cluster_bootstrap_precision_lcb(
        y_test, logreg_flagged, fam_test
    )
    tree_test_ap = compute_average_precision(y_test, tree_test_scores)

    gate_reasons: list[str] = []
    if logreg_hp_prec is None or logreg_hp_prec < 0.95:
        gate_reasons.append(f"high_priority_precision_below_95pct_target ({logreg_hp_prec})")
    if logreg_hp_lcb is None or logreg_hp_lcb < 0.90:
        gate_reasons.append(f"group_aware_95_lcb_below_90pct_target ({logreg_hp_lcb})")
    gate_reasons.append("probability_calibrated_false_uncalibrated_logistic_score_only")
    gate_reasons.append("prospective_capture_cohort_pending")
    gate_reasons.append("reviewer_time_budget_pilot_unmeasured")
    gate_reasons.append("single_pass_metadata_labels_not_independently_adjudicated")
    gate_reasons.append("inspected_pilot_holdout_not_prospective_validation")
    gate_reasons.append("family_bootstrap_descriptive_not_population_coverage")

    if logreg_test_ap <= base_ap:
        gate_reasons.append(
            f"model_did_not_beat_baseline_ap ({logreg_test_ap:.4f} <= {base_ap:.4f})"
        )
        gate_status: Literal["shadow_only", "blocked"] = "blocked"
    else:
        gate_status = "shadow_only"

    scaler = logreg.named_steps["standardscaler"]
    lr = logreg.named_steps["logisticregression"]
    if tuple(int(c) for c in lr.classes_) != (0, 1):
        raise ValueError(f"Unexpected logistic classes: {tuple(lr.classes_)}")

    scaler_mean = tuple(float(v) for v in scaler.mean_.tolist())
    scaler_scale = tuple(float(v) for v in scaler.scale_.tolist())
    coefficients = tuple(float(v) for v in lr.coef_[0].tolist())
    intercept = float(lr.intercept_[0])

    feature_schema_sha = compute_feature_schema_sha256(FEATURE_NAMES)
    model_version = f"logreg-l2-c{best_c}-v1"
    model_params_sha = compute_model_parameters_sha256(
        schema_version=BUNDLE_SCHEMA_VERSION,
        model_family="standardized_logistic_regression",
        feature_version=FEATURE_VERSION,
        feature_names=FEATURE_NAMES,
        feature_schema_sha256=feature_schema_sha,
        classes=(0, 1),
        positive_class=1,
        raw_score_transform=RAW_SCORE_TRANSFORM,
        score_kind=SCORE_KIND,
        threshold_scale=SCORE_KIND,
        probability_calibrated=False,
        scaler_mean=scaler_mean,
        scaler_scale=scaler_scale,
        coefficients=coefficients,
        intercept=intercept,
        frozen_threshold=frozen_threshold,
    )

    split_assignments = {
        "train_tune": tuple(p.pair_id for p in split.train_tune),
        "calibration": tuple(p.pair_id for p in split.calibration),
        "final_test": tuple(p.pair_id for p in split.final_test),
        "unknown_excluded": tuple(p.pair_id for p in split.unknown_excluded),
    }
    split_sha = compute_split_assignments_sha256(split_assignments)
    feature_impl_sha, code_digests = compute_feature_implementation_sha256(resolved_root)
    base_commit, is_dirty, dirty_paths = _inspect_git_state(resolved_root)

    provenance = ModelBundleProvenance(
        trained_at=now_utc,
        cohort=COHORT_ID,
        data_version=data_version,
        label_version=label_version,
        source_state_sha256=state_sha256,
        cohort_sha256=sha256_file(cohort_path),
        labels_sha256=sha256_file(labels_path),
        split_seed=seed,
        split_assignments=split_assignments,
        split_assignments_sha256=split_sha,
        code_file_digests=code_digests,
        feature_implementation_sha256=feature_impl_sha,
        base_git_commit=base_commit,
        working_tree_dirty=is_dirty,
        dirty_paths=dirty_paths,
        training_environment={
            "python_version": platform.python_version(),
            "sklearn_version": str(sklearn.__version__),
            "numpy_version": str(np.__version__),
            "platform": platform.platform(),
        },
        hyperparameters={
            "penalty": "l2",
            "solver": str(lr.solver),
            "best_c": float(best_c),
            "candidate_c_grid": ",".join(str(c) for c in c_grid),
            "cv_strategy": f"GroupKFold(n_splits={n_splits})",
            "cv_best_ap": round(float(best_cv_ap), 6),
            "max_iter": 1000,
            "random_state": 42,
            "scaler": "StandardScaler(with_mean=True,with_std=True)",
            "threshold_selection_split": "calibration",
            "threshold_target_precision": 0.90,
            "threshold_min_yield": 5,
            "frozen_threshold": float(frozen_threshold),
        },
        pilot_diagnostics=PilotModelDiagnostics(
            is_inspected_pilot_diagnostic=True,
            train_tune_pairs=len(split.train_tune),
            calibration_pairs=len(split.calibration),
            final_test_pairs=len(split.final_test),
            final_test_families=len({p.family_id for p in split.final_test}),
            logreg_calibration_ap=round(logreg_cal_ap, 4),
            logreg_test_ap=round(logreg_test_ap, 4),
            logreg_test_p10=round(logreg_test_p10, 4),
            logreg_test_p20=round(logreg_test_p20, 4),
            logreg_test_hp_yield=sum(logreg_flagged),
            logreg_test_hp_precision=logreg_hp_prec,
            logreg_test_hp_lcb_95=logreg_hp_lcb,
            baseline_test_ap=round(base_ap, 4),
            offline_challenger_name="hist-gbdt-shallow-v1",
            offline_challenger_test_ap=round(tree_test_ap, 4),
        ),
    )

    placeholder = "0" * 64
    draft_bundle = FrozenModelBundle(
        schema_version=BUNDLE_SCHEMA_VERSION,
        bundle_id=f"bundle-{model_version}-{model_params_sha[:12]}",
        model_version=model_version,
        model_family="standardized_logistic_regression",
        cohort=COHORT_ID,
        feature_version=FEATURE_VERSION,
        feature_names=FEATURE_NAMES,
        feature_schema_sha256=feature_schema_sha,
        classes=(0, 1),
        positive_class=1,
        raw_score_transform=RAW_SCORE_TRANSFORM,
        score_kind=SCORE_KIND,
        threshold_scale=SCORE_KIND,
        probability_calibrated=False,
        scaler_mean=scaler_mean,
        scaler_scale=scaler_scale,
        coefficients=coefficients,
        intercept=intercept,
        frozen_threshold=frozen_threshold,
        gate_status=gate_status,
        gate_reasons=tuple(gate_reasons),
        provenance=provenance,
        model_parameters_sha256=model_params_sha,
        bundle_content_sha256=placeholder,
    )
    content_sha = compute_bundle_content_sha256(draft_bundle)
    final_bundle = draft_bundle.model_copy(update={"bundle_content_sha256": content_sha})

    _write_text_atomic(out_path, final_bundle.model_dump_json(indent=2) + "\n")

    from services.ml.matching.frozen_scoring import load_and_verify_frozen_bundle

    return load_and_verify_frozen_bundle(
        out_path,
        expected_model_parameters_sha256=model_params_sha,
        expected_model_version=model_version,
        expected_cohort=COHORT_ID,
        verify_code_digests=True,
        repo_root=resolved_root,
    )
