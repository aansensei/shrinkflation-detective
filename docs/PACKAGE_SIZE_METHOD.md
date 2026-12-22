# Package Size Reductions in United States Food Records: Method (A0 Protocol)

This document freezes the sample definition, multi-form package size parser rules, reversion filtering, denominator definitions, suppression rules, uncertainty estimation, sensitivity checks, and owner verification protocol for the USDA FoodData Central (FDC) Branded Foods (`2026-10-29`) package size study prior to executing the full pipeline.

## 1. Archive Provenance and Preliminary Reference Figures

- **Source archive**: `FoodData_Central_branded_food_csv_2026-10-29.zip` (streamed directly via `zipfile.ZipFile` without full extraction).
- **Archive SHA-256**: `17f1e52ea91854d8c6c266487597bf1dd6ce63441bfe27c9e61f64e2768440c7`.
- **Tables streamed**: `branded_food.csv` (barcode, brand, category, `package_weight`, `modified_date`, `available_date`, `market_country`) joined by `fdc_id` to `food.csv` (`description`, `publication_date`).

### Preliminary Reference Figures

These figures come from a preliminary check made before the modular pipeline was built and serve only as a benchmark to audit and explain differences against once our reproducible pipeline finishes:

- **Coverage**: `1,986,352` United States rows, `440,166` normalized barcodes, `223,959` barcodes with at least 2 readable sizes.
- **Primary band (`2%` to `25%`, reversions removed, dated by later `modified_date`)**:
  - `2021`: `28` reductions / `30` enlargements / `1.2` reductions per `1,000` updated pairs (`48%` reduction share).
  - `2022`: `138` reductions / `70` enlargements / `3.3` reductions per `1,000` updated pairs (`66%` reduction share across `2022` to `2023`).
  - `2023`: `291` reductions / `148` enlargements / `3.0` reductions per `1,000` updated pairs (`66%` reduction share across `2022` to `2023`).
  - `2024`: `12` reductions / `24` enlargements / `0.7` reductions per `1,000` updated pairs (`36%` reduction share across `2024` to `2025`).
  - `2025`: `5` reductions / `6` enlargements / `0.6` reductions per `1,000` updated pairs (`36%` reduction share across `2024` to `2025`).
  - Overall median reduction: approximately `9%`.

## 2. Sample Definition and Record Ordering

1. **Country filter**: Retain only rows in `branded_food.csv` where `market_country.strip() == "United States"`.
2. **Barcode normalization**: Normalize `gtin_upc` by stripping leading/trailing whitespace and stripping leading zeros (`gtin_upc.strip().lstrip("0")`). Drop records whose normalized barcode is empty, because USDA FDC mixes zero-padded 12-digit UPC-A, 13-digit EAN-13, and 14-digit GTIN-14 representations for identical physical products.
3. **Food metadata join**: Stream `food.csv` to attach `description` and `publication_date` by `fdc_id` for retained United States rows.
4. **Per-barcode chronological ordering**: Sort records sharing a normalized barcode by `(modified_date, available_date, publication_date, int(fdc_id))`, where ISO `YYYY-MM-DD` strings sort chronologically and blank strings sort earliest. Tie-breaking by `int(fdc_id)` enforces deterministic ordering when multiple records share identical dates.
5. **Event dating**: Each surviving transition between record `i-1` (`before`) and record `i` (`after`) is dated by the later record's `modified_date` (`YYYY-MM-DD`, extracting calendar year `YYYY`). Transitions whose later `modified_date` lacks a valid `YYYY-MM-DD` calendar year are excluded from yearly rate tables.

## 3. Multi-Form Package Size Parser and Matching Rule

USDA FDC `package_weight` strings frequently contain multiple equivalent declarations (such as `"2 oz/58 g"`, `"1 LB/4 OZ/566 g"`, `"1.1 oz/32 g"`, `"6 oz/170 g"`, `"5.3 OZ/150 g"`), compound imperial weights (`"1 LB 4 OZ"` or `"1 LB/4 OZ"` representing `20 oz = 566.99 g`), multipacks (`"12 x 12 fl oz"`, `"4 ct / 12 fl oz"`, `"12 pack 12 oz"`), and count-only declarations (`"24 ct"`, `"12 count"`, `"6 rolls"`).

### Candidate Representation Extraction (`services/package_sizes/parser.py`)

