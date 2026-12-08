# Package Size Reductions in United States Food Records: Findings

**Question.** Among United States branded food products in USDA FoodData Central (`2026-10-29` release, `1,986,471` US rows, `440,259` normalized barcodes) whose barcode stays constant, how often do declared package sizes shrink versus grow, by how much, and in which categories?

**Headline answer.** Across `189,576` comparable updates (`107,748` barcodes with two or more distinct revisions; `610` oscillating reversions removed), **468 reductions** and **251 enlargements** survive in the primary `2%` to `25%` band. Reductions are **65.09%** of changes (brand-owner clustered 95% CI **`[59.45%, 71.05%]`**), with a median reduction of **9.20%** (median enlargement **8.33%**). A size change of either direction is rare: about `3` reductions per `1,000` updates at the `2022` to `2023` peak.

**What can be said about time.** Inside one data provider (Label Insight), the reduction share rose from **50.00%** in `2021` to **69.55%** in `2022` to `2023`, a rise of `19.55` points (95% CI `[3.43, 35.27]`). The other provider (`GDSN`) shows no reduction majority that can be distinguished from half: `52.38%` `[33.98, 80.02]` in `2022` to `2023` and `35.56%` `[21.41, 53.86]` in `2024` to `2025`. Label Insight has no data after `2023`, so these records cannot say whether the pattern continued, reversed, or was specific to one provider's coverage.

Collapsing flavor and variety rollouts to one decision per `(brand_owner, before_size, after_size, unit, direction)` leaves `332` reductions and `198` enlargements (`62.64%`, `[57.46, 68.62]`), so multi-flavor rollouts do not explain the majority.

> [!WARNING]
> **Event precision is unmeasured** until the repository owner records verdicts in `handoff/focus/owner_verification_60.csv`.

## By Data Provider

| Provider | Period | Updated Pairs | Reductions | Enlargements | Red / 1,000 | Reduction Share (95% Brand CI) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Label Insight | `2021` | 18,302 | 26 | 26 | 1.42 | 50.00% (35.28, 63.06) |
| Label Insight | `2022-2023` | 123,223 | 402 | 176 | 3.26 | 69.55% (63.19, 75.49) |
| GDSN | `2021` | 4,596 | 2 | 0 | 0.44 | suppressed |
| GDSN | `2022-2023` | 16,977 | 22 | 20 | 1.30 | 52.38% (33.98, 80.02) |
| GDSN | `2024-2025` | 26,296 | 16 | 29 | 0.61 | 35.56% (21.41, 53.86) |

`18` counted changes cross from one provider to the other between the earlier and later record.

## Yearly Rates

| Year | Updated Pairs | Reductions | Enlargements | Red / 1,000 | Reduction Share (95% Brand CI) | Median Red % | Status |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `2021` | 22,898 | 28 | 26 | 1.22 | 51.85% (35.99, 66.67) | 10.59% | Baseline |
| `2022` | 42,295 | 135 | 65 | 3.19 | 67.50% (57.64, 76.71) | 8.33% | Peak |
| `2023` | 97,905 | 289 | 131 | 2.95 | 68.81% (61.39, 75.39) | 9.84% | Peak |
| `2024` | 17,259 | 11 | 24 | 0.64 | 31.43% (16.12, 47.64) | 6.44% | Thin, GDSN only |
| `2025` | 9,037 | 5 | 5 | 0.55 | suppressed | 5.30% | Thin and suppressed |

`2018` to `2020` hold `182` updated pairs and no changes.

## Sensitivities

| Specification | Reductions | Enlargements | Share (95% CI) | Median Red % |
| --- | ---: | ---: | ---: | ---: |
| `1%` to `25%` | 509 | 287 | 63.94% (58.01, 69.43) | 8.38% |
| `2%` to `25%` (primary) | 468 | 251 | 65.09% (59.45, 71.05) | 9.20% |
| `5%` to `25%` | 361 | 172 | 67.73% (60.04, 74.23) | 10.78% |
| `>= 2%`, no ceiling | 1,750 | 676 | 72.14% (66.27, 77.48) | 80.04% |
| Brand-size deduplicated | 332 | 198 | 62.64% (57.46, 68.62) | 9.09% |

The `80%` median without a ceiling shows that changes above `25%` are mostly single unit versus multipack mismatches.

## Category Leaders (`>= 15` Changes and `>= 500` Updated Pairs)

