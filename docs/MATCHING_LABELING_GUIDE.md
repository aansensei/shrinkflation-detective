# Product-Matching Labeling Guide (M1 Cohort: US Beverages)

This guide defines the M1 labeling contract for `services/ml/matching/pilot_labels.v1.jsonl`.

## Cohort scope

- Source: `data/open_prices/state.sqlite3` (read-only `?mode=ro`), Open Prices / Open Food Facts under `ODbL-1.0`.
- Market and category filter: products with at least one US price observation (`osm_address_country_code == "US"`) and `en:beverages` in `categories_tags`, with nonempty `product_name`, `brands`, and `code`.
- Provenance preserved: `product_id`, `code` (leading zeros intact), raw `quantity`, `family_id`, `discovery_source`, and `source_snapshot_sha256`.
- Private `sd-price-book-v1` user entries and synthetic fixtures are strictly excluded.

## Relation taxonomy

1. `comparable_variant` (`is_comparable = true`, `is_confirmed_successor = false`)
   Same brand, product line, flavor, and formulation/sweetener status, differing only in minor naming/punctuation or missing catalog size metadata on one side (e.g., `Pepsi (12 fl oz)` vs `Pepsi (None)` or `REBBL Vanilla Protein Shake` vs `Rebbl Vanilla protien shake`).
2. `coexisting_package_size` (`is_comparable = true`, `is_confirmed_successor = false`)
   Same product, brand, flavor, and formulation sold in explicitly different package sizes or multipack counts (e.g., `Pepsi (12 fl oz)` vs `Pepsi (2 l)`, `Coca-Cola Original Taste (12 fl oz)` vs `Coke Coca-Cola Original Taste (45 fl oz)`). Valid for unit-cost comparison, not proof of shrinkflation replacement.
3. `different_variant` (`is_comparable = false`, `is_confirmed_successor = false`)
   Must not be merged for unit-price comparison. Recorded with `hard_negative_type`:
   - `different_flavor`: different flavor or edition (e.g., `Vanilla` vs `Mocha`, `Mango` vs `Peach`).
   - `sugar_free_vs_regular`: diet, zero sugar, unsweetened, decaffeinated, or reduced-calorie vs regular.
   - `different_formulation`: organic vs conventional, pulp vs no pulp, cocktail vs pure juice, low sodium vs original, sparkling vs still.
   - `different_brand_same_product_type`: different brands selling the same beverage type (e.g., `Twinings Earl Grey` vs `Bigelow Earl Grey`), including pairs sharing a manufacturer UPC-7 prefix (`Schweppes` vs `Canada Dry`).
   - `different_product_type`: unrelated category or format within the brand (e.g., `Frozen Dessert` vs `Coconutmilk`, `Collagen Peptides` powder vs `Collagen Sparkling Water`).
4. `confirmed_successor` (`is_comparable = true`, `is_confirmed_successor = true`)
   Reserved exclusively for pairs with separate dated transition evidence proving one GTIN replaced another. Zero pairs in this single-snapshot Open Prices pilot qualify.
5. `unknown` (`is_comparable = null`, `is_confirmed_successor = false`)
   Insufficient or ambiguous metadata (for example, generic `Sports Drink` or `Cold Brew` without flavor/sweetener specification). Kept out of binary training/evaluation truth and routed to abstention/review.

## Review provenance and quality controls

- Single-reviewer source-metadata audit (`reviewer = "single_pass_source_audit"`). Independent second-human inter-annotator agreement (`kappa`) is not yet measured and must be reported as unmeasured.
- Every pair enforces canonical order (`left_product_id < right_product_id`) with zero duplicates or reversed pairs.
- Pairs discovered outside primary-brand blocking (`outside_block_upc_prefix`, `outside_block_title_shingle`) are retained alongside `brand_block` pairs to measure blocking recall separately.
- Weak heuristic scores and model predictions never enter `pilot_labels.v1.jsonl` as ground truth.

## Pilot evidence limits

The checked-in labels are single-pass source-metadata judgments. They have not
received independent human adjudication. Unknown cases remain unresolved.
Inspecting pilot test outcomes makes those outcomes development evidence for
subsequent repairs; they cannot become a new untouched test by reshuffling.
Reserve new products/families prospectively and document sampling, disagreements
and timed reviewer effort before making deployment quality claims.
See [matching review protocol](MATCHING_REVIEW_PROTOCOL.md) for the append-only
review-event contract (`services/ml/matching/review_events.py`), operator vs
independent adjudication boundary, active timing/idle rules, and prospective
exclusion manifest (`services/ml/matching/prospective_eval.py`).
