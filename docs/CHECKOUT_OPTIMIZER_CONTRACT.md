# Whole-Package Checkout Optimizer Contract (`schema_version: 1`)

This document specifies the exact mathematical, data-integrity, and bounded-search contract implemented in `apps/web/src/lib/checkoutOptimizer.ts` and surfaced in `apps/web/src/components/CheckoutPlanner.tsx`.

## 1. Boundary and Evidence Rules

1. **No fabricated offers or attributes**: The optimizer never manufactures package sizes, shelf prices, currency exchange rates, live stock availability, or unapproved product links. If any required demand item has zero eligible comparable offers after validation and exclusions, the solver returns `status: "unavailable"` (`unavailableReason: "no_eligible_offers"`) rather than substituting fictional offers.
2. **Storage isolation**: Evaluating a checkout scenario never mutates `sd-price-book-v1` or `sd-basket-config-v1`.
3. **Public observation safety**: Offers with provenance `public_observation` and `priceBasis` equal to `"package"` or `"unknown"` are excluded with `invalid_offer` (`unconfirmed_package_contents`) unless `contentsConfirmed === true` with user-supplied quantity, unit, and pack count. Explicit per-kilogram (`1000 g`), per-liter (`1000 ml`), and per-unit (`1 ct`) bases follow `observationQuantity` in `apps/web/src/lib/shopping.ts`.
4. **Separate subjective visit costs**: Optional per-store `visitCostByStore` values are explicit user-supplied nonnegative numbers. The optimizer never infers travel distance, fuel, wages, or trip time. In every solution, `cashTotal` (cash paid at registers) and `visitCostTotal` (sum of user trip estimates across visited stores) are stored and displayed separately, alongside `combinedObjectiveTotal = cashTotal + visitCostTotal`.

## 2. Exact Integer and Rational Arithmetic

All cost, quantity, and unit-conversion calculations avoid silent floating-point rounding.

### 2.1 Money Precision Scaling

Inputs accept finite decimal numbers or decimal strings (`number | string`) parsed via exact digit and exponent parsing without `Math.round`:

- Default mode (`"scale_1e4"`): scales every monetary amount by `10^4` (`10000n`), supporting up to 4 fractional digits (`0.0001`).
- Currency minor-unit mode (`"currency_minor_unit"`): uses ISO-4217 minor-unit decimals (`0` for `VND`, `JPY`, `KRW`, etc.; `3` for `BHD`, `KWD`, `JOD`, etc.; `4` for `CLF`, `UYW`; `2` otherwise).
- **Sub-precision rejection**: Any price or visit cost containing nonzero digits beyond the active scale (for example, `1.23456` under `1e-4`, or `1.995` under 2-decimal `USD`) is explicitly rejected (`invalid_offer` with detail `sub_precision_money`, or `unavailableReason: "invalid_visit_cost"`).

### 2.2 Exact Unit Factors and Content Rationals

Every `Rational` is maintained in lowest terms (`gcd(|num|, den) = 1`, `den > 0`). Unit conversion factors match `apps/web/src/lib/shopping.ts` with zero decimal truncation:

| Unit | Dimension | Decimal factor | Exact `Rational` (`num / den`) | Integer-only quantity |
| --- | --- | --- | --- | --- |
| `g` | `g` | `1` | `1 / 1` | No |
| `kg` | `g` | `1000` | `1000 / 1` | No |
| `oz` | `g` | `28.349523125` | `226796185 / 8000000` | No |
| `lb` | `g` | `453.59237` | `45359237 / 100000` | No |
| `ml` | `ml` | `1` | `1 / 1` | No |
| `l` | `ml` | `1000` | `1000 / 1` | No |
| `fl_oz` | `ml` | `29.5735295625` | `473176473 / 16000000` | No |
| `ct` | `ct` | `1` | `1 / 1` | Yes |
| `sheet` | `sheet` | `1` | `1 / 1` | Yes |
| `roll` | `roll` | `1` | `1 / 1` | Yes |

Total normalized content per quoted offer is `quantity * packs * unitFactor` in exact `Rational` form. For each demanded item `i`, the solver computes `commonDen_i = lcm` of the denominators of the item's demand and all kept offers' normalized contents, converting every quantity and demand for item `i` into exact `BigInt` integers (`demandInt_i`, `contentInt_j`).

