"""Tests for frozen logistic model bundle export, integrity checks, and pure-Python scoring."""

from __future__ import annotations

import builtins
import json
import math
import pickle
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

from services.ml.matching.cohort import COHORT_ID, load_cohort_products
from services.ml.matching.experiment import FEATURE_NAMES, extract_pair_features
from services.ml.matching.frozen_scoring import (
    DEFAULT_FROZEN_BUNDLE_PATH,
    FrozenScoringError,
    load_and_verify_frozen_bundle,
    score_cohort_pair,
    score_cohort_pairs,
    score_feature_vector,
)
from services.ml.matching.labeling import build_group_disjoint_splits, load_labeled_pairs
from services.ml.matching.model_bundle import (
    FEATURE_CODE_PATHS,
    FrozenModelBundle,
    compute_bundle_content_sha256,
    compute_bundle_model_parameters_sha256,
    train_and_export_logistic_bundle,
)
from services.ml.matching.schema import CohortProduct

_FAKE_SHA = "a" * 64


def _make_product(
    pid: int,
    *,
    code: str | None = None,
    name: str = "Crisp Lime Sparkler",
    brand: str = "Crisp Spring",
    norm_brand: str = "crispspring",
    family_id: str = "fam-1",
    qty_raw: str | None = "355 ml",
    norm_qty: float | None = 355.0,
    base_unit: str | None = "ml",
) -> CohortProduct:
    return CohortProduct(
        product_id=pid,
        code=code or f"0012345{pid:06d}",
        product_name=name,
        brands=brand,
        normalized_brand=norm_brand,
        family_id=family_id,
        categories_tags=("en:beverages", "en:waters"),
        quantity_raw=qty_raw,
        normalized_quantity=norm_qty,
        base_unit=base_unit,  # type: ignore[arg-type]
        us_price_count=2,
        snapshot_sha256=_FAKE_SHA,
    )


def _resign_bundle_dict(raw: dict[str, object]) -> dict[str, object]:
    """Recompute parameter and content hashes on a test copy without mutating real artifacts."""
    placeholder = "0" * 64
    raw_copy = json.loads(json.dumps(raw))
    raw_copy["model_parameters_sha256"] = placeholder
    raw_copy["bundle_content_sha256"] = placeholder
    parsed = FrozenModelBundle.model_validate(raw_copy)
    params_sha = compute_bundle_model_parameters_sha256(parsed)
    parsed_with_params = parsed.model_copy(update={"model_parameters_sha256": params_sha})
    content_sha = compute_bundle_content_sha256(parsed_with_params)
    final_bundle = parsed_with_params.model_copy(update={"bundle_content_sha256": content_sha})
    return final_bundle.model_dump(mode="json")


def test_tracked_pilot_bundle_loads_and_scores_without_sklearn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_import = builtins.__import__

    def forbid_optional_import(name, *args, **kwargs):
        if name.split(".", 1)[0] in {"sklearn", "numpy"}:
            raise AssertionError(f"Serving must not import {name}")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", forbid_optional_import)
    assert DEFAULT_FROZEN_BUNDLE_PATH.is_file()
    verified = load_and_verify_frozen_bundle(DEFAULT_FROZEN_BUNDLE_PATH, verify_code_digests=True)
    bundle = verified.bundle

    assert bundle.schema_version == 1
    assert bundle.model_family == "standardized_logistic_regression"
    assert bundle.classes == (0, 1)
    assert bundle.positive_class == 1
    assert bundle.feature_names == FEATURE_NAMES
    assert bundle.probability_calibrated is False
    assert bundle.score_kind == "uncalibrated_logistic_score"
    assert bundle.threshold_scale == "uncalibrated_logistic_score"
    assert bundle.gate_status == "shadow_only"
    assert bundle.provenance.pilot_diagnostics.is_inspected_pilot_diagnostic is True
    assert bundle.provenance.pilot_diagnostics.offline_challenger_name == "hist-gbdt-shallow-v1"
    assert bundle.provenance.pilot_diagnostics.logreg_test_ap == pytest.approx(0.9587, abs=1e-4)
    assert bundle.provenance.pilot_diagnostics.offline_challenger_test_ap == pytest.approx(
        0.969, abs=1e-4
    )
    assert (
        bundle.provenance.pilot_diagnostics.logreg_test_ap
        < (bundle.provenance.pilot_diagnostics.offline_challenger_test_ap or 1.0)
    )

    left = _make_product(10, qty_raw="355 ml", norm_qty=355.0, base_unit="ml")
    right = _make_product(20, qty_raw="500 ml", norm_qty=500.0, base_unit="ml")
    s1 = score_cohort_pair(bundle, left, right)
    s2 = score_cohort_pair(bundle, left, right)
    batch = score_cohort_pairs(bundle, [(left, right), (right, left)])

    assert s1 == s2
    assert 0.0 <= s1 <= 1.0
    assert batch == [s1, score_cohort_pair(bundle, right, left)]