Each raw `package_weight` string is parsed into a list of candidate `(value_in_base_unit, base_unit)` tuples using the unit tables (`UNIT_TO_GRAMS`, `UNIT_TO_ML`, `UNIT_TO_COUNT`) from `services/streaming/unit_normalizer.py`, extended with standard GS1/UNECE and retail abbreviations observed in USDA FDC (`ONZ` -> `oz`, `LBR` -> `lb`, `OZA` -> `fl oz`, `GRM`/`GR`/`GM`/`GMS` -> `g`, `KGM`/`KGS` -> `kg`, `MLT` -> `ml`, `LTR` -> `l`, `GLL` -> `gal`, `QTS` -> `qt`, `PTS` -> `pt`, `EA`/`H87`/`1N`/`PCS`/`POUCHES` -> `ct`) plus leading-dot decimals (`.95 L`) and spoken fractions (`HALF GAL`, `ONE QUART`):

1. **Compound pound-ounce patterns**: Expressions like `1 LB 4 OZ` or `1 LB/4 OZ` (where pounds precede ounces) are summed (`16 * lb + oz`) into one gram candidate (`566.99 g`) in addition to checking any remaining slash-separated metric clause (such as `/566 g`), avoiding false parsing of `"4 OZ"` as a standalone alternative size of `"1 LB/4 OZ/566 g"`.
2. **Multipack patterns**: Expressions of the form `N x M unit`, `N count / M unit`, `N pack M unit`, or `M unit (pack of N)` yield total physical content `(N * M)` in the physical base unit (`g` or `ml`) when `unit` is physical, and also expose `N` in `ct` only when no physical unit is present or as a secondary count representation when count-based comparison is needed. Specifically, for `"12 x 12 fl oz"` or `"4 ct / 12 fl oz"`, the primary physical total is `N * M` in `ml` (or `g`), while `"24 ct"` yields `(24.0, "ct")`.
3. **Multi-form segmentation**: Remaining segments split by `/`, parentheses `(...)`, commas, or semicolons are parsed individually so dual-unit labels (`"6 oz/170 g"`) return both `(170.097, "g")` and `(170.0, "g")` as `(value_in_base_unit, base_unit)` candidates.
4. **Empty vs unparseable accounting**: Track exact counts of US rows that are empty/whitespace-only versus non-empty strings that yield zero valid positive candidates.

### Cross-Form Matching and Change Selection (`compare_package_sizes`)

When comparing `before_raw` against `after_raw` with threshold `min_change_pct` (default `0.02`) and optional ceiling `max_change_pct`:

1. **No-change overlap veto**: Compare all candidate pairs `(v_before, u_before)` and `(v_after, u_after)` sharing `u_before == u_after`. If ANY same-unit pair satisfies `abs(v_after - v_before) / v_before < min_change_pct`, the transition is classified as **no change**. This prevents unit-conversion rounding (for example `"58 g"` to `"2 oz/58 g"`, `"566 g"` to `"1 LB/4 OZ/566 g"`, or `"32 g"` to `"1.1 oz/32 g"`) from registering as a false resize.
2. **Best matched-unit pair selection**: If at least one shared base unit exists and NO same-unit pair is within `min_change_pct`, select the single comparison pair among shared-unit candidates using deterministic priority:
   - Prefer physical units (`g`, `ml`) over count (`ct`), and prefer `g` / `ml` pairs whose original tokens are both metric (exact integer/decimal grams or milliliters) when available.
   - Among remaining candidates in the preferred unit, select the pair with the smallest `abs(v_after - v_before) / v_before` (conservative minimum change consistent with both labels).
3. **Change magnitude and direction**:
   - `pct_change = (v_after - v_before) / v_before` (signed) and `abs_change_pct = abs(pct_change)`.
   - `direction = "reduction"` if `v_after < v_before` else `"enlargement"`.
   - Apply `min_change_pct <= abs_change_pct` and, when `max_change_pct` is set, `abs_change_pct <= max_change_pct`.

## 4. Reversion Removal and Sensitivity Specifications

### Reversion Removal Rule

Within a normalized barcode's ordered readable sequence `r_0, r_1, ..., r_k`:

- Maintain the running clean sequence of records. Whenever a candidate transition `A -> B` (with change `>= min_change_pct`) is followed by a transition `B -> C` where `C` matches `A` within `min_change_pct` in the same base unit (`compare_package_sizes(A, C, min_change_pct=min_change_pct)` reports no change), the intermediate state `B` is flagged as an oscillating reversion (`A -> B -> A`).
- Both the outbound jump `A -> B` and the return jump `B -> A` are removed via transition-stack cancellation, and scanning continues across remaining transitions. Reversion detection is evaluated on all transitions meeting `>= min_change_pct` prior to applying the `max_change_pct` ceiling, because any `20.01%` to `25%` reduction that reverts produces a `> 25%` return enlargement (`25.02%` to `33.33%`).

