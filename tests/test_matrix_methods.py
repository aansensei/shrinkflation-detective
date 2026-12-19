"""Owner exercise tests activate individually when their typed stubs are filled."""

from __future__ import annotations

import pytest

from services.package_sizes import matrix_methods


def test_tfidf_matrix_matches_sklearn():
    np = pytest.importorskip("numpy")
    pytest.importorskip("sklearn")
    from sklearn.feature_extraction.text import TfidfVectorizer

    docs = ["Vanilla OAT oat milk", "oat cocoa milk", "cherry cherry snack", "x"]
    reference = TfidfVectorizer()
    expected = reference.fit_transform(docs).toarray()
    try:
        matrix, vocabulary = matrix_methods.tfidf_matrix(docs)
    except NotImplementedError as error:
        pytest.skip(str(error))
    assert vocabulary == reference.vocabulary_
    assert matrix.shape == expected.shape
    np.testing.assert_allclose(matrix, expected, rtol=1e-10, atol=1e-10)
    np.testing.assert_allclose(np.linalg.norm(matrix, axis=1), [1, 1, 1, 0], atol=1e-10)


def test_truncated_svd_similarity_matches_sklearn():
    np = pytest.importorskip("numpy")
    pytest.importorskip("sklearn")
    from sklearn.decomposition import TruncatedSVD
    from sklearn.metrics.pairwise import cosine_similarity

    matrix = np.array([
        [3., 1., 0., 0.], [2., 2., 0., 1.], [0., 0., 4., 1.],
        [1., 0., 2., 3.], [0., 0., 0., 0.],
    ])
    pairs = [(0, 1), (0, 2), (2, 3), (3, 0), (0, 0), (0, 4)]
    projected = TruncatedSVD(n_components=2, random_state=42, n_iter=7).fit_transform(matrix)
    expected = cosine_similarity(projected)
    try:
        actual = matrix_methods.truncated_svd_similarity(matrix, pairs, 2)
    except NotImplementedError as error:
        pytest.skip(str(error))
    assert actual.shape == (len(pairs),)
    np.testing.assert_allclose(actual, [expected[a, b] for a, b in pairs], atol=1e-8, rtol=1e-8)


def test_ridge_logistic_matches_sklearn_and_loss_never_increases():
    np = pytest.importorskip("numpy")
    pytest.importorskip("sklearn")
    from sklearn.linear_model import LogisticRegression

    features = np.array([
        [-2., 0.], [-1., 1.], [0., -1.], [1., 0.], [2., 1.], [1., -1.],
    ])
    labels = np.array([0, 0, 1, 1, 1, 0], dtype=int)
    strength, step, iterations = 0.35, 0.1, 2000
    reference = LogisticRegression(
        fit_intercept=False, C=1 / (len(labels) * strength), solver="lbfgs",
        max_iter=1000, tol=1e-12,
    ).fit(features, labels)
    try:
        weights, history = matrix_methods.ridge_logistic_gradient_descent(
            features, labels, strength, step, iterations
        )
    except NotImplementedError as error:
        pytest.skip(str(error))
    assert weights.shape == (features.shape[1],)
    assert len(history) == iterations + 1
    assert np.isfinite(history).all()
    assert history[0] == pytest.approx(np.log(2), abs=1e-10)
    assert max(np.diff(history)) <= 1e-12
    assert history[-1] < history[0]
    z = features @ weights
    objective = np.mean(np.logaddexp(0, z) - labels * z) + strength / 2 * (weights @ weights)
    assert history[-1] == pytest.approx(objective, abs=1e-10)
    np.testing.assert_allclose(weights, reference.coef_[0], atol=1e-5, rtol=1e-5)
