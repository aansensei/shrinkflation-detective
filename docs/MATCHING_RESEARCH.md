# Matching research candidate: Ditto

Recommended reading: Yuliang Li, Jinfeng Li, Yoshihiko Suhara, AnHai Doan and
Wang-Chiew Tan, *Deep Entity Matching with Pre-Trained Language Models*,
PVLDB 14(1), 50 to 60, DOI 10.14778/3421424.3421431.

Primary sources:

* [Published paper](https://www.vldb.org/pvldb/vol14/p50-li.pdf).
* [Authors' implementation](https://github.com/megagonlabs/ditto).
* [UW Magellan research page](https://pages.cs.wisc.edu/~anhai/projects/magellan/research.html).

## What the paper contributes

Ditto serializes record attributes and fine-tunes a pretrained language model
to classify candidate pairs as the same entity or different entities. It explores
domain information, text summarization and augmentation. Section 6 notes that
labeled examples remain necessary and numerical data can be difficult for
general-language models. Section 4 selects checkpoints on validation data.

## Proposed project adaptation

This is a proposed experiment, not an adopted or trained project model. Our
comparability task differs from entity identity: two package sizes may be
comparable without sharing a GTIN or establishing succession. Keep the existing
multi-outcome labels and dated-evidence requirement.

1. Freeze the candidate set and family-disjoint split before outcomes. Preserve
   the current rules and logistic baselines.
2. Prepare one serialized-text challenger using only allowed captured product
   fields. Keep quantities and units intact; do not augment away flavor, size or
   concentration distinctions that determine the label.
3. Train only on resolved training labels. Unknown and disputed cases stay
   outside binary truth. Select settings on validation data, never test outcomes.
4. Compare held-out AP, precision/recall, unresolved rates, per-pair latency and
   reviewer time at the same review budget. Inspect errors involving numbers.
5. Retain shadow_only and independent prospective review. Similarity cannot
   supply missing historical quantities or confirm shrinkage.

The current small inspected pilot does not establish that a Transformer will
beat logistic regression. Do not download weights, add dependencies or claim
paper benchmark results as project performance. This note changes no serving
path, model bundle, forecast gate or production data.