### Sensitivity Bands

Run the full event extraction pipeline under four change bands (all with reversion removal applied):

1. **Primary**: `2%` to `25%` (`0.02 <= abs_change_pct <= 0.25`).
2. **Lower threshold (`1%` to `25%`)**: `0.01 <= abs_change_pct <= 0.25`.
3. **Stricter threshold (`5%` to `25%`)**: `0.05 <= abs_change_pct <= 0.25`.
4. **No upper ceiling (`>= 2%`)**: `abs_change_pct >= 0.02` (`max_change_pct = None`), capturing large resizes, multipack changes, and extreme outliers.

## 5. Denominators, Rates, and Suppression Thresholds

1. **Updated pairs (`updated_pairs`)**: Consecutive same-barcode record pairs `(i-1, i)` in the ordered sequence where BOTH `before` and `after` have at least one readable parsed size sharing at least one `base_unit` (`g`, `ml`, or `ct`) and the later record has a valid `modified_date` year. We use all consecutive comparable readable pairs (including unchanged pairs) rather than only distinct size transitions because every FDC record update is an observed exposure interval during which a package weight change could be reported.
2. **Primary rates**:
   - `reductions_per_1000_pairs = 1000.0 * reductions / updated_pairs`
   - `reduction_share_pct = 100.0 * reductions / (reductions + enlargements)` (undefined / `None` when `reductions + enlargements == 0`)
   - `median_reduction_pct`: exact median of `100.0 * abs(pct_change)` across reductions.
   - `median_enlargement_pct`: exact median of `100.0 * abs(pct_change)` across enlargements.
3. **Suppression and sparsity rules**:
   - **Per-category (`branded_food_category`)**: Suppress categories with fewer than `15` total changes (`reductions + enlargements < 15`) OR fewer than `500` `updated_pairs`. Report the total count of suppressed categories alongside eligible categories.
   - **Per-year**: Suppress rate/share interpretation for any year with `< 15` total changes (`reductions + enlargements < 15`) OR `< 500` `updated_pairs`. Additionally, mark all years after `2023` (`year >= 2024`: `2024`, `2025`, `2026`) with `is_thin = True` as structurally too sparse in this FDC release to describe a temporal trend.

## 6. Uncertainty and Brand-Size Deduplication

1. **Brand-owner cluster bootstrap**: Resample distinct `brand_owner` clusters with replacement for `B = 400` replicates using fixed random seed `42`. Records with empty `brand_owner` are assigned singleton clusters keyed by normalized barcode (`"__missing__:" + gtin_normalized`) so unrelated unbranded items are not merged into one artificial cluster. Report 95% percentile confidence intervals (`2.5th` and `97.5th` percentiles) for `reduction_share_pct` per year (including pooled `2022-2023` and `2024-2025`) and per eligible category whenever at least 2 clusters have non-zero changes.
2. **Deduplicated brand-size decision variant**: Collapse events sharing `(brand_owner_normalized, round(before_value, 2), round(after_value, 2), unit, direction)` (preserving distinct barcodes when `brand_owner` is empty) so a single corporate packaging change rolled out across multiple flavors or varieties is counted once in sensitivity checks.

## 7. Owner Verification Protocol

Draw a stratified sample of `60` primary events into `handoff/focus/owner_verification_60.csv`, stratified across calendar period (`2021` and earlier, `2022-2023`, `2024+`), top categories versus other categories, and `direction` (`reduction` vs `enlargement`). Leave `owner_verdict` and `owner_notes` strictly empty (`""`). Until the repository owner records verdicts, event precision is reported as `"unmeasured_pending_owner_review"`.

## 8. Deviations Log

Each entry was made after inspecting full outputs. Sections 1 to 7 keep the frozen protocol text, and the entries below take precedence over them.

### 8.1 One record per barcode and modified date

- **Problem.** The archive republishes unchanged records under new `fdc_id` values. Section 5 counted every consecutive row pair, so republished copies entered the denominator as updates (about three quarters of the `2021` pairs).
- **Rule.** Within a normalized barcode, only the row with the newest `(publication_date, fdc_id)` for each `modified_date` is kept. This replaces the ordering in section 2 step 4. `270,273` rows collapse and `107,748` barcodes keep two or more revisions.

### 8.2 Split by data provider

- **Problem.** `data_source` changes over time: Label Insight (`LI`) ends in `2023` and `GDSN` carries the later years. A pooled yearly pattern mixes a change over time with a change of provider.
- **Rule.** Every update pair is assigned to the provider of its later record. Shares, rates and brand-clustered intervals are reported per provider and period, and the headline change over time is the `LI` share difference between `2021` and `2022-2023` with a bootstrap interval for the difference.

