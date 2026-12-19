"""Synthetic text, not product judgments, tests the library score references."""

from __future__ import annotations

import json

import pytest

from services.package_sizes.barcode_reference import main, reference_scores


def pair_table():
    return {
        "zip_sha256": "a" * 64,
        "pairs": [
            {"pair_id": "a", "fdc_id_older": 1, "fdc_id_newer": 2,
             "description_older": "vanilla oat milk", "description_newer": "vanilla oat milk"},
            {"pair_id": "b", "fdc_id_older": 2, "fdc_id_newer": 3,
             "description_older": "vanilla oat milk", "description_newer": "chocolate oat milk"},
            {"pair_id": "c", "fdc_id_older": 1, "fdc_id_newer": 4,
             "description_older": "vanilla oat milk", "description_newer": "cherry fruit snack"},
        ],
    }


def test_reference_cosines_and_parameters(tmp_path, capsys):
    np = pytest.importorskip("numpy")
    pytest.importorskip("sklearn")
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    table = pair_table()
    scores, params = reference_scores(table, rank=2)
    assert reference_scores(table, rank=2) == (scores, params)
    docs = ["vanilla oat milk", "vanilla oat milk", "chocolate oat milk", "cherry fruit snack"]
    matrix = TfidfVectorizer().fit_transform(docs)
    expected = cosine_similarity(matrix)
    assert [r["tfidf_cosine"] for r in scores["scores"]] == pytest.approx(
        [expected[0, 1], expected[1, 2], expected[0, 3]]
    )
    assert scores["scores"][0]["jaccard"] == 1
    assert scores["scores"][2]["jaccard"] == 0
    assert scores["scores"][0]["svd_cosine"] == pytest.approx(1)
    assert np.isfinite([r["svd_cosine"] for r in scores["scores"]]).all()
    assert params["svd"]["n_components"] == 2
    assert params["document_count"] == 4
    assert params["vocabulary_size"] == matrix.shape[1]
    path, out, metadata = [tmp_path / name for name in ("pairs.json", "scores.json", "params.json")]
    path.write_text(json.dumps(table), encoding="utf-8")
    assert main(["--pairs", str(path), "--output", str(out), "--parameters", str(metadata)]) == 0
    assert json.loads(capsys.readouterr().out)["pairs"] == 3
    assert len(json.loads(out.read_text("utf-8"))["scores"]) == 3
    assert json.loads(metadata.read_text("utf-8"))["svd"]["random_state"] == 42


def test_reference_rejects_conflicting_document():
    pytest.importorskip("numpy")
    pytest.importorskip("sklearn")
    table = pair_table()
    table["pairs"][1]["description_older"] = "conflict"
    with pytest.raises(ValueError, match="Inconsistent"):
        reference_scores(table)
