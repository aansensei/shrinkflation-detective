# Package Size Reductions in United States Food Records: Findings

**Robustness limit.** The Label Insight time difference is fragile: its 95% interval includes zero when the ten largest brand owners are removed, when each owner receives equal weight. The overall reduction majority survives every requested post hoc stress check.

**Question.** Among United States branded food products in USDA FoodData Central (`2026-10-29` release, `1,986,471` US rows, `440,259` normalized barcodes) whose barcode stays constant, how often do declared package sizes shrink versus grow, by how much, and in which categories?

**Headline answer.** Across `189,576` comparable updates (`107,748` barcodes with two or more distinct revisions; `610` oscillating reversions removed), **468 reductions** and **251 enlargements** survive in the primary `2%` to `25%` band. Reductions are **65.09%** of changes (brand-owner clustered 95% CI **`[58.91%, 71.48%]`**), with a median reduction of **9.20%** (median enlargement **8.33%**). A size change of either direction is rare: about `3` reductions per `1,000` updates at the `2022` to `2023` peak.

**What can be said about time.** Inside one data provider (Label Insight), the reduction share rose from **50.00%** in `2021` to **69.55%** in `2022` to `2023`, a rise of `19.55` points (95% CI `[3.50, 36.05]`). The other provider (`GDSN`) shows no reduction majority that can be distinguished from half: `52.38%` `[31.25, 80.44]` in `2022` to `2023` and `35.56%` `[20.69, 51.35]` in `2024` to `2025`. Label Insight has no data after `2023`, so these records cannot say whether the pattern continued, reversed, or was specific to one provider's coverage.

Collapsing flavor and variety rollouts to one decision per `(brand_owner, before_size, after_size, unit, direction)` leaves `332` reductions and `198` enlargements (`62.64%`, `[56.99, 68.29]`), so multi-flavor rollouts do not explain the majority.

> [!WARNING]
> The owner graded 180 frozen stratified events in two waves. Event precision is 83.42% (95% interval 64.12% to 94.30%) counting unsure as wrong, or 93.30% (95% interval 73.16% to 98.33%) counting unsure as correct, conditional on random sampling within strata. Unsure verdicts were 20 of 60 in the first wave and 3 of 120 in the second, where the USDA record was opened for 13 events. Eight second wave events whose brand differs between records were graded again after the results were seen, changing one from real to unsure. The first wave alone gives 75.50% (22.39% to 96.52%) or 92.88% (35.47% to 99.44%).

## By Data Provider

| Provider | Period | Updated Pairs | Reductions | Enlargements | Red / 1,000 | Reduction Share (95% Brand CI) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Label Insight | `2021` | 18,302 | 26 | 26 | 1.42 | 50.00% (34.09, 64.91) |
| Label Insight | `2022-2023` | 123,223 | 402 | 176 | 3.26 | 69.55% (63.25, 75.74) |
| GDSN | `2021` | 4,596 | 2 | 0 | 0.44 | suppressed |
| GDSN | `2022-2023` | 16,977 | 22 | 20 | 1.30 | 52.38% (31.25, 80.44) |
| GDSN | `2024-2025` | 26,296 | 16 | 29 | 0.61 | 35.56% (20.69, 51.35) |

`18` counted changes cross from one provider to the other between the earlier and later record.

## Yearly Rates

| Year | Updated Pairs | Reductions | Enlargements | Red / 1,000 | Reduction Share (95% Brand CI) | Median Red % | Status |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `2021` | 22,898 | 28 | 26 | 1.22 | 51.85% (36.36, 66.67) | 10.59% | Baseline |
| `2022` | 42,295 | 135 | 65 | 3.19 | 67.50% (57.94, 76.11) | 8.33% | Peak |
| `2023` | 97,905 | 289 | 131 | 2.95 | 68.81% (61.07, 76.13) | 9.84% | Peak |
| `2024` | 17,259 | 11 | 24 | 0.64 | 31.43% (15.00, 50.00) | 6.44% | Thin, GDSN only |
| `2025` | 9,037 | 5 | 5 | 0.55 | suppressed | 5.30% | Thin and suppressed |

`2018` to `2020` hold `182` updated pairs and no changes.

## Sensitivities

| Specification | Reductions | Enlargements | Share (95% CI) | Median Red % |
| --- | ---: | ---: | ---: | ---: |
| `1%` to `25%` | 509 | 287 | 63.94% (58.09, 69.71) | 8.38% |
| `2%` to `25%` (primary) | 468 | 251 | 65.09% (58.91, 71.48) | 9.20% |
| `5%` to `25%` | 361 | 172 | 67.73% (60.23, 74.88) | 10.78% |
| `>= 2%`, no ceiling | 1,749 | 676 | 72.12% (66.44, 77.13) | 80.04% |
| Brand-size deduplicated | 332 | 198 | 62.64% (56.99, 68.29) | 9.09% |

