"""Candidate automation gates protect the frozen model and reviewed evidence."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from services.automation.candidate import main, plan_candidate, run_candidate
from services.ml.matching.frozen_scoring import load_and_verify_frozen_bundle
from services.ml.matching.model_bundle import compute_bundle_content_sha256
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
