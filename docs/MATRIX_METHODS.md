# Matrix methods

`services/package_sizes/matrix_methods.py` implements TF-IDF, truncated SVD
cosine and ridge logistic gradient descent directly in NumPy. The candidate
pipeline ranks pairs with scikit-learn and does not import this module, so these
functions serve as a readable second implementation checked against it.

## 1. TF-IDF

Tokenize lowercase word unigrams with the specified Unicode regular expression.
Build the vocabulary in lexicographic order and count raw occurrences per
document. For N documents, document frequency df(t) counts documents containing
term t. The smooth weight is log((1 + N)/(1 + df(t))) + 1. Multiply the count
matrix by the diagonal IDF weights and normalize nonzero rows to unit L2 norm.

Return a dense float64 matrix and the vocabulary mapping. The test compares
with sklearn to absolute and relative tolerance 1e-10, including a zero row.

## 2. Truncated SVD cosine

Use an uncentered decomposition X = U S V^T. Keep the leading r singular
vectors and compute Z = X V_r. Cosine similarity of projected documents i
and j is Z_i dot Z_j divided by their two norms, with zero for a zero vector.
The test compares selected pair cosines against sklearn within 1e-8.

## 3. Ridge logistic gradient descent

For binary labels and z = Xw, the objective is the mean of
log(1 + exp(z)) minus y*z, plus strength/2 times the squared L2 norm of w.
Start at zero weights. Derive the gradient from the sigmoid derivative,
and use the fixed step to update all coefficients. No intercept is added.
Store the initial objective and the objective after every iteration.

The test compares converged coefficients with a scikit-learn L2 logistic
model without an intercept within 1e-5. The loss is checked for finiteness,
the stated objective and nonincrease at the supplied step within 1e-12.

## Run

The tests need NumPy and scikit-learn from the matching-training extra. They skip
where the extra is not installed, including the default CI job.

```powershell
python -m pip install -e ".[matching-training,dev]"
python -m pytest tests/test_matrix_methods.py -q -rs
```

The reference pipeline remains separate. Similarity or classifier ranking is
only an ordering of candidates. Neither a high score nor the same product
label establishes withdrawal of a barcode, sequence of store sales, or a
market-level rate. Evaluate only human-reviewed frozen samples and do not
interpret out-of-fold logistic scores as calibrated probabilities.

For the blind pool, run the evaluator only when all human labels exist:

```powershell
python -m services.package_sizes.barcode_pair_evaluation --sheet C:\private\completed_barcode_pairs.csv
```

Adding `--publish apps/web/public/data/barcode-pair-check.json` writes aggregate
review counts (each ranking's top list and the random draw) to the public check.

Precision at k reports the number of labelled pairs and both interpretations
of unsure. Recall is relative to the labelled pool only. The grouped classifier
fits a standard scaler and L2 logistic regression within each training fold.
A fold lacking both classes blocks logistic evaluation. The score rankings are
not a model release or a population precision estimate.
