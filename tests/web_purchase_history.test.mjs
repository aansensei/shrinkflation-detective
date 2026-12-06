import test from "node:test";
import assert from "node:assert/strict";
import {
  buildPersonalPurchaseHistory,
  comparePurchaseEntries,
  parsePriceBook,
} from "../apps/web/src/lib/shopping.ts";

const makeEntry = (patch = {}) => ({
  id: "fixture-1",
  source: "user",
  name: "Fixture Pantry Item",
  barcode: "0005012345678",
  store: "Corner Grocer",
  purchased_on: "2026-01-10",
  price: 1,
  quantity: 200,
  unit: "g",
  packs: 1,
  currency: "GBP",
  ...patch,
});

function assertApprox(actual, expected, tolerance = 1e-6, label = "") {
  assert.ok(
    Number.isFinite(actual) && Math.abs(actual - expected) <= tolerance,
    `${label}: expected ${expected} (+/- ${tolerance}), got ${actual}`,
  );
}

test("fixture 1: 1 GBP 200 g to 1 GBP 180 g decomposes unchanged price with smaller contents", () => {
  const before = makeEntry({ id: "f1-a", purchased_on: "2026-01-01", price: 1, quantity: 200, unit: "g", currency: "GBP" });
  const after = makeEntry({ id: "f1-b", purchased_on: "2026-02-01", price: 1, quantity: 180, unit: "g", currency: "GBP" });
  const res = comparePurchaseEntries(before, after);
  assert.equal(res.status, "ready");
  assert.equal(res.source, "user");
  assertApprox(res.quantityChangePct, -10, 1e-9, "quantityChangePct");
  assertApprox(res.shelfPriceChangePct, 0, 1e-9, "shelfPriceChangePct");
  assertApprox(res.unitCostChangePct, 11.111111, 1e-6, "unitCostChangePct");
  assert.equal(res.gapDays, 31);
});

test("fixture 2: 2.50 GBP 400 g to 2.20 GBP 300 g shows lower shelf price with higher unit cost", () => {
  const before = makeEntry({ id: "f2-a", purchased_on: "2026-01-01", price: 2.5, quantity: 400, unit: "g", currency: "GBP" });
  const after = makeEntry({ id: "f2-b", purchased_on: "2026-03-01", price: 2.2, quantity: 300, unit: "g", currency: "GBP" });
  const res = comparePurchaseEntries(before, after);
  assert.equal(res.status, "ready");
  assertApprox(res.quantityChangePct, -25, 1e-9, "quantityChangePct");
  assertApprox(res.shelfPriceChangePct, -12, 1e-9, "shelfPriceChangePct");
  assertApprox(res.unitCostChangePct, 17.333333, 1e-6, "unitCostChangePct");
});

test("fixture 3: 4 GBP 180 items to 5.09 GBP 140 items decomposes higher price and smaller count", () => {
  const before = makeEntry({ id: "f3-a", purchased_on: "2026-01-01", price: 4, quantity: 180, unit: "ct", currency: "GBP" });
  const after = makeEntry({ id: "f3-b", purchased_on: "2026-04-01", price: 5.09, quantity: 140, unit: "ct", currency: "GBP" });
  const res = comparePurchaseEntries(before, after);
  assert.equal(res.status, "ready");
  assert.equal(res.dimension, "ct");
  assert.equal(res.per, 1);
  assertApprox(res.quantityChangePct, -22.222222, 1e-6, "quantityChangePct");
  assertApprox(res.shelfPriceChangePct, 27.25, 1e-9, "shelfPriceChangePct");
  assertApprox(res.unitCostChangePct, 63.607143, 1e-6, "unitCostChangePct");
});

test("fixture 4: 4.99 USD 10 oz to 4.99 USD 8.5 oz decomposes ounce reduction without rounding drift", () => {
  const before = makeEntry({ id: "f4-a", purchased_on: "2026-01-01", price: 4.99, quantity: 10, unit: "oz", currency: "USD" });
  const after = makeEntry({ id: "f4-b", purchased_on: "2026-02-15", price: 4.99, quantity: 8.5, unit: "oz", currency: "USD" });
  const res = comparePurchaseEntries(before, after);
  assert.equal(res.status, "ready");
  assert.equal(res.dimension, "g");
  assertApprox(res.quantityChangePct, -15, 1e-9, "quantityChangePct");
  assertApprox(res.shelfPriceChangePct, 0, 1e-9, "shelfPriceChangePct");
  assertApprox(res.unitCostChangePct, 17.647059, 1e-6, "unitCostChangePct");
});