def test_missing_size_signals_score_deterministically() -> None:
    bundle = load_and_verify_frozen_bundle(DEFAULT_FROZEN_BUNDLE_PATH).bundle
    left_present = _make_product(1, qty_raw="355 ml", norm_qty=355.0, base_unit="ml")
    right_missing = _make_product(2, qty_raw=None, norm_qty=None, base_unit=None)
    left_missing = _make_product(3, qty_raw=None, norm_qty=None, base_unit=None)

    s_right_miss = score_cohort_pair(bundle, left_present, right_missing)
    s_left_miss = score_cohort_pair(bundle, left_missing, left_present)
    s_both_miss = score_cohort_pair(bundle, left_missing, right_missing)

    for score in (s_right_miss, s_left_miss, s_both_miss):
        assert math.isfinite(score)
        assert 0.0 <= score <= 1.0


def test_tampering_and_drift_rejection(tmp_path: Path) -> None:
    raw_text = DEFAULT_FROZEN_BUNDLE_PATH.read_text(encoding="utf-8")
    raw_obj = json.loads(raw_text)

    # 1. Tamper parameter without updating hashes.
    bad_param = json.loads(raw_text)
    bad_param["coefficients"][0] = float(bad_param["coefficients"][0]) + 0.5
    p_bad_param = tmp_path / "bad_param.json"
    p_bad_param.write_text(json.dumps(bad_param), encoding="utf-8")
    with pytest.raises(FrozenScoringError) as exc_param:
        load_and_verify_frozen_bundle(p_bad_param)
    assert exc_param.value.code == "model_parameters_hash_mismatch"

    # 2. Tamper provenance without updating bundle_content_sha256.
    bad_prov = json.loads(raw_text)
    bad_prov["provenance"]["split_seed"] = 99
    p_bad_prov = tmp_path / "bad_prov.json"
    p_bad_prov.write_text(json.dumps(bad_prov), encoding="utf-8")
    with pytest.raises(FrozenScoringError) as exc_prov:
        load_and_verify_frozen_bundle(p_bad_prov)
    assert exc_prov.value.code == "bundle_content_hash_mismatch"

    # 3. Tamper split assignments without updating split_assignments_sha256.
    bad_split = json.loads(raw_text)
    bad_split["provenance"]["split_assignments"]["train_tune"] = list(
        reversed(bad_split["provenance"]["split_assignments"]["train_tune"])
    )
    p_bad_split = tmp_path / "bad_split.json"
    p_bad_split.write_text(json.dumps(bad_split), encoding="utf-8")
    with pytest.raises(FrozenScoringError) as exc_split:
        load_and_verify_frozen_bundle(p_bad_split)
    assert exc_split.value.code in {"invalid_bundle_schema", "split_assignments_hash_mismatch"}

    # 4. Tamper code digest map without updating feature_implementation_sha256.
    bad_code_map = json.loads(raw_text)
    bad_code_map["provenance"]["code_file_digests"]["services/ml/matching/cohort.py"] = "0" * 64
    p_bad_code = tmp_path / "bad_code_map.json"
    p_bad_code.write_text(json.dumps(bad_code_map), encoding="utf-8")
    with pytest.raises(FrozenScoringError) as exc_code_map:
        load_and_verify_frozen_bundle(p_bad_code)
    assert exc_code_map.value.code == "feature_implementation_hash_mismatch"

    # 5. Tamper feature_names (schema drift).
    bad_feats = json.loads(raw_text)
    bad_feats["feature_names"] = [*bad_feats["feature_names"][:-1], "drifted_feature"]
    p_bad_feats = tmp_path / "bad_feats.json"
    p_bad_feats.write_text(json.dumps(bad_feats), encoding="utf-8")
    with pytest.raises(FrozenScoringError) as exc_feats:
        load_and_verify_frozen_bundle(p_bad_feats)
    assert exc_feats.value.code == "feature_names_mismatch"

    # 6. Tamper feature_schema_sha256.
    bad_schema_sha = json.loads(raw_text)
    bad_schema_sha["feature_schema_sha256"] = "f" * 64
    p_bad_schema = tmp_path / "bad_schema_sha.json"
    p_bad_schema.write_text(json.dumps(bad_schema_sha), encoding="utf-8")
    with pytest.raises(FrozenScoringError) as exc_schema:
        load_and_verify_frozen_bundle(p_bad_schema)
    assert exc_schema.value.code == "feature_schema_mismatch"

    # 7. Non-positive scaler scale, wrong classes, or calibrated=True rejected by schema.
    for mut_fn in (
        lambda d: d["scaler_scale"].__setitem__(0, 0.0),
        lambda d: d.__setitem__("classes", [1, 0]),
        lambda d: d.__setitem__("probability_calibrated", True),
    ):
        mutated = json.loads(raw_text)
        mut_fn(mutated)
        p_mut = tmp_path / "mutated_schema.json"
        p_mut.write_text(json.dumps(mutated), encoding="utf-8")
        with pytest.raises(FrozenScoringError) as exc_mut:
            load_and_verify_frozen_bundle(p_mut)
        assert exc_mut.value.code == "invalid_bundle_schema"

    # 8. Expected hash / version / cohort mismatches.
    with pytest.raises(FrozenScoringError) as exc_bhash:
        load_and_verify_frozen_bundle(DEFAULT_FROZEN_BUNDLE_PATH, expected_bundle_sha256="0" * 64)
    assert exc_bhash.value.code == "bundle_hash_mismatch"

    with pytest.raises(FrozenScoringError) as exc_phash:
        load_and_verify_frozen_bundle(
            DEFAULT_FROZEN_BUNDLE_PATH, expected_model_parameters_sha256="0" * 64
        )
    assert exc_phash.value.code == "expected_model_parameters_hash_mismatch"

    with pytest.raises(FrozenScoringError) as exc_ver:
        load_and_verify_frozen_bundle(
            DEFAULT_FROZEN_BUNDLE_PATH, expected_model_version="logreg-l2-c99-v1"
        )
    assert exc_ver.value.code == "model_version_mismatch"

    with pytest.raises(FrozenScoringError) as exc_coh:
        load_and_verify_frozen_bundle(DEFAULT_FROZEN_BUNDLE_PATH, expected_cohort="FR:fr:snacks")
    assert exc_coh.value.code == "cohort_mismatch"

    # 9. Direct in-memory tamper bypassing loader is still rejected by score_feature_vector.
    loaded = FrozenModelBundle.model_validate(raw_obj)
    tampered_mem = loaded.model_copy(update={"intercept": loaded.intercept + 1.0})
    with pytest.raises(FrozenScoringError) as exc_mem:
        score_feature_vector(tampered_mem, [0.0] * len(FEATURE_NAMES))
    assert exc_mem.value.code == "model_parameters_hash_mismatch"


