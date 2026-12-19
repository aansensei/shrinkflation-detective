"""TF-IDF, truncated SVD and ridge logistic gradient descent written directly in NumPy."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray


def tfidf_matrix(documents: Sequence[str]) -> tuple[NDArray[np.float64], dict[str, int]]:
    r"""Return dense float64 TF-IDF rows and a zero-based vocabulary index.

    Match barcode_reference.py and sklearn TfidfVectorizer: lowercase, word
    unigrams matching Unicode regex (?u)\b\w\w+\b, no stop words. For N documents,
    idf(t) = log((1 + N) / (1 + df(t))) + 1, and tf(t, d) is the raw count.
    Multiply tf by idf and divide each nonzero row by its L2 norm. A zero row
    stays zero. Vocabulary indices follow lexicographic term order. The corpus
    must contain at least one valid token.
    """
    import numpy as np

    token = re.compile(r"(?u)\b\w\w+\b")
    tokens = [token.findall(document.lower()) for document in documents]
    vocabulary = {term: i for i, term in enumerate(sorted({t for row in tokens for t in row}))}
    if not vocabulary:
        raise ValueError("The corpus has no valid token")
    matrix = np.zeros((len(documents), len(vocabulary)))
    for row, terms in enumerate(tokens):
        for term in terms:
            matrix[row, vocabulary[term]] += 1
    matrix *= np.log((1 + len(documents)) / (1 + (matrix > 0).sum(axis=0))) + 1
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return np.divide(matrix, norms, out=np.zeros_like(matrix), where=norms > 0), vocabulary


def truncated_svd_similarity(
    matrix: NDArray[np.float64], pairs: Sequence[tuple[int, int]], rank: int
) -> NDArray[np.float64]:
    """Return cosine similarities in pair order using rank-r projected rows.

    Refer to barcode_reference.py and sklearn TruncatedSVD. Use the uncentered
    singular value decomposition X = U S V^T and take Z = X V_r = U_r S_r.
    Each similarity is the dot product of two projected rows divided by the
    product of their L2 norms. A zero vector gives cosine zero. The valid rank
    is positive and strictly smaller than both matrix dimensions.
    """
    import numpy as np

    if not 0 < rank < min(matrix.shape):
        raise ValueError("Rank must be positive and smaller than both matrix dimensions")
    right_vectors = np.linalg.svd(matrix, full_matrices=False)[2]
    projected = matrix @ right_vectors[:rank].T
    norms = np.linalg.norm(projected, axis=1, keepdims=True)
    # Rows outside the leading subspace project to rounding noise, which counts as zero.
    unit = np.divide(projected, norms, out=np.zeros_like(projected), where=norms > 1e-12)
    cosines = [unit[left] @ unit[right] for left, right in pairs]
    return np.clip(np.asarray(cosines, dtype=np.float64), -1.0, 1.0)


def ridge_logistic_gradient_descent(
    features: NDArray[np.float64],
    labels: NDArray[np.int_],
    strength: float,
    step: float,
    iterations: int,
) -> tuple[NDArray[np.float64], list[float]]:
    """Return zero-initialized gradient descent weights and objective history.

    For n examples, binary y and z = Xw, minimize
    L(w) = mean(log(1 + exp(z)) - y*z) + strength/2 * ||w||_2^2.
    Use a numerically stable logistic loss, no implicit intercept and a fixed
    positive step. The gradient is X^T(sigmoid(Xw) - y)/n + strength*w.
    Use exactly iterations updates. History includes the initial objective and
    one objective after each update. The supplied test step is small enough
    for nonincreasing loss. All coefficients are penalized. Compare with
    sklearn LogisticRegression(fit_intercept=False, C=1/(n*strength)).
    """
    import numpy as np

    def objective(weights: NDArray[np.float64]) -> float:
        z = features @ weights
        penalty = strength / 2 * (weights @ weights)
        return float(np.mean(np.logaddexp(0, z) - labels * z) + penalty)

    weights = np.zeros(features.shape[1])
    history = [objective(weights)]
    for _ in range(iterations):
        # exp(-logaddexp(0, -z)) is the sigmoid without overflow for large negative z.
        probability = np.exp(-np.logaddexp(0, -(features @ weights)))
        gradient = features.T @ (probability - labels) / len(labels) + strength * weights
        weights = weights - step * gradient
        history.append(objective(weights))
    return weights, history