## 3. Offer Validation and Exclusion Reasons

Every offer in `request.offers` is checked before optimization. Excluded offers are returned in `excludedOffers` with one of seven explicit reasons:

1. `invalid_offer`: Missing identity or store, duplicate offer ID, unknown `itemId`, invalid currency code, unsupported unit, invalid provenance, unconfirmed `package`/`unknown` public row, invalid barcode, invalid date, invalid or sub-precision price, invalid quantity (including non-integer `ct`/`sheet`/`roll`), invalid `packs`, invalid or conflicting `maxCount`/`maxPacks`.
2. `zero_stock`: Valid stock cap equal to `0` (`maxCount === 0` or `maxPacks === 0`).
3. `different_currency`: Valid ISO currency differing from `request.currency`.
4. `incompatible_dimension`: Offer unit dimension differing from target demand dimension (for example `oz` mass vs `fl_oz` liquid volume).
5. `unapproved_match`: `comparability.status` is `"unapproved"` or `"rejected"`, or `"exact_identity"` was claimed with mismatching nonempty barcodes.
6. `stale_offer`: `observedOn > referenceDate`, `observedOn` outside `comparisonWindow` (`[start, end]`), `referenceDate - observedOn > maxAgeDays`, or an older observation superseded by a newer date for the same `(itemId, storeKey, variantKey)` (never falling back past a same-day conflict on the latest date).
7. `same_day_conflict`: Two or more offers share `(itemId, storeKey, observedOn)` with either identical normalized contents at different prices, or identical nonempty barcode with different price or contents. All conflicting rows on that date are excluded.

## 4. Store-Preserving Dominance Pruning

Dominance pruning never discards an offer across different stores or when stock caps could force fallback:

Offer `B` safely dominates offer `A` only when all five conditions hold:

1. `B.itemId === A.itemId`
2. `B.storeKey === A.storeKey` (store identity is strictly preserved)
3. `B.maxCount === null` (dominator `B` has no stock cap)
4. `B.contentRational >= A.contentRational`
5. Either `B.priceScaled < A.priceScaled` (strictly lower cash cost for at least as much content at the same store), or `B.priceScaled === A.priceScaled && B.contentRational === A.contentRational && B.id < A.id` (exact economic tie broken deterministically).

Replacing `k` units of `A` with `k` units of `B` preserves the visited store set, preserves store count and `visitCostTotal`, satisfies at least as much demand, respects stock caps, and strictly improves cash cost (or canonical tie order). Thus pruning is provably lossless under `maxStores`, `visitCostByStore`, stock caps, and surplus tie-breaking.

## 5. Exact Branch-and-Bound Solver

### 5.1 Decision Model

For each kept offer `j`, choose integer count `x_j in [0, U_j]` where `U_j = min(maxCount_j, ceil(demandInt_{i(j)} / contentInt_j))`:

- Minimize `cashTotal + visitCostTotal`, where `cashTotal = sum_j (x_j * priceScaled_j)` and `visitCostTotal = sum_{s in usedStores} visitCostScaled_s`.
- Subject to `sum_{j in item(i)} (x_j * contentInt_j) >= demandInt_i` for every item `i`.
- Subject to `|usedStores| <= maxStores` when `maxStores !== null`.

### 5.2 Deterministic Tie-Breaking

When two feasible solutions tie on `combinedObjectiveScaled`, ties are broken strictly in order:

1. Lower `cashTotal` (`cashTotalScaled`)
2. Lower `storeCount` (fewer distinct stores visited)
3. Lower `totalSurplusNormalized` (sum of `(acquired_i - target_i)` in normalized base units, exact `Rational`)
4. Canonical offer count order: sorting kept offer IDs lexicographically ascending, the first index where counts differ prefers the higher count (earlier canonical offer ID wins).

### 5.3 Admissible Lower Bounds

At search node `idx`:

