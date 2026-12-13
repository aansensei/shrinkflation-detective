"""The automated study retains frozen boundaries and never invents reviewer outcomes."""

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from services.automation.matching import FROZEN_MANIFEST, prepare_study
from services.ml.matching.prospective_eval import ProspectiveEvaluationError
from services.ml.matching.review_study import load_blind_review_pack, load_evaluator_manifest
from tests.test_matching_review_study import (
    _build_multi_component_products,
    _make_capture_manifest,
)


def test_missing_capture_reports_blocked_without_building_pack(tmp_path: Path) -> None:
    before = FROZEN_MANIFEST.read_bytes()
    with patch("services.automation.matching.build_blind_review_study") as builder:
        report = prepare_study(
            capture_dir=tmp_path / "absent",
            output_dir=tmp_path / "report",
            state_sha256="a" * 64,
        )
    assert report["status"] == "blocked"
    assert report["promotion_allowed"] is False
    assert (tmp_path / "report/study-readiness.json").is_file()
    assert not (tmp_path / "report/study").exists()
    builder.assert_not_called()
    assert FROZEN_MANIFEST.read_bytes() == before


def test_changed_pilot_labels_block_study_without_resetting_cutoff(tmp_path: Path) -> None:
    with (
        patch(
            "services.automation.matching.verify_prospective_manifest",
            side_effect=ProspectiveEvaluationError("pilot_labels_hash_mismatch", "changed labels"),
        ),
        patch("services.automation.matching.build_blind_review_study") as builder,
    ):
        report = prepare_study(
            capture_dir=tmp_path / "capture",
            output_dir=tmp_path / "report",
            state_sha256="a" * 64,
        )
    assert report["reasons"] == ["frozen_manifest_requires_review"]
    builder.assert_not_called()


def test_corrupt_manifest_is_an_operational_failure(tmp_path: Path) -> None:
    with (
        patch(
            "services.automation.matching.verify_prospective_manifest",
            side_effect=ProspectiveEvaluationError("bundle_hash_mismatch", "corrupt artifact"),
        ),
        pytest.raises(ProspectiveEvaluationError),
    ):
        prepare_study(
            capture_dir=tmp_path / "capture",
            output_dir=tmp_path / "report",
            state_sha256="a" * 64,
        )


def test_eligible_capture_prepares_fixed_budget_blinded_artifacts(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    products = _build_multi_component_products(
        num_components=8,
        pairs_per_component=3,
        start_id=900000000,
        available_at=now,
    )
    capture = _make_capture_manifest(
        products,
        captured_at=now,
        source_fetched_at=now,
        source_state_sha256="d" * 64,
    )
    with patch(
        "services.ml.matching.review_study._load_capture_inputs",
        return_value=(capture, products, []),
    ):
        report = prepare_study(
            capture_dir=tmp_path / "capture",
            output_dir=tmp_path / "report",
            state_sha256="d" * 64,
        )
    assert report["status"] == "prepared"
    pack = load_blind_review_pack(tmp_path / "report/study/blind_review_pack.json")
    evaluator = load_evaluator_manifest(tmp_path / "report/study/evaluator_manifest.json")
    assert pack.budget_per_arm == 12
    assert len(pack.items) == 24
    assert evaluator.reviewer_pack_sha256 == pack.pack_content_sha256
    assert report["promotion_allowed"] is False