def test_code_digest_drift_detection(tmp_path: Path) -> None:
    repo_copy = tmp_path / "repo"
    for rel_path in FEATURE_CODE_PATHS:
        src = Path(rel_path)
        dst = repo_copy / rel_path
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    verified = load_and_verify_frozen_bundle(
        DEFAULT_FROZEN_BUNDLE_PATH, verify_code_digests=True, repo_root=repo_copy
    )
    assert verified.bundle.cohort == COHORT_ID

    # Modify a feature-relevant file inside the isolated repo copy.
    target = repo_copy / "services/ml/matching/experiment.py"
    target.write_text(target.read_text(encoding="utf-8") + "\n# drift\n", encoding="utf-8")
    with pytest.raises(FrozenScoringError) as exc_drift:
        load_and_verify_frozen_bundle(
            DEFAULT_FROZEN_BUNDLE_PATH, verify_code_digests=True, repo_root=repo_copy
        )
    assert exc_drift.value.code == "code_digest_mismatch"

    target.unlink()
    with pytest.raises(FrozenScoringError) as exc_missing:
        load_and_verify_frozen_bundle(
            DEFAULT_FROZEN_BUNDLE_PATH, verify_code_digests=True, repo_root=repo_copy
        )
    assert exc_missing.value.code == "missing_feature_code_file"


