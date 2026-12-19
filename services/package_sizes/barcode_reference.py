"""Library reference scores for the bounded barcode candidate universe."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from services.ml.matching.baseline import token_jaccard
from services.package_sizes.barcode_pairs import PAIR_TABLE

REFERENCE_TABLE = PAIR_TABLE.with_name("barcode_pair_scores.json")
PARAMETERS = PAIR_TABLE.with_name("barcode_reference_parameters.json")
SCORE_FIELDS = ("jaccard", "tfidf_cosine", "svd_cosine")
TOKEN_PATTERN = r"(?u)\b\w\w+\b"
SVD_RANK = 32
SVD_SEED = 42


def reference_scores(
    pair_table: dict[str, Any], *, rank: int = SVD_RANK
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Fit the unlabeled corpus once and score only the enumerated pairs."""
    import numpy as np
    import sklearn
    from sklearn.decomposition import TruncatedSVD
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.preprocessing import normalize

    pairs = pair_table["pairs"]
    documents: dict[int, str] = {}
    for pair in pairs:
        for side in ("older", "newer"):
            key, description = pair[f"fdc_id_{side}"], pair[f"description_{side}"]
            if key in documents and documents[key] != description:
                raise ValueError("Inconsistent descriptions for one FDC record")
            documents[key] = description
    ids = sorted(documents)
    if len(ids) < 2 or rank < 1:
        raise ValueError("Reference corpus or rank is too small")
    index = {fid: i for i, fid in enumerate(ids)}
    vectorizer = TfidfVectorizer(
        analyzer="word", lowercase=True, token_pattern=TOKEN_PATTERN, ngram_range=(1, 1),
        norm="l2", use_idf=True, smooth_idf=True, sublinear_tf=False,
        min_df=1, max_df=1.0, max_features=None, dtype=np.float64,
    )
    matrix = vectorizer.fit_transform([documents[fid] for fid in ids])
    if matrix.shape[1] < 2:
        raise ValueError("Reference corpus needs at least two vocabulary terms")
    components = min(rank, matrix.shape[0] - 1, matrix.shape[1] - 1)
    svd = TruncatedSVD(
        n_components=components, algorithm="randomized", n_iter=7,
        n_oversamples=10, power_iteration_normalizer="auto", random_state=SVD_SEED,
    )
    reduced = normalize(svd.fit_transform(matrix))
    left = np.array([index[p["fdc_id_older"]] for p in pairs])
    right = np.array([index[p["fdc_id_newer"]] for p in pairs])
    cosine = np.asarray(matrix[left].multiply(matrix[right]).sum(axis=1)).ravel()
    svd_cosine = np.einsum("ij,ij->i", reduced[left], reduced[right])
    rows = [
        {
            "pair_id": p["pair_id"],
            "jaccard": token_jaccard(p["description_older"], p["description_newer"])[0],
            "tfidf_cosine": float(np.clip(cosine[i], 0, 1)),
            "svd_cosine": float(np.clip(svd_cosine[i], -1, 1)),
        }
        for i, p in enumerate(pairs)
    ]
    parameters = {
        "sklearn_version": sklearn.__version__,
        "corpus": "One document per FDC record ID appearing in the bounded pair table",
        "document_count": len(ids),
        "vocabulary_size": len(vectorizer.vocabulary_),
        "jaccard": "services.ml.matching.baseline.token_jaccard (title_shingles)",
        "tfidf": {
            "analyzer": "word", "lowercase": True, "token_pattern": TOKEN_PATTERN,
            "ngram_range": [1, 1], "norm": "l2", "use_idf": True, "smooth_idf": True,
            "sublinear_tf": False, "min_df": 1, "max_df": 1.0, "max_features": None,
            "dtype": "float64", "stop_words": None, "strip_accents": None,
        },
        "svd": {
            "requested_rank": rank, "n_components": components, "algorithm": "randomized",
            "n_iter": 7, "n_oversamples": 10, "power_iteration_normalizer": "auto",
            "random_state": SVD_SEED, "post_projection_normalization": "l2",
        },
    }
    return {"schema_version": 1, "zip_sha256": pair_table["zip_sha256"], "scores": rows}, parameters


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=Path, default=PAIR_TABLE)
    parser.add_argument("--output", type=Path, default=REFERENCE_TABLE)
    parser.add_argument("--parameters", type=Path, default=PARAMETERS)
    args = parser.parse_args(argv)
    table = json.loads(args.pairs.read_text("utf-8"))
    scores, params = reference_scores(table)
    for path, content in ((args.output, scores), (args.parameters, params)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"pairs": len(scores["scores"]), "parameters": params}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