### 8.3 Compound quart and pint volumes

- **Problem.** `1 QT/1.8 FL OZ` (one litre) was read as `946 ml`, so a relabel to `1 LTR` counted as an enlargement.
- **Rule.** A quart or pint followed by a smaller, non-equivalent fluid ounce amount is summed into one volume, the same treatment section 3 gives pounds and ounces. This removed `2` false enlargements.

### 8.4 Mixed fractions

- **Problem.** `8 1/2 oz` was read as `1/2 oz`.
- **Rule.** A whole number followed by a proper fraction is one amount. Event counts and shares are unchanged, because the affected events also carry a metric form that already decided them.

### Numbers before and after

| Measure | Before (8.1 to 8.3) | After |
| --- | ---: | ---: |
| Updated pairs | 459,540 | 189,576 |
| Reductions / enlargements | 484 / 271 | 468 / 251 |
| Reduction share (95% CI) | 64.11% (58.32, 70.06) | 65.09% (59.45, 71.05) |
| `2021` reductions per 1,000 | 0.31 | 1.22 |
| `2022` reductions per 1,000 | 2.00 | 3.19 |
| `2023` reductions per 1,000 | 2.48 | 2.95 |
| Reversions removed | 794 | 610 |
| Brand-size deduplicated | 347 / 215 (61.74%) | 332 / 198 (62.64%) |

### 8.5 Event reconciliation and machine text audit (2026-12-12)

The second implementation was aligned to the primary rules after reconciliation. It exposes event IDs and retains metric-token origin. It treats slash-equivalent pound/ounce forms as alternatives, sums non-equivalent quart/pint plus fluid ounces, and reads mixed fractions. Physical candidates control both the overlap veto and pair selection, with both-metric then any-metric priority. These implement section 3 and the existing deviations rather than altering the primary method. Eight events unique to the second implementation disappear; all 719 primary event IDs and values match. The primary extraction is unchanged.

The machine audit flags written-form risks, not precision. A broad large-imperial-token trigger includes simple pound declarations; other rules cover count/multipack syntax, fractions, net/drained keywords, multiple raw numbers, changed dimension sets and same-dimension candidates more than 5% apart. Raw strings for all flagged events were read. Source contradictions remain unresolved and do not authorize invented corrections. No owner verdict or note is assigned.

| Measure | Before reconciliation | After reconciliation |
| --- | ---: | ---: |
| Primary reductions / enlargements | 468 / 251 | 468 / 251 |
| Second implementation reductions / enlargements | 471 / 256 | 468 / 251 |
| Primary reduction share | 65.09% | 65.09% |
| Event IDs unique to one implementation | 8 | 0 |
| Original sampled IDs removed or changed | 0 | 0 |

### 8.6 Post hoc robustness (2026-12-12)

These specifications were selected after looking at the full results and are explicitly post hoc. They do not replace the frozen sensitivities. The new top-level `robustness` object reports removal of the largest 1, 5 and 10 owners, every leave-one-owner-out result and its extreme overall shares, equal-owner weighting, removal of single-form imperial/metric switches within 3%, and removal of every cross-provider event. Each retained set reports the overall share and the LI 2021 versus 2022 to 2023 difference with brand-clustered intervals (400 replicates, seed 42). Largest means primary event count; ties use normalized owner key. Missing owners remain barcode singleton clusters.

Equal-owner weighting means the arithmetic mean of within-owner reduction fractions, among owners present in the relevant set or period. Joint resampling uses the union of owners and keeps both periods together, omitting absent period contributions in each draw. The 3% relabel filter requires exactly one parsed physical representation on each side, opposite metric flags, the same dimension, and absolute relative difference at most 0.03. It does not infer an intent to relabel.

The reduction majority survives all these stress checks. The LI difference does not: its interval includes zero after removing the ten largest owners, with equal-owner weighting. These are descriptive results for the observed voluntary records.

### 8.7 Frozen stratified precision scoring (2026-12-12)

The original 60-event sample and the original top-five category tier are retained. A versioned manifest freezes all immutable sample columns, population size, archive hash, population fingerprint and each populated stratum size. No owner annotations enter this manifest. A completed downloaded sheet must match its full ID set and immutable values and contain only real, false or unsure verdicts. Both treatments of unsure are reported. The estimator is the sum of stratum population proportions times within-stratum sampled precision.