The `80%` median without a ceiling shows that changes above `25%` are mostly single unit versus multipack mismatches.

## Category Leaders (`>= 15` Changes and `>= 500` Updated Pairs)

`10` categories meet both thresholds and `236` are suppressed. Counts per category are small, so the ranking is descriptive.

| Category | Updated Pairs | Reductions | Enlargements | Red / 1,000 | Share (95% Brand CI) | Median Red % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Other Snacks | 2,253 | 15 | 3 | 6.66 | 83.33% (53.85, 100.00) | 10.59% |
| Popcorn, Peanuts, Seeds & Related Snacks | 6,382 | 42 | 9 | 6.58 | 82.35% (65.79, 93.55) | 12.32% |
| Breads & Buns | 3,763 | 24 | 16 | 6.38 | 60.00% (36.84, 81.48) | 8.42% |
| Cakes, Cupcakes, Snack Cakes | 2,763 | 17 | 2 | 6.15 | 89.47% (73.68, 100.00) | 9.09% |
| Yogurt | 6,303 | 38 | 9 | 6.03 | 80.85% (29.73, 100.00) | 14.67% |
| Chips, Pretzels & Snacks | 3,889 | 22 | 0 | 5.66 | 100.00% (100.00, 100.00) | 10.00% |
| Candy | 6,087 | 17 | 5 | 2.79 | 77.27% (45.45, 93.33) | 8.28% |
| Cookies & Biscuits | 4,249 | 9 | 11 | 2.12 | 45.00% (20.00, 70.00) | 6.78% |
| Pickles, Olives, Peppers & Relishes | 2,891 | 5 | 13 | 1.73 | 27.78% (11.11, 77.78) | 7.07% |
| Cheese | 6,831 | 7 | 10 | 1.02 | 41.18% (14.29, 76.92) | 12.19% |

The `100%` interval for chips reflects zero observed enlargements, not certainty.

## Second Implementation Check

After reconciliation, `scripts/recheck_package_sizes.py` was aligned to the primary rules and now matches all `719` primary event IDs, directions and signed changes exactly: `468` reductions, `251` enlargements (`65.09%`), including `424` reductions and `196` enlargements in `2022` to `2023` (`68.39%`). Eight events previously unique to the second implementation were caused by missing compound-volume handling, adding equivalent pound and ounce forms, and omitting metric priority. All were resolved in the second implementation. This agreement documents alignment to the same rules. It does not confirm the method or establish event precision.

A text audit considered all `719` primary events and flagged `664` using overlapping written-form rules: `114` large imperial unit declarations (a deliberately broad trigger for compound forms), `621` multiple-amount strings, `5` fractions, `4` dimension-token changes, and `8` contradictory same-dimension declarations. Multipacks/counts and net/drained terms each flagged zero. All flagged raw pairs were read. Decimal comma parsing was a proved parser error, not a source error. Fixing it changes no primary ID or value, but removes one reduction from the no-ceiling sensitivity (1,750 to 1,749). Contradictory declarations and dimension changes remain unresolved source ambiguities under the frozen rules; they are not certified real package changes.

## Post Hoc Robustness

These checks were selected after inspecting results. Published intervals use `10,000` brand-owner bootstrap replicates from one shared constant and seed `42`. The baseline and main variants are also checked with seed `43`. Leave-one-owner-out rows start at `400`; any endpoint within three points of zero (difference) or half (share) is recomputed with `10,000` draws and the second seed. Both quoted extrema also use `10,000` draws. Owners are ranked by their primary event counts, with normalized owner name breaking ties. Missing owners remain barcode singleton clusters. The equal-owner estimand averages each owner's reduction share among owners present in the corresponding period; the joint bootstrap retains each owner's records across both periods.

| Specification | Reduction share (95% brand CI) | LI difference in points (95% brand CI) |
| --- | --- | --- |
| Without largest owner | 65.95% (59.75, 72.12) | 19.55 (3.50, 36.05) |
| Without largest 5 owners | 63.30% (57.33, 69.51) | 20.34 (2.98, 38.27) |
| Without largest 10 owners | 65.50% (59.43, 71.48) | 15.17 (-2.55, 34.79) |
| Equal owner weight | 64.14% (58.63, 69.52) | 12.85 (-4.91, 30.60) |
| Without single-form unit relabels within 3% | 65.36% (59.16, 71.75) | 19.57 (3.39, 36.16) |
| Without provider crossings | 64.91% (58.53, 71.29) | 19.50 (3.36, 36.10) |