`10` categories meet both thresholds and `236` are suppressed. Counts per category are small, so the ranking is descriptive.

| Category | Updated Pairs | Reductions | Enlargements | Red / 1,000 | Share (95% Brand CI) | Median Red % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Other Snacks | 2,253 | 15 | 3 | 6.66 | 83.33% (53.25, 100.00) | 10.59% |
| Popcorn, Peanuts, Seeds & Related Snacks | 6,382 | 42 | 9 | 6.58 | 82.35% (67.39, 93.48) | 12.32% |
| Breads & Buns | 3,763 | 24 | 16 | 6.38 | 60.00% (35.28, 81.26) | 8.42% |
| Cakes, Cupcakes, Snack Cakes | 2,763 | 17 | 2 | 6.15 | 89.47% (73.68, 100.00) | 9.09% |
| Yogurt | 6,303 | 38 | 9 | 6.03 | 80.85% (21.95, 100.00) | 14.67% |
| Chips, Pretzels & Snacks | 3,889 | 22 | 0 | 5.66 | 100.00% (100.00, 100.00) | 10.00% |
| Candy | 6,087 | 17 | 5 | 2.79 | 77.27% (46.67, 94.12) | 8.28% |
| Cookies & Biscuits | 4,249 | 9 | 11 | 2.12 | 45.00% (20.00, 70.59) | 6.78% |
| Pickles, Olives, Peppers & Relishes | 2,891 | 5 | 13 | 1.73 | 27.78% (11.11, 77.78) | 7.07% |
| Cheese | 6,831 | 7 | 10 | 1.02 | 41.18% (17.35, 72.73) | 12.19% |

The `100%` interval for chips reflects zero observed enlargements, not certainty.

## Second Implementation Check

`scripts/recheck_package_sizes.py` reimplements parsing and event extraction for the same method and finds `471` reductions and `256` enlargements (`64.79%`), with `427` and `200` in `2022` to `2023` (`68.10%`). The gap of a few events comes from parser differences. This checks the code, not the method, and it is not a measure of precision.

## Comparison With the Preliminary Check

A preliminary check reported `1.2`, `3.3` and `3.0` reductions per `1,000` for `2021` to `2023`. The pipeline gives `1.22`, `3.19` and `2.95` once republished copies are collapsed (deviation 8.1). The preliminary check did not split by data provider, so it did not show that the pattern depends on one provider.

## What the Data Cannot Say

- **Submission timing is not shelf timing.** `modified_date` records when the USDA FDC entry was updated, not when a reformatted package reached store shelves.
- **Provider coverage changes over time.** See the table by data provider.
- **Voluntary non-random sample.** FDC Branded Foods relies on voluntary manufacturer and GDSN submissions and does not represent a probability sample of US grocery sales.
- **New-barcode replacements are invisible.** Holding `gtin_upc` constant cannot detect downsizing when a manufacturer retires an old barcode and issues a new one.
- **No prices or inflation weights.** FDC contains no shelf prices and no consumer expenditure weights, so no inflation impact can be calculated from this dataset. In official US price measurement, the Bureau of Labor Statistics ([Measuring Shrinkflation and Its Impact on Inflation](https://www.bls.gov/opub/btn/volume-12/measuring-shrinkflation-and-its-impact-on-inflation.htm)) notes that the CPI already treats package size reductions as unit-price increases when pricing the same item, estimating an all-items CPI effect of roughly `0.01%` per year from `2015` to `2019` alongside larger effects in categories such as snacks.
- **Pending manual audit.** Single-form imperial-to-metric re-labeling (such as `1.1 oz` to `32 g`, `+2.62%`) can clear the `2%` tolerance; verified precision awaits owner review of `handoff/focus/owner_verification_60.csv`.

## Appendix: Bounded New-Barcode Candidate Scan (Unconfirmed)

A bounded cross-barcode scan across the top five reduction categories (`18,026` latest-record products across `2,028` brand-category blocks, `2.08 s` matching runtime via `services.ml.matching.baseline`) surfaces `69` pairs sharing high title similarity (`Jaccard >= 0.75`) and a `2%` to `25%` smaller later package (`30` top pairs attached under `unconfirmed_new_barcode_candidates` in `apps/web/public/data/package-size-study.json`). These remain strictly unconfirmed because distinct barcodes can reflect coexisting pack sizes rather than replacements.