For each scenario, exact hypergeometric population-success intervals use two-sided tail probability 0.05 divided by twice the number of populated strata. Their population-count bounds are summed and divided by total population. Bonferroni gives a conservative simultaneous 95% interval conditional on random sampling within each frozen stratum. Fully observed strata have exact bounds. The interval addresses sampling uncertainty, not grading validity. Automated test sheets are synthetic only. On 2026-12-12, the original grading had not been completed.

### 8.8 Bootstrap Monte Carlo stability (2026-12-12)

This deviation replaces section 6's 400-draw setting for published intervals with the shared 10,000-draw constant in rates.py, also used by robustness.py. Main variants and the baseline use seeds 42 and 43. Leave-one-owner-out rows may start at 400, but any interval endpoint within 3 points of zero for a difference or 50 for a share is recomputed at 10,000 with the second seed. The two extrema quoted in the findings also use 10,000. Conclusions are labeled only when both seeds agree; otherwise they are marked seed_sensitive. The earlier Stonyfield statement is withdrawn as Monte Carlo noise.

| Interval | 400 draws, seed 42 | 10,000 draws, seed 42 | 10,000 draws, seed 43 |
| --- | --- | --- | --- |
| Overall share | [59.45, 71.05] | [58.91, 71.48] | [58.73, 71.50] |
| LI difference | [3.43, 35.27] | [3.50, 36.05] | [3.41, 35.48] |
| LI difference without largest 10 | [-2.74, 32.07] | [-2.55, 34.79] | [-2.35, 34.27] |
| LI difference with equal owner weight | [-6.05, 30.69] | [-4.91, 30.60] | [-5.00, 30.96] |
| LI difference without Stonyfield Farm | [-0.33, 34.12] | [1.97, 34.52] | [2.20, 34.39] |

### 8.9 Decimal commas (2026-12-12)

One or two digits after a comma are decimals (`2,55 kg` means 2,550 g, `1,5 L` means 1,500 ml); comma-separated three-digit groups retain thousands semantics (`1,000 g` means 1,000 g). Both parser implementations handle this in their own preprocessing. The earlier reconciliation misclassified this as a source error. The literal 0Z typo is not reinterpreted; the accompanying metric form still supplies the size. The primary 468 reductions, 251 enlargements and all 719 IDs and values are unchanged. Only the no-ceiling sensitivity loses one reduction, from 1,750 to 1,749. The original 60 sampled IDs and immutable metadata remain unchanged.

### 8.10 Display of the time-pattern limit (2026-12-12)

The home-page rise card and method-page data limits show English and Vietnamese warnings for the two specifications whose LI intervals include zero under both seeds: removing the ten largest brand owners and equal owner weighting. Bounds and the excluded owner count come from validated robustness data, never numeric UI literals. Missing robustness produces no extra warning. This display does not imply a new precision measurement.

### 8.11 Precision publication

The frozen manifest and study provenance remain unchanged. The optional public precision artifact is prepared only after the owner scores the full private sheet. The publication command replays the score against the frozen manifest and exposes the aggregate estimates and intervals for both treatments of unsure, not private rows or notes. Missing or invalid precision data leaves the site unmeasured. The estimates address sampling uncertainty conditional on random sampling within strata, not grading validity. Follow the [human evidence runbook](HUMAN_EVIDENCE_RUNBOOK.md#1-original-60-event-usda-fdc-package-size-sheet).

### 8.12 Published precision and second wave design (2026-12-19)

The owner graded the 60 frozen stratified events. Event precision is 75.50% (95% interval 22.39% to 96.52%) counting unsure as wrong, or 92.88% (95% interval 35.47% to 99.44%) counting unsure as correct, conditional on random sampling within strata. The interval addresses sampling uncertainty, not grading validity. The [second wave plan](PRECISION_WAVE2_PLAN.md) fixes its allocation and seed without using verdicts. The combined result for 180 events is published separately in `package-size-precision-combined.json`: 83.42% (95% interval 64.12% to 94.30%) counting unsure as wrong, or 93.30% (95% interval 73.16% to 98.33%) counting unsure as correct. Unsure verdicts were 20 of 60 in the first wave and 3 of 120 in the second, and the grader opened the USDA record for 13 second wave events. Eight of those events, whose brand differs between records, were graded again after the results were seen, changing one from real to unsure.

For a full reproducibility rebuild from the downloaded archive, use a separate blank verification CSV outside the repository. This rebuild regenerates study outputs and is not the second wave command.

```powershell
python -m services.package_sizes.study --zip <path to the FoodData Central zip> --verification-csv C:\private\sample_rebuild.csv
```
