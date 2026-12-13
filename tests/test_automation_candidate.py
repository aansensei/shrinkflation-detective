"""Candidate automation gates protect the frozen model and reviewed evidence."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from services.automation.candidate import main, plan_candidate, run_candidate
from services.automation.matching import FROZEN_MANIFEST
from services.ml.matching.frozen_scoring import (
    DEFAULT_FROZEN_BUNDLE_PATH,
    FrozenScoringError,
    load_and_verify_frozen_bundle,
    score_cohort_pair,
)
from services.ml.matching.model_bundle import (
    compute_bundle_content_sha256,
    compute_feature_implementation_sha256,
    train_and_export_logistic_bundle,
)
from tests.test_matching_review_study import (
    _make_bundle_file,
    _make_pilot_labels,
    _make_product,
)


def _inputs(tmp_path: Path, *, unchanged: bool = False) -> dict:
    pairs = [(2 * i + 1, 2 * i + 2, f"pilot-{i}") for i in range(30)]
    labels = _make_pilot_labels(tmp_path / "labels.jsonl", pairs)
    reviewed = [json.loads(line) for line in labels.read_text().splitlines()]
    for i, row in enumerate(reviewed):
        if i % 2:
            row.update(label="different_variant", is_comparable=False)
    labels.write_text("".join(json.dumps(row) + "\n" for row in reviewed), encoding="utf-8")
    bundle = _make_bundle_file(tmp_path / "frozen.json")
    if unchanged:
        verified = load_and_verify_frozen_bundle(bundle)
        provenance = verified.bundle.provenance.model_copy(
            update={
                "labels_sha256": hashlib.sha256(labels.read_bytes()).hexdigest(),
            }
        )
        model = verified.bundle.model_copy(update={"provenance": provenance})
        model = model.model_copy(
            update={"bundle_content_sha256": compute_bundle_content_sha256(model)}
        )
        bundle.write_text(model.model_dump_json(), encoding="utf-8")
    products = [
        _make_product(
            i,
            code=f"000000{i}",
            name=name,
            brand="PilotBrand",
            family_id=family,
            available_at=datetime(2026, 12, 2, tzinfo=UTC),
        )
        for left, right, family in pairs
        for i, name in [(left, "Pilot Left Drink"), (right, "Pilot Right Drink")]
    ]
    cohort = tmp_path / "cohort.jsonl"
    cohort.write_text("".join(p.model_dump_json() + "\n" for p in products), encoding="utf-8")
    return dict(
        cohort_path=cohort,
        labels_path=labels,
        frozen_path=bundle,
        state_sha256="a" * 64,
        as_of=datetime(2026, 12, 12, tzinfo=UTC),
        verify_code_digests=False,
    )


def test_unchanged_labels_never_start_training(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path, unchanged=True)
    with patch("services.automation.candidate.train_and_export_logistic_bundle") as trainer:
        plan = plan_candidate(**inputs)
        report = run_candidate(**inputs, output_dir=tmp_path / "outputs")
    assert plan.status == "unchanged"
    assert report["status"] == "unchanged"
    trainer.assert_not_called()


@pytest.mark.parametrize("fault", ["missing_product", "name", "quantity", "future_review"])
def test_changed_labels_require_the_reviewed_product_facts(tmp_path: Path, fault: str) -> None:
    inputs = _inputs(tmp_path)
    path = inputs["cohort_path"]
    products = [json.loads(line) for line in path.read_text().splitlines()]
    if fault == "missing_product":
        products.pop()
    elif fault in {"name", "quantity"}:
        products[0]["product_name" if fault == "name" else "quantity_raw"] = "Different"
    else:
        labels = inputs["labels_path"]
        rows = [json.loads(line) for line in labels.read_text().splitlines()]
        rows[0]["reviewed_at"] = "2027-01-01T00:00:00Z"
        labels.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    path.write_text("".join(json.dumps(p) + "\n" for p in products), encoding="utf-8")
    with patch("services.automation.candidate.train_and_export_logistic_bundle") as trainer:
        report = run_candidate(**inputs, output_dir=tmp_path / "outputs")
    assert report["status"] == "blocked"
    trainer.assert_not_called()


def test_new_valid_inputs_train_once_and_reuse_verified_candidate(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    frozen_bytes = inputs["frozen_path"].read_bytes()
    plan = plan_candidate(**inputs)
    assert plan.status == "train"

    def fit(**kwargs):
        model = load_and_verify_frozen_bundle(inputs["frozen_path"]).bundle
        provenance = model.provenance.model_copy(
            update={
                "labels_sha256": plan.labels_sha256,
                "cohort_sha256": hashlib.sha256(inputs["cohort_path"].read_bytes()).hexdigest(),
            }
        )
        model = model.model_copy(update={"provenance": provenance})
        model = model.model_copy(
            update={"bundle_content_sha256": compute_bundle_content_sha256(model)}
        )
        kwargs["out_path"].write_text(model.model_dump_json(), encoding="utf-8")
        return load_and_verify_frozen_bundle(kwargs["out_path"])

    with patch(
        "services.automation.candidate.train_and_export_logistic_bundle", side_effect=fit
    ) as fit:
        first = run_candidate(**inputs, output_dir=tmp_path / "outputs")
        second = run_candidate(**inputs, output_dir=tmp_path / "outputs")
    assert first["status"] == "trained"
    assert second["status"] == "reused"
    assert first["promotion_allowed"] is False
    assert first["evaluation_kind"] == "inspected_pilot_diagnostic"
    assert fit.call_count == 1
    assert inputs["frozen_path"].read_bytes() == frozen_bytes


def test_corrupted_cached_candidate_fails_without_retraining(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    plan = plan_candidate(**inputs)
    folder = tmp_path / "outputs" / "models" / plan.fingerprint
    folder.mkdir(parents=True)
    (folder / "model.json").write_text("{}", encoding="utf-8")
    (folder / "training-input.json").write_text(json.dumps({"fingerprint": plan.fingerprint}))
    with (
        patch("services.automation.candidate.train_and_export_logistic_bundle") as trainer,
        pytest.raises(ValueError),
    ):
        run_candidate(**inputs, output_dir=tmp_path / "outputs")
    trainer.assert_not_called()

    (folder / "training-input.json").write_text("[]", encoding="utf-8")
    with (
        patch("services.automation.candidate.train_and_export_logistic_bundle") as trainer,
        pytest.raises(ValueError, match="mismatch"),
    ):
        run_candidate(**inputs, output_dir=tmp_path / "outputs")
    trainer.assert_not_called()

    (folder / "training-input.json").write_text(
        json.dumps(
            {
                "fingerprint": plan.fingerprint,
                "labels_sha256": "0" * 64,
                "frozen_bundle_sha256": plan.frozen_bundle_sha256,
            }
        ),
        encoding="utf-8",
    )
    with (
        patch("services.automation.candidate.train_and_export_logistic_bundle") as trainer,
        pytest.raises(ValueError, match="mismatch"),
    ):
        run_candidate(**inputs, output_dir=tmp_path / "outputs")
    trainer.assert_not_called()


def test_candidate_output_cannot_overwrite_frozen_inputs(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    with pytest.raises(ValueError, match="overlap"):
        run_candidate(**inputs, output_dir=tmp_path)


def test_cli_rejects_state_mismatch_before_writing_reports(tmp_path: Path, monkeypatch) -> None:
    state = tmp_path / "state.sqlite3"
    state.write_bytes(b"state bytes")
    output = tmp_path / "output"
    monkeypatch.setattr(
        "sys.argv",
        [
            "candidate",
            "plan",
            "--state",
            str(state),
            "--output-dir",
            str(output),
            "--expected-state-sha256",
            "0" * 64,
        ],
    )
    with pytest.raises(ValueError, match="restored collection"):
        main()
    assert not output.exists()


def test_cli_unchanged_labels_avoid_cohort_extraction(tmp_path: Path, monkeypatch) -> None:
    inputs = _inputs(tmp_path, unchanged=True)
    state = tmp_path / "state.sqlite3"
    state.write_bytes(b"state bytes")
    frozen = load_and_verify_frozen_bundle(inputs["frozen_path"])
    monkeypatch.setattr(
        "sys.argv",
        [
            "candidate",
            "plan",
            "--state",
            str(state),
            "--output-dir",
            str(tmp_path / "output"),
            "--labels",
            str(inputs["labels_path"]),
            "--frozen",
            str(inputs["frozen_path"]),
        ],
    )
    with (
        patch("services.automation.candidate.load_and_verify_frozen_bundle", return_value=frozen),
        patch("services.automation.candidate.extract_us_beverages_cohort") as extractor,
    ):
        assert main() == 0
    extractor.assert_not_called()


def _require_matching_training() -> None:
    require = os.getenv("SD_REQUIRE_MATCHING_TRAINING") == "1"
    try:
        import numpy  # noqa: F401
        import sklearn  # noqa: F401
    except ImportError as exc:
        if require:
            raise RuntimeError("matching-training dependencies are required") from exc
        pytest.skip(f"matching-training dependencies unavailable: {exc}")


def _build_fictional_training_fixture(
    tmp_path: Path,
    *,
    unchanged: bool = False,
    start_id: int = 800001,
) -> dict:
    inputs_dir = tmp_path / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    snap_sha = "b" * 64
    state_sha = "c" * 64
    products = []
    label_rows = []
    for idx in range(30):
        left_id = start_id + 2 * idx
        right_id = left_id + 1
        fam_id = f"fam-{left_id}"
        is_pos = idx % 2 == 0
        brand = f"MockFizz{idx:02d}"
        left_code = f"{9100000 + idx:07d}1"
        right_code = f"{9100000 + idx:07d}2"
        if is_pos:
            left_name = f"{brand} Citrus Sparkler 355 ml"
            right_name = f"{brand} Citrus Sparkler 12 fl oz"
            right_brand = brand
            left_qty, left_norm = "355 ml", 355.0
            right_qty, right_norm = "355 ml", 355.0
            label = "comparable_variant"
            rationale = "Fictional positive pair with matching beverage flavor and quantity."
        else:
            left_name = f"{brand} Classic Cola 355 ml"
            right_name = f"{brand} Zero Caffeine Tonic 500 ml"
            right_brand = f"{brand} Alt"
            left_qty, left_norm = "355 ml", 355.0
            right_qty, right_norm = "500 ml", 500.0
            label = "different_variant"
            rationale = "Fictional negative pair with distinct flavor and package size."
        products.append(
            _make_product(
                left_id,
                code=left_code,
                name=left_name,
                brand=brand,
                family_id=fam_id,
                quantity_raw=left_qty,
                normalized_quantity=left_norm,
                base_unit="ml",
                available_at=datetime(2026, 12, 8, tzinfo=UTC),
            )
        )
        products.append(
            _make_product(
                right_id,
                code=right_code,
                name=right_name,
                brand=right_brand,
                family_id=fam_id,
                quantity_raw=right_qty,
                normalized_quantity=right_norm,
                base_unit="ml",
                available_at=datetime(2026, 12, 8, tzinfo=UTC),
            )
        )
        label_rows.append(
            {
                "pair_id": f"{left_id}::{right_id}",
                "cohort": "US:en:beverages",
                "left_product_id": left_id,
                "right_product_id": right_id,
                "left_code": left_code,
                "right_code": right_code,
                "left_name": left_name,
                "right_name": right_name,
                "left_brand": brand,
                "right_brand": right_brand,
                "left_quantity": left_qty,
                "right_quantity": right_qty,
                "family_id": fam_id,
                "discovery_source": "brand_block",
                "label": label,
                "is_comparable": is_pos,
                "is_confirmed_successor": False,
                "hard_negative_type": None if is_pos else "flavor_mismatch",
                "label_source": "source_metadata_review",
                "reviewer": "fictional-ci-fixture",
                "reviewed_at": "2026-12-08T12:00:00Z",
                "rationale": rationale,
                "uncertain": False,
                "disagreement_note": None,
                "source_snapshot_sha256": snap_sha,
            }
        )
    cohort_path = inputs_dir / "cohort.jsonl"
    cohort_path.write_text(
        "".join(p.model_dump_json() + "\n" for p in products), encoding="utf-8"
    )
    labels_path = inputs_dir / "labels.jsonl"
    labels_path.write_text(
        "".join(json.dumps(row) + "\n" for row in label_rows), encoding="utf-8"
    )
    frozen_path = _make_bundle_file(inputs_dir / "frozen.json")
    impl_sha, code_digests = compute_feature_implementation_sha256()
    loaded = load_and_verify_frozen_bundle(frozen_path, verify_code_digests=False).bundle
    prov_update: dict[str, object] = {
        "code_file_digests": code_digests,
        "feature_implementation_sha256": impl_sha,
    }
    if unchanged:
        prov_update["labels_sha256"] = hashlib.sha256(labels_path.read_bytes()).hexdigest()
    provenance = loaded.provenance.model_copy(update=prov_update)
    updated_bundle = loaded.model_copy(update={"provenance": provenance})
    updated_bundle = updated_bundle.model_copy(
        update={"bundle_content_sha256": compute_bundle_content_sha256(updated_bundle)}
    )
    frozen_path.write_text(updated_bundle.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return {
        "cohort_path": cohort_path,
        "labels_path": labels_path,
        "frozen_path": frozen_path,
        "state_sha256": state_sha,
        "as_of": datetime(2026, 12, 12, tzinfo=UTC),
        "verify_code_digests": True,
        "products": products,
    }


def test_real_logistic_trainer_trains_reuses_and_preserves_frozen_artifacts(
    tmp_path: Path,
) -> None:
    _require_matching_training()
    prod_bundle_before = DEFAULT_FROZEN_BUNDLE_PATH.read_bytes()
    prod_threshold_before = load_and_verify_frozen_bundle(
        DEFAULT_FROZEN_BUNDLE_PATH
    ).bundle.frozen_threshold
    prod_manifest_before = FROZEN_MANIFEST.read_bytes()

    fixture = _build_fictional_training_fixture(tmp_path)
    frozen_before = fixture["frozen_path"].read_bytes()
    inputs = {k: v for k, v in fixture.items() if k != "products"}
    output_dir = tmp_path / "outputs"

    with patch(
        "services.automation.candidate.train_and_export_logistic_bundle",
        wraps=train_and_export_logistic_bundle,
    ) as spy:
        first = run_candidate(**inputs, output_dir=output_dir)
        assert first["status"] == "trained"
        assert first["promotion_allowed"] is False
        assert first["evaluation_kind"] == "inspected_pilot_diagnostic"
        assert first["is_synthetic"] is False
        assert first["gate_status"] in {"shadow_only", "blocked"}
        assert spy.call_count == 1

        model_path = Path(first["candidate_path"])
        assert model_path.is_file()
        verified = load_and_verify_frozen_bundle(model_path, verify_code_digests=True)
        assert verified.bundle.model_family == "standardized_logistic_regression"
        assert len(verified.bundle.coefficients) > 0
        score = score_cohort_pair(
            verified.bundle, fixture["products"][0], fixture["products"][1]
        )
        assert 0.0 <= score <= 1.0

        second = run_candidate(**inputs, output_dir=output_dir)
        assert second["status"] == "reused"
        assert second["promotion_allowed"] is False
        assert second["candidate_sha256"] == first["candidate_sha256"]
        assert spy.call_count == 1

        refreshed = run_candidate(
            **{**inputs, "state_sha256": "d" * 64},
            output_dir=output_dir,
        )
        assert refreshed["status"] == "reused"
        assert refreshed["promotion_allowed"] is False
        assert refreshed["state_sha256"] == "d" * 64
        assert refreshed["candidate_source_state_sha256"] == fixture["state_sha256"]
        assert spy.call_count == 1

    assert fixture["frozen_path"].read_bytes() == frozen_before
    assert DEFAULT_FROZEN_BUNDLE_PATH.read_bytes() == prod_bundle_before
    assert (
        load_and_verify_frozen_bundle(DEFAULT_FROZEN_BUNDLE_PATH).bundle.frozen_threshold
        == prod_threshold_before
    )
    assert FROZEN_MANIFEST.read_bytes() == prod_manifest_before


def test_real_logistic_unchanged_and_corrupt_or_invalid_inputs_detected(
    tmp_path: Path,
) -> None:
    _require_matching_training()
    unchanged_fixture = _build_fictional_training_fixture(tmp_path / "unchanged", unchanged=True)
    unchanged_inputs = {k: v for k, v in unchanged_fixture.items() if k != "products"}
    with patch(
        "services.automation.candidate.train_and_export_logistic_bundle",
        wraps=train_and_export_logistic_bundle,
    ) as spy:
        report = run_candidate(**unchanged_inputs, output_dir=tmp_path / "unchanged_out")
    assert report["status"] == "unchanged"
    assert report["promotion_allowed"] is False
    assert spy.call_count == 0

    trained_fixture = _build_fictional_training_fixture(tmp_path / "cache_test")
    trained_inputs = {k: v for k, v in trained_fixture.items() if k != "products"}
    cache_out = tmp_path / "cache_out"
    first = run_candidate(**trained_inputs, output_dir=cache_out)
    folder = Path(first["candidate_path"]).parent
    model_path = folder / "model.json"
    identity_path = folder / "training-input.json"
    original_model = model_path.read_text(encoding="utf-8")
    original_identity = identity_path.read_text(encoding="utf-8")

    with patch(
        "services.automation.candidate.train_and_export_logistic_bundle",
        wraps=train_and_export_logistic_bundle,
    ) as spy:
        identity_path.write_text("[]", encoding="utf-8")
        with pytest.raises(ValueError, match="mismatch"):
            run_candidate(**trained_inputs, output_dir=cache_out)

        bad_identity = json.loads(original_identity)
        bad_identity["labels_sha256"] = "0" * 64
        identity_path.write_text(json.dumps(bad_identity), encoding="utf-8")
        with pytest.raises(ValueError, match="mismatch"):
            run_candidate(**trained_inputs, output_dir=cache_out)

        identity_path.write_text(original_identity, encoding="utf-8")
        tampered_model = json.loads(original_model)
        tampered_model["intercept"] = float(tampered_model["intercept"]) + 1.0
        tampered_raw = json.dumps(tampered_model)
        model_path.write_text(tampered_raw, encoding="utf-8")
        rehashed_identity = json.loads(original_identity)
        rehashed_identity["model_sha256"] = hashlib.sha256(tampered_raw.encode("utf-8")).hexdigest()
        identity_path.write_text(json.dumps(rehashed_identity), encoding="utf-8")
        with pytest.raises(FrozenScoringError):
            run_candidate(**trained_inputs, output_dir=cache_out)

        identity_path.unlink()
        with pytest.raises(ValueError, match="Incomplete candidate cache"):
            run_candidate(**trained_inputs, output_dir=cache_out)
        assert spy.call_count == 0

    invalid_fixture = _build_fictional_training_fixture(tmp_path / "invalid_data")
    invalid_inputs = {k: v for k, v in invalid_fixture.items() if k != "products"}
    rows = [json.loads(line) for line in invalid_inputs["labels_path"].read_text().splitlines()]
    rows[0]["uncertain"] = True
    invalid_inputs["labels_path"].write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    with patch(
        "services.automation.candidate.train_and_export_logistic_bundle",
        wraps=train_and_export_logistic_bundle,
    ) as spy:
        blocked = run_candidate(**invalid_inputs, output_dir=tmp_path / "invalid_out")
        assert blocked["status"] == "blocked"
        assert blocked["promotion_allowed"] is False
        assert "label_needs_independent_resolution" in blocked["reasons"]

        rows[0]["uncertain"] = False
        rows.append(rows[0])
        invalid_inputs["labels_path"].write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
        )
        with pytest.raises(ValueError, match="Duplicate pair_id"):
            run_candidate(**invalid_inputs, output_dir=tmp_path / "dup_out")
        assert spy.call_count == 0


def test_real_logistic_cli_plan_train_and_reuse_with_fictional_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _require_matching_training()
    prod_bundle_before = DEFAULT_FROZEN_BUNDLE_PATH.read_bytes()
    prod_manifest_before = FROZEN_MANIFEST.read_bytes()

    fixture = _build_fictional_training_fixture(tmp_path)
    state_path = tmp_path / "state.sqlite3"
    snap_sha = "e" * 64
    with closing(sqlite3.connect(state_path)) as conn:
        conn.execute(
            "CREATE TABLE source_snapshots (kind TEXT, sha256 TEXT, metadata TEXT)"
        )
        conn.execute(
            "CREATE TABLE current_records ("
            "kind TEXT, record_key TEXT, payload TEXT, snapshot TEXT, active INTEGER)"
        )
        conn.execute(
            "INSERT INTO source_snapshots VALUES (?, ?, ?)",
            ("products", snap_sha, json.dumps({"downloaded_at": "2026-12-08T00:00:00Z"})),
        )
        conn.execute(
            "INSERT INTO current_records VALUES (?, ?, ?, ?, ?)",
            ("locations", "1", json.dumps({"osm_address_country_code": "US"}), snap_sha, 1),
        )
        for idx, product in enumerate(fixture["products"]):
            conn.execute(
                "INSERT INTO current_records VALUES (?, ?, ?, ?, ?)",
                (
                    "prices",
                    f"pr-{idx}",
                    json.dumps(
                        {"product_id": product.product_id, "location_id": 1, "date": "2026-12-08"}
                    ),
                    snap_sha,
                    1,
                ),
            )
            conn.execute(
                "INSERT INTO current_records VALUES (?, ?, ?, ?, ?)",
                (
                    "products",
                    str(product.product_id),
                    json.dumps(
                        {
                            "code": product.code,
                            "product_name": product.product_name,
                            "brands": product.brands,
                            "categories_tags": list(product.categories_tags),
                            "quantity": product.quantity_raw,
                        }
                    ),
                    snap_sha,
                    1,
                ),
            )
        conn.commit()

    state_sha = hashlib.sha256(state_path.read_bytes()).hexdigest()
    output_dir = tmp_path / "cli_out" / "candidate"
    base_args = [
        "--state",
        str(state_path),
        "--output-dir",
        str(output_dir),
        "--labels",
        str(fixture["labels_path"]),
        "--frozen",
        str(fixture["frozen_path"]),
        "--expected-state-sha256",
        state_sha,
    ]

    monkeypatch.setattr("sys.argv", ["candidate", "plan", *base_args])
    assert main() == 0
    plan_doc = json.loads((output_dir / "plan.json").read_text(encoding="utf-8"))
    assert plan_doc["status"] == "train"

    monkeypatch.setattr("sys.argv", ["candidate", "train", *base_args])
    assert main() == 0
    first_report = json.loads((output_dir / "candidate-report.json").read_text(encoding="utf-8"))
    assert first_report["status"] == "trained"
    assert first_report["promotion_allowed"] is False

    monkeypatch.setattr("sys.argv", ["candidate", "train", *base_args])
    assert main() == 0
    second_report = json.loads((output_dir / "candidate-report.json").read_text(encoding="utf-8"))
    assert second_report["status"] == "reused"
    assert second_report["promotion_allowed"] is False
    assert second_report["candidate_sha256"] == first_report["candidate_sha256"]

    assert DEFAULT_FROZEN_BUNDLE_PATH.read_bytes() == prod_bundle_before
    assert FROZEN_MANIFEST.read_bytes() == prod_manifest_before