test("fixture 5a: mixed compatible units, changing multipacks, unchanged contents, and larger contents", () => {
  // Mixed compatible mass units: 1 kg (1000 g) at 5.00 USD -> 850 g at 5.00 USD
  // quantity: -15%, price: 0%, unit cost: (1000/850 - 1)*100 = +17.647059%
  const mixed = comparePurchaseEntries(
    makeEntry({ id: "m1", purchased_on: "2026-01-01", price: 5, quantity: 1, unit: "kg", currency: "USD" }),
    makeEntry({ id: "m2", purchased_on: "2026-02-01", price: 5, quantity: 850, unit: "g", currency: "USD" }),
  );
  assert.equal(mixed.status, "ready");
  assertApprox(mixed.quantityChangePct, -15, 1e-9, "mixed quantity");
  assertApprox(mixed.shelfPriceChangePct, 0, 1e-9, "mixed price");
  assertApprox(mixed.unitCostChangePct, 17.647059, 1e-6, "mixed unit cost");
  assert.equal(mixed.before.unit, "kg");
  assert.equal(mixed.after.unit, "g");

  // Changing multipack: 4 x 250 g (1000 g) at 8.00 USD -> 3 x 250 g (750 g) at 7.50 USD
  // quantity: -25%, price: -6.25%, unit cost: ((7.5/750)/(8/1000) - 1)*100 = +25%
  const multipack = comparePurchaseEntries(
    makeEntry({ id: "p1", purchased_on: "2026-01-01", price: 8, quantity: 250, packs: 4, unit: "g", currency: "USD" }),
    makeEntry({ id: "p2", purchased_on: "2026-02-01", price: 7.5, quantity: 250, packs: 3, unit: "g", currency: "USD" }),
  );
  assert.equal(multipack.status, "ready");
  assertApprox(multipack.quantityChangePct, -25, 1e-9, "multipack quantity");
  assertApprox(multipack.shelfPriceChangePct, -6.25, 1e-9, "multipack price");
  assertApprox(multipack.unitCostChangePct, 25, 1e-9, "multipack unit cost");

  // Unchanged contents with price increase: 500 ml at 2.00 -> 500 ml at 2.50 (+25% price, 0% qty, +25% unit)
  const unchanged = comparePurchaseEntries(
    makeEntry({ id: "u1", purchased_on: "2026-01-01", price: 2, quantity: 500, unit: "ml", currency: "EUR" }),
    makeEntry({ id: "u2", purchased_on: "2026-02-01", price: 2.5, quantity: 500, unit: "ml", currency: "EUR" }),
  );
  assert.equal(unchanged.status, "ready");
  assertApprox(unchanged.quantityChangePct, 0, 1e-9, "unchanged quantity");
  assertApprox(unchanged.shelfPriceChangePct, 25, 1e-9, "unchanged price");
  assertApprox(unchanged.unitCostChangePct, 25, 1e-9, "unchanged unit cost");

  // Larger contents at same price: 200 g at 4.00 -> 250 g at 4.00 (+25% qty, 0% price, -20% unit)
  const larger = comparePurchaseEntries(
    makeEntry({ id: "l1", purchased_on: "2026-01-01", price: 4, quantity: 200, unit: "g", currency: "USD" }),
    makeEntry({ id: "l2", purchased_on: "2026-02-01", price: 4, quantity: 250, unit: "g", currency: "USD" }),
  );
  assert.equal(larger.status, "ready");
  assertApprox(larger.quantityChangePct, 25, 1e-9, "larger quantity");
  assertApprox(larger.shelfPriceChangePct, 0, 1e-9, "larger price");
  assertApprox(larger.unitCostChangePct, -20, 1e-9, "larger unit cost");
});

