# Historical Quantity Evidence Contract

This contract defines the single canonical representation for independently sourced
historical package-quantity evidence consumed by both Python validation/export
(`services/ingestion/quantity_evidence.py`) and the Next.js web application
(`apps/web/src/lib/quantityEvidence.ts` and `apps/web/src/lib/verifiedShrinkCases.ts`).

## Canonical source and generated artifact

* **Canonical tracked source**: `apps/web/src/data/quantity_evidence.v1.json` (`schema_version: 1`, `is_synthetic: false`).
* **Generated public artifact**: `apps/web/public/data/quantity-evidence.json` (gitignored; generated during publication by `python -m services.ingestion.quantity_evidence` and verified byte-for-byte in `services/ingestion/web_publication.py` with `registry_sha256` bound in `release-manifest.json`).
* **Shared synthetic golden fixtures**: `tests/fixtures/quantity_evidence_golden.json` (`is_synthetic: true`; never shipped as production registry entries).

## Units and conversion conventions

* Solid mass (`g`): `g` (`1`), `kg` (`1000`), `oz` (`28.349523125`), `lb` (`453.59237`).
* Liquid volume (`ml`): `ml` (`1`), `l` (`1000`), `us_fl_oz` (`29.5735295625`).
* Discrete counts (kept strictly separate): `count`/`ct` (`ct`), `sheet` (`sheet`), `roll` (`roll`). Discrete units require whole-number quantities.
* Fluid-ounce jurisdiction policy: mass `oz` and fluid ounces are distinct. When a source label uses fluid ounces without confirming US versus Imperial jurisdiction, record `unit: "ambiguous_fl_oz"`. The validator preserves the record and marks arithmetic `not_ready` (`ambiguous_fluid_ounce`) rather than silently assuming a jurisdiction.
* All calculations use unrounded `Decimal` arithmetic in Python and unrounded IEEE-754 arithmetic in TypeScript; rounding occurs only at display time.

## Temporal precision and provenance

* Every `before.observed_period`, `after.observed_period`, and `source.published` field declares `{ "precision": "exact_date" | "month" | "year" | "unknown", "value": string | null }`.
* `year` (`YYYY`) is never converted to `YYYY-01-01`. `unknown` requires `value: null`.
* Source publication dates are stored separately from observed purchase periods.
* `source.available_at` records an independently established timezone-aware source availability timestamp or `null`. A publication day or month cannot establish an exact midnight availability. All six historical cases retain `null`; historical point-in-time availability remains unverified.
* `review.status` distinguishes `prior_manual_review`, `fresh_source_checked`, and `structural_only`.

## Separate eligibility outcomes

1. **`historical_comparison` (`ready` vs `not_ready`)**: Evaluates whether a case has compatible non-ambiguous units and a valid same-currency before/after price pair for the detective shelf. Unknown prices remain `null` and produce `not_ready` (`missing_price_pair`); current offers are never borrowed.
2. **`exact_observation_join` (`eligible` vs `blocked`)**: Requires a confirmed string barcode, named retailer, independently confirmed positive Open Prices `product.location_id`, exact dates, compatible dimensions and paired same-currency prices. Matching additionally requires the same country, location, package price basis and both source-reported prices in the dated history. UK and GB country labels are treated as equivalent. Structural-only real evidence cannot match. Same-day price disagreement and conflicting quantity evidence are excluded. This retrospective match does not establish point-in-time model eligibility.

Export verification recomputes canonical facts and matching, binds the exact input
snapshot SHA-256 and compares deployed bytes. Copying a valid registry digest onto
altered case contents or matching counts cannot pass. Synthetic registries are
rejected before any public output is written. `matched_series_count` counts distinct
histories; `matched_pair_count` counts accepted pairs within them.

## Maintainer workflow: adding and validating a source-reviewed pair

1. Confirm primary source evidence (publisher, HTTPS URL, exact locator, before/after raw quantities, pack counts, and whether prices, retailer, barcode, and exact dates are stated).
2. Add a new object with a unique lowercase `id` to `apps/web/src/data/quantity_evidence.v1.json`. Keep any unstated barcode, retailer, price, or exact date explicitly `null` or `unknown`.
3. Validate locally without touching any database:

```bash
python -m services.ingestion.quantity_evidence --validate-only
python -m pytest tests/test_quantity_evidence.py -q
node --experimental-strip-types --test tests/web_quantity_evidence.test.mjs tests/web_verified_cases.test.mjs
```

4. Inspect exact-join status and scope. Missing barcodes, location IDs or dates stay
   blocked. Do not infer a store branch from its chain name. A source comparison
   can remain useful on the historical shelf without being eligible for this join.