1. For each item `i` with `rem_i > 0`, scan undecided offers `j >= idx` for item `i` that are allowed under `maxStores` (if `usedStoreCount >= maxStores`, only offers at already-visited stores are allowed).
2. Because offers within each item are sorted by exact unit price ascending, greedily filling `rem_i` continuously up to `U_j * contentInt_j` yields the exact LP relaxation lower bound. Only the single partial offer contributes a fractional term, so `ceilDiv(needed * priceScaled, contentInt)` yields an exact integer `BigInt` lower bound `lbCash_i`. If capacity is insufficient (`needed > 0`), the branch is infeasible and pruned immediately.
3. For any item `i` with `rem_i > 0` that has zero allowed offers at already-visited stores, at least one unvisited store among its allowed offers must be opened, adding `extraVisitLb = max_i minNewStoreVisitCost_i` (taking the max across items avoids double-counting a shared store).
4. Prune if `cashSoFar + sum_i lbCash_i + visitCostSoFar + extraVisitLb > best.combinedCost` (or equal `combinedCost` with `lbCash > best.cashTotal`).

### 5.4 Instance Caps, Status Semantics, and Timeout Safety

Default bounded limits:

- `maxItems = 10`
- `maxOffers = 40`
- `maxNodes = 250000`
- `maxMs = 2000`
- Cooperative cancellation via `AbortSignal` (`limits.signal`).

Output `status` distinguishes proof, timeout, infeasibility, and missing inputs:

- `"proven_optimum"`: Search completed without hitting any budget or abort signal and found the global optimum.
- `"feasible_incumbent"`: Search hit `maxNodes`, `maxMs`, or `AbortSignal` after finding at least one feasible plan. Never claims `"proven_optimum"`.
- `"unknown_timeout"`: Search hit `maxNodes`, `maxMs`, or `AbortSignal` before finding any feasible plan. Never claims `"infeasible"` or `"proven_optimum"`.
- `"infeasible"`: Search completed (or capacity precheck failed) with zero feasible solutions within stock caps and `maxStores`.
- `"unavailable"`: Request invalid, instance exceeds `maxItems` or `maxOffers`, or at least one demanded item has zero eligible comparable offers.

## 6. Baselines and Worked Examples

Every feasible result reports two transparent baselines:

1. **Analytical fractional B1 cost (`fractionalB1Cost`)**: Continuous LP cost of buying exact demanded contents (`sum_i target_i * unitPrice`) in exact `Rational` form, respecting stock caps when finite.
2. **Single-offer whole-package baseline (`singleOfferBaseline`)**: Cheapest single eligible offer per item repeated `ceil(demand / offerContent)` times to cover demand within stock limits.

### Worked Example 1: Discrete Package Rounding (`400 g` needed, `300 g @ 2.20`)

- Demand: `400 g`.
- Single eligible offer: `300 g` at `2.20` (unit price `2.20 / 300 g = 0.733333...` per `100 g`).
- Fractional B1 cost: `400 * (2.20 / 300) = 44 / 15 = 2.933333...`.
- Whole-package optimum: `2 x 300 g = 600 g` bought, `200 g` surplus, cash bill `4.40` (discreteness gap `22 / 15 = 1.466666...`).

### Worked Example 2: Lower Unit Price Raising the Checkout Bill

- Demand: `400 g`.
- Offer A: `300 g @ 2.20` (`0.7333...` per `100 g`).
- Offer B: `400 g @ 3.20` (`0.8000` per `100 g`).
- Offer A has a lower unit price (`0.7333 < 0.8000`), yet whole-package granularity forces buying `2 x 300 g = 600 g` for `4.40` (`200 g` surplus), whereas Offer B costs `3.20` (`0 g` surplus). The optimizer picks `1 x Offer B` (`3.20`) and reports Offer A in `lowerUnitPriceTraps`.

### Worked Example 3: Greedy Counterexample (`10` needed, `6 @ 5` vs `10 @ 9`)

- Demand: `10 ct`.
- Offer A: `6 ct @ 5.00` (unit price `0.8333... / ct`, lower unit price).
- Offer B: `10 ct @ 9.00` (unit price `0.9000 / ct`, higher unit price).
- Greedy unit-price selection picks `2 x Offer A = 12 ct` for `10.00`.
- Exact solver picks `1 x Offer B = 10 ct` for `9.00` (`0 ct` surplus).