test("fixture 5b: incompatible units, distinct count dimensions, currency, identity, order, and invalid inputs", () => {
  const base = makeEntry({ id: "b1", purchased_on: "2026-01-01", price: 3, quantity: 100, unit: "g", currency: "USD" });

  // Incompatible dimensions: g vs ml, ct vs sheet, sheet vs roll, ct vs roll
  assert.equal(
    comparePurchaseEntries(base, makeEntry({ id: "b2", purchased_on: "2026-02-01", unit: "ml", currency: "USD" })).reason,
    "different_dimension",
  );
  assert.equal(
    comparePurchaseEntries(
      makeEntry({ id: "c1", purchased_on: "2026-01-01", quantity: 10, unit: "ct", currency: "USD" }),
      makeEntry({ id: "c2", purchased_on: "2026-02-01", quantity: 10, unit: "sheet", currency: "USD" }),
    ).reason,
    "different_dimension",
  );
  assert.equal(
    comparePurchaseEntries(
      makeEntry({ id: "s1", purchased_on: "2026-01-01", quantity: 10, unit: "sheet", currency: "USD" }),
      makeEntry({ id: "s2", purchased_on: "2026-02-01", quantity: 10, unit: "roll", currency: "USD" }),
    ).reason,
    "different_dimension",
  );
  assert.equal(
    comparePurchaseEntries(
      makeEntry({ id: "r1", purchased_on: "2026-01-01", quantity: 10, unit: "ct", currency: "USD" }),
      makeEntry({ id: "r2", purchased_on: "2026-02-01", quantity: 10, unit: "roll", currency: "USD" }),
    ).reason,
    "different_dimension",
  );

  // Different currency
  assert.equal(
    comparePurchaseEntries(base, makeEntry({ id: "cur2", purchased_on: "2026-02-01", currency: "GBP" })).reason,
    "different_currency",
  );

  // Missing identity (empty barcode or empty store)
  assert.equal(
    comparePurchaseEntries(
      makeEntry({ id: "mi1", barcode: "", purchased_on: "2026-01-01", currency: "USD" }),
      makeEntry({ id: "mi2", barcode: "", purchased_on: "2026-02-01", currency: "USD" }),
    ).reason,
    "missing_identity",
  );
  assert.equal(
    comparePurchaseEntries(
      makeEntry({ id: "ms1", store: "   ", purchased_on: "2026-01-01", currency: "USD" }),
      makeEntry({ id: "ms2", store: "Corner Grocer", purchased_on: "2026-02-01", currency: "USD" }),
    ).reason,
    "missing_identity",
  );

  // Leading-zero barcode distinction ("00123" !== "123") and different stores
  assert.equal(
    comparePurchaseEntries(
      makeEntry({ id: "lz1", barcode: "00123", purchased_on: "2026-01-01", currency: "USD" }),
      makeEntry({ id: "lz2", barcode: "123", purchased_on: "2026-02-01", currency: "USD" }),
    ).reason,
    "different_identity",
  );
  assert.equal(
    comparePurchaseEntries(
      makeEntry({ id: "st1", store: "Store Alpha", purchased_on: "2026-01-01", currency: "USD" }),
      makeEntry({ id: "st2", store: "Store Beta", purchased_on: "2026-02-01", currency: "USD" }),
    ).reason,
    "different_identity",
  );

  // Same-day conflict and chronological reversal
  assert.equal(
    comparePurchaseEntries(
      base,
      makeEntry({ id: "sd2", purchased_on: "2026-01-01", price: 3.5, currency: "USD" }),
    ).reason,
    "same_day_conflict",
  );
  assert.equal(
    comparePurchaseEntries(
      makeEntry({ id: "rev1", purchased_on: "2026-03-01", currency: "USD" }),
      makeEntry({ id: "rev2", purchased_on: "2026-02-01", currency: "USD" }),
    ).reason,
    "chronological_reversal",
  );

  // Nonfinite, zero, negative, and invalid inputs
  for (const badPatch of [
    { price: 0 },
    { price: -1 },
    { price: Number.NaN },
    { price: Number.POSITIVE_INFINITY },
    { quantity: 0 },
    { quantity: Number.NaN },
    { packs: 0 },
    { packs: 1.5 },
    { unit: "ct", quantity: 1.5 },
    { purchased_on: "2026-02-30" },
    { source: "verified" },
  ]) {
    assert.equal(
      comparePurchaseEntries(base, makeEntry({ id: "bad", purchased_on: "2026-02-01", currency: "USD", ...badPatch })).reason,
      "invalid_input",
    );
  }
});