Across all `264` leave-one-owner-out checks, the overall share ranges from `63.94%` (excluding Chobani) to `66.24%` (excluding Tyson); their respective intervals are `[58.01, 70.10]` and `[60.17, 72.22]`. Every overall interval remains above `50%`. The claim about removing Stonyfield Farm alone was Monte Carlo noise and is withdrawn: its LI difference interval is `[1.97, 34.52]` with seed `42`, and `[2.20, 34.39]` with seed `43`, both above zero. The two main specifications that include zero retain that conclusion under both seeds. Matching parser outputs only documents rule alignment, not confirmation. The LI time pattern therefore does not survive every requested specification, while the overall descriptive reduction majority does. This does not establish market representativeness or corporate intent.

The single-form relabel filter removes `6` events; excluding provider crossings removes `18`. The artifact retains the existing `sensitivities` list and puts these results under the separate `robustness` key.

## Scoring the Owner Review

The owner completed all 60 original rows. To reproduce the score from the private completed sheet, run:

```powershell
python -m services.package_sizes.precision --sheet <downloaded-graded.csv>
```

The frozen manifest contains the original sample metadata and the sizes of its `10` populated strata (`719` events). The scorer rejects missing, duplicate, foreign, altered or incompletely graded rows. It weights each stratum's sample precision by its population share, and reports unsure as both wrong and correct. Its conservative 95% interval combines simultaneous exact hypergeometric stratum limits with Bonferroni allocation. This accounts for sampling without replacement and avoids a zero-width all-success interval unless a stratum is fully enumerated. Coverage is conditional on random sampling within the original strata; it does not account for reviewer mistakes. Automated tests use synthetic verdicts. The public aggregate is in `package-size-precision.json`; the second wave [plan](PRECISION_WAVE2_PLAN.md) seeks narrower intervals without changing the published method.

## Comparison With the Preliminary Check

A preliminary check reported `1.2`, `3.3` and `3.0` reductions per `1,000` for `2021` to `2023`. The pipeline gives `1.22`, `3.19` and `2.95` once republished copies are collapsed (deviation 8.1). The preliminary check did not split by data provider, so it did not show that the pattern depends on one provider.

## Reproducing the Republished Row Comparison

The comparison in the [letter about republished copies](https://aansensei.dev/blog/shrinkflation-copies/) is post hoc. The script retains the published parser and event filters and contrasts one row per modified date with every readable row. Run from the repository root with the original USDA archive:

```powershell
python scripts/recount_republished_rows.py data/fdc/FoodData_Central_branded_food_csv_2026-10-29.zip
```

The [aggregate evidence](evidence/republished_rows_2026-10-29.json) includes the archive hash, comparable pair counts, reductions, enlargements, intervals and collapsed row classifications. It contains no individual records.

## What the Data Cannot Say

- **Submission timing is not shelf timing.** `modified_date` records when the USDA FDC entry was updated, not when a reformatted package reached store shelves.
- **Provider coverage changes over time.** See the table by data provider.
- **Voluntary non-random sample.** FDC Branded Foods relies on voluntary manufacturer and GDSN submissions and does not represent a probability sample of US grocery sales.
- **New-barcode replacements are invisible.** Holding `gtin_upc` constant cannot detect downsizing when a manufacturer retires an old barcode and issues a new one.
- **No prices or inflation weights.** FDC contains no shelf prices and no consumer expenditure weights, so no inflation impact can be calculated from this dataset. In official US price measurement, the Bureau of Labor Statistics ([Measuring Shrinkflation and Its Impact on Inflation](https://www.bls.gov/opub/btn/volume-12/measuring-shrinkflation-and-its-impact-on-inflation.htm)) notes that the CPI already treats package size reductions as unit-price increases when pricing the same item, estimating an all-items CPI effect of roughly `0.01%` per year from `2015` to `2019` alongside larger effects in categories such as snacks.
- **Residual measurement uncertainty.** Single-form imperial-to-metric re-labeling (such as `1.1 oz` to `32 g`, `+2.62%`) can clear the `2%` tolerance. The owner-graded sample bounds remain wide and do not establish that each retained change is genuine.

## Appendix: Bounded New-Barcode Candidate Scan (Unconfirmed)

A bounded cross-barcode scan across the top five reduction categories (`18,026` latest-record products across `2,028` brand-category blocks, `2.77 s` matching runtime via `services.ml.matching.baseline`) surfaces `69` pairs sharing high title similarity (`Jaccard >= 0.75`) and a `2%` to `25%` smaller later package (`30` top pairs attached under `unconfirmed_new_barcode_candidates` in `apps/web/public/data/package-size-study.json`). These remain strictly unconfirmed because distinct barcodes can reflect coexisting pack sizes rather than replacements.