def test_rejects_pickle_joblib_and_corrupted_files(tmp_path: Path) -> None:
    pkl_path = tmp_path / "model.pkl"
    pkl_path.write_bytes(pickle.dumps({"weights": [1.0, 2.0]}))
    with pytest.raises(FrozenScoringError) as exc_pkl:
        load_and_verify_frozen_bundle(pkl_path)
    assert exc_pkl.value.code == "unsupported_bundle_serialization"

    joblib_path = tmp_path / "model.joblib"
    joblib_path.write_text(DEFAULT_FROZEN_BUNDLE_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(FrozenScoringError) as exc_job:
        load_and_verify_frozen_bundle(joblib_path)
    assert exc_job.value.code == "unsupported_bundle_serialization"

    binary_json = tmp_path / "corrupt.json"
    binary_json.write_bytes(b"\x80\x04\x95\x00\xff\xfe")
    with pytest.raises(FrozenScoringError) as exc_bin:
        load_and_verify_frozen_bundle(binary_json)
    assert exc_bin.value.code == "invalid_bundle_format"

    list_json = tmp_path / "list.json"
    list_json.write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(FrozenScoringError) as exc_list:
        load_and_verify_frozen_bundle(list_json)
    assert exc_list.value.code == "invalid_bundle_format"

    with pytest.raises(FrozenScoringError) as exc_missing:
        load_and_verify_frozen_bundle(tmp_path / "does_not_exist.json")
    assert exc_missing.value.code == "bundle_not_found"


def test_extreme_logits_and_invalid_feature_vectors(tmp_path: Path) -> None:
    raw = json.loads(DEFAULT_FROZEN_BUNDLE_PATH.read_text(encoding="utf-8"))
    raw["coefficients"] = [100.0] + [0.0] * (len(FEATURE_NAMES) - 1)
    raw["scaler_mean"] = [0.0] * len(FEATURE_NAMES)
    raw["scaler_scale"] = [1.0] * len(FEATURE_NAMES)
    raw["intercept"] = 0.0
    resigned = _resign_bundle_dict(raw)
    bundle_path = tmp_path / "extreme_bundle.json"
    bundle_path.write_text(json.dumps(resigned), encoding="utf-8")

    bundle = load_and_verify_frozen_bundle(bundle_path).bundle
    high = score_feature_vector(bundle, [100.0] + [0.0] * (len(FEATURE_NAMES) - 1))
    low = score_feature_vector(bundle, [-100.0] + [0.0] * (len(FEATURE_NAMES) - 1))
    assert high == 1.0
    assert low == 0.0

    with pytest.raises(FrozenScoringError) as exc_dim:
        score_feature_vector(bundle, [0.0, 1.0])
    assert exc_dim.value.code == "feature_dimension_mismatch"

    with pytest.raises(FrozenScoringError) as exc_nan:
        score_feature_vector(bundle, [float("nan")] + [0.0] * (len(FEATURE_NAMES) - 1))
    assert exc_nan.value.code == "non_finite_feature_value"

    with pytest.raises(FrozenScoringError) as exc_bool:
        score_feature_vector(bundle, [True] + [0.0] * (len(FEATURE_NAMES) - 1))
    assert exc_bool.value.code == "invalid_feature_value"


def test_training_fails_explicitly_without_sklearn_or_inputs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cohort_path = tmp_path / "cohort.jsonl"
    cohort_path.write_text("", encoding="utf-8")
    real_import = builtins.__import__

    def _block_sklearn(
        name: str,
        globals_dict: dict[str, object] | None = None,
        locals_dict: dict[str, object] | None = None,
        fromlist: tuple[str, ...] = (),
        level: int = 0,
    ) -> object:
        if name == "sklearn" or name.startswith("sklearn.") or name == "numpy":
            raise ImportError(f"blocked {name}")
        return real_import(name, globals_dict, locals_dict, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _block_sklearn)
    with pytest.raises(RuntimeError, match="scikit-learn and numpy are required"):
        train_and_export_logistic_bundle(
            cohort_path=cohort_path,
            labels_path=Path("services/ml/matching/pilot_labels.v1.jsonl"),
            state_sha256=_FAKE_SHA,
            out_path=tmp_path / "unused.json",
        )

    monkeypatch.undo()
    with pytest.raises(FileNotFoundError):
        train_and_export_logistic_bundle(
            cohort_path=tmp_path / "missing_cohort.jsonl",
            labels_path=Path("services/ml/matching/pilot_labels.v1.jsonl"),
            state_sha256=_FAKE_SHA,
            out_path=tmp_path / "unused.json",
        )


def test_sklearn_exact_unrounded_parity_and_real_export(tmp_path: Path) -> None:
    np = pytest.importorskip("numpy")
    sklearn_linear = pytest.importorskip("sklearn.linear_model")
    sklearn_model_sel = pytest.importorskip("sklearn.model_selection")
    sklearn_pipe = pytest.importorskip("sklearn.pipeline")
    sklearn_prep = pytest.importorskip("sklearn.preprocessing")

    cohort_path = Path("data/open_prices/matching/us_beverages_cohort.jsonl")
    labels_path = Path("services/ml/matching/pilot_labels.v1.jsonl")
    if not cohort_path.is_file() or not labels_path.is_file():
        pytest.skip("Real cohort or pilot labels missing locally.")

    state_sha = "a8caa09b1a2331e2727bae66f198af3b94d766b4e112a638ff31c8b7a61b1313"
    exported = train_and_export_logistic_bundle(
        cohort_path=cohort_path,
        labels_path=labels_path,
        state_sha256=state_sha,
        out_path=tmp_path / "bundle.json",
        as_of=datetime(2026, 12, 6, 12, 0, tzinfo=UTC),
    )
    tracked = load_and_verify_frozen_bundle(DEFAULT_FROZEN_BUNDLE_PATH)
    assert exported.bundle.model_parameters_sha256 == tracked.bundle.model_parameters_sha256

    products = load_cohort_products(cohort_path)
    prod_by_id = {p.product_id: p for p in products}
    labels = load_labeled_pairs(labels_path)
    split = build_group_disjoint_splits(labels, seed=42)

    x_train = np.asarray(
        [
            extract_pair_features(
                prod_by_id[p.left_product_id], prod_by_id[p.right_product_id]
            )
            for p in split.train_tune
        ],
        dtype=float,
    )
    y_train = np.asarray([1 if p.is_comparable else 0 for p in split.train_tune], dtype=int)
    fam_train = np.asarray([p.family_id for p in split.train_tune])

    gkf = sklearn_model_sel.GroupKFold(n_splits=min(5, len(set(fam_train))))
    from services.ml.matching.experiment import compute_average_precision

    best_c = 1.0
    best_ap = -1.0
    for c_val in (0.05, 0.2, 1.0, 5.0):
        oof_s: list[float] = []
        oof_y: list[int] = []
        for tr_i, va_i in gkf.split(x_train, y_train, groups=fam_train):
            pipe = sklearn_pipe.make_pipeline(
                sklearn_prep.StandardScaler(),
                sklearn_linear.LogisticRegression(C=c_val, max_iter=1000, random_state=42),
            )
            pipe.fit(x_train[tr_i], y_train[tr_i])
            oof_s.extend(float(v) for v in pipe.predict_proba(x_train[va_i])[:, 1])
            oof_y.extend(int(v) for v in y_train[va_i])
        ap = compute_average_precision(oof_y, oof_s)
        if ap > best_ap:
            best_ap = ap
            best_c = c_val

    ref_pipe = sklearn_pipe.make_pipeline(
        sklearn_prep.StandardScaler(),
        sklearn_linear.LogisticRegression(C=best_c, max_iter=1000, random_state=42),
    )
    ref_pipe.fit(x_train, y_train)

    # Parity across all 264 labeled development pairs.
    all_pairs = [
        (prod_by_id[p.left_product_id], prod_by_id[p.right_product_id]) for p in labels
    ]
    x_all = np.asarray([extract_pair_features(l_p, r_p) for l_p, r_p in all_pairs], dtype=float)
    sklearn_probs = [float(v) for v in ref_pipe.predict_proba(x_all)[:, 1]]
    pure_probs = score_cohort_pairs(tracked.bundle, all_pairs)

    assert len(sklearn_probs) == len(pure_probs) == len(labels)
    for sk_p, py_p in zip(sklearn_probs, pure_probs, strict=True):
        assert abs(sk_p - py_p) <= 1e-12

    # Parity on separate edge-case product pairs and extreme synthetic feature vectors.
    edge_pairs = [
        (
            _make_product(
                101,
                name="Cola Classic",
                norm_brand="cola",
                qty_raw=None,
                norm_qty=None,
                base_unit=None,
            ),
            _make_product(
                102,
                name="Diet Cola Classic",
                norm_brand="cola",
                qty_raw=None,
                norm_qty=None,
                base_unit=None,
            ),
        ),
        (
            _make_product(
                103,
                name="Crisp Mango Soda",
                norm_brand="crisp",
                qty_raw="355 ml",
                norm_qty=355.0,
                base_unit="ml",
            ),
            _make_product(
                104,
                name="Crisp Cherry Soda",
                norm_brand="crisp",
                qty_raw=None,
                norm_qty=None,
                base_unit=None,
            ),
        ),
        (
            _make_product(
                105,
                name="Pure Spring Water",
                norm_brand="pure",
                qty_raw="500 ml",
                norm_qty=500.0,
                base_unit="ml",
            ),
            _make_product(
                106,
                name="Pure Spring Water",
                norm_brand="pure",
                qty_raw="1 L",
                norm_qty=1000.0,
                base_unit="ml",
            ),
        ),
    ]
    x_edge = np.asarray([extract_pair_features(l_p, r_p) for l_p, r_p in edge_pairs], dtype=float)
    for sk_p, (l_p, r_p) in zip(
        [float(v) for v in ref_pipe.predict_proba(x_edge)[:, 1]], edge_pairs, strict=True
    ):
        assert abs(sk_p - score_cohort_pair(tracked.bundle, l_p, r_p)) <= 1e-12

    extreme_vectors = [
        [500.0] + [0.0] * (len(FEATURE_NAMES) - 1),
        [-500.0] + [0.0] * (len(FEATURE_NAMES) - 1),
        [0.0] * len(FEATURE_NAMES),
        [1.0] * len(FEATURE_NAMES),
    ]
    x_ext = np.asarray(extreme_vectors, dtype=float)
    for sk_p, vec in zip(
        [float(v) for v in ref_pipe.predict_proba(x_ext)[:, 1]], extreme_vectors, strict=True
    ):
        assert abs(sk_p - score_feature_vector(tracked.bundle, vec)) <= 1e-12