test("automatic grouping enforces strict identity, preserves leading zeros, and exposes same-day conflicts", () => {
  const entries = [
    // Valid comparable group with leading zero barcode and mixed mass units (kg + g)
    makeEntry({ id: "g1-1", name: "Oats Original", barcode: "00123", store: "Market A", purchased_on: "2026-01-01", price: 4, quantity: 1, unit: "kg", currency: "USD" }),
    makeEntry({ id: "g1-2", name: "Oats New Pack", barcode: "00123", store: "market a", purchased_on: "2026-02-01", price: 4, quantity: 900, unit: "g", currency: "USD" }),
    // Same-day conflicting pair on 2026-02-10 inside the same group: must be retained, NOT chosen as default endpoint
    makeEntry({ id: "g1-c1", name: "Oats New Pack", barcode: "00123", store: "Market A", purchased_on: "2026-02-10", price: 4.2, quantity: 900, unit: "g", currency: "USD" }),
    makeEntry({ id: "g1-c2", name: "Oats New Pack", barcode: "00123", store: "Market A", purchased_on: "2026-02-10", price: 3.9, quantity: 850, unit: "g", currency: "USD" }),
    // Same numeric digits without leading zeros: must NOT join "00123"
    makeEntry({ id: "g2-1", name: "Oats Original", barcode: "123", store: "Market A", purchased_on: "2026-01-01", price: 4, quantity: 1, unit: "kg", currency: "USD" }),
    // Incompatible dimension for barcode "00123" at same store and currency: must stay separate
    makeEntry({ id: "g3-1", name: "Oats Drink", barcode: "00123", store: "Market A", purchased_on: "2026-01-01", price: 3, quantity: 1, unit: "l", currency: "USD" }),
    // Same name, no barcode: must NOT auto-group
    makeEntry({ id: "nobc-1", name: "Oats Original", barcode: "", store: "Market A", purchased_on: "2026-01-01", price: 4, quantity: 1, unit: "kg", currency: "USD" }),
    makeEntry({ id: "nobc-2", name: "Oats Original", barcode: "", store: "Market A", purchased_on: "2026-02-01", price: 4.5, quantity: 900, unit: "g", currency: "USD" }),
    // No store: must NOT auto-group
    makeEntry({ id: "nostore-1", name: "Oats Original", barcode: "00123", store: "", purchased_on: "2026-01-05", price: 4, quantity: 1, unit: "kg", currency: "USD" }),
    // Same-day conflict ONLY group: must not invent a chronological change
    makeEntry({ id: "sd-only-1", name: "Paper Towels", barcode: "999001", store: "Market B", purchased_on: "2026-03-01", price: 6, quantity: 6, unit: "roll", currency: "USD" }),
    makeEntry({ id: "sd-only-2", name: "Paper Towels", barcode: "999001", store: "Market B", purchased_on: "2026-03-01", price: 6, quantity: 4, unit: "roll", currency: "USD" }),
  ];

  // Verify v1 storage schema accepts all fixture entries unchanged.
  const v1Book = parsePriceBook(JSON.stringify({ schema_version: 1, entries }), "2026-12-05");
  assert.equal(v1Book.entries.length, entries.length);

  const summary = buildPersonalPurchaseHistory(v1Book.entries);
  assert.equal(summary.source, "user");
  assert.equal(summary.missingIdentityEntries.length, 3);
  assert.equal(summary.invalidEntries.length, 0);
  assert.equal(summary.conflictingDayCount, 2);
  assert.deepEqual(summary.incompatibleDimensionBarcodes, ["00123"]);
  assert.equal(summary.readyGroups.length, 1);

  const ready = summary.readyGroups[0];
  assert.equal(ready.barcode, "00123");
  assert.equal(ready.dimension, "g");
  assert.equal(ready.defaultBeforeId, "g1-1");
  assert.equal(ready.defaultAfterId, "g1-2");
  assert.equal(ready.conflictingDates.length, 1);
  assert.equal(ready.conflictingDates[0].date, "2026-02-10");
  assert.equal(ready.conflictingDates[0].entries.length, 2);
  assert.equal(ready.entries.length, 4);
  assertApprox(ready.defaultComparison.quantityChangePct, -10, 1e-9);
  assertApprox(ready.defaultComparison.unitCostChangePct, 11.111111, 1e-6);

  const sdOnly = summary.groups.find((g) => g.barcode === "999001");
  assert.equal(sdOnly?.status, "same_day_conflict");
  assert.equal(sdOnly?.defaultComparison, null);
  assert.equal(sdOnly?.entries.length, 2);

  const leadingZeroSeparate = summary.groups.find((g) => g.barcode === "123");
  assert.equal(leadingZeroSeparate?.status, "insufficient_history");
  assert.equal(leadingZeroSeparate?.entries.length, 1);
});
