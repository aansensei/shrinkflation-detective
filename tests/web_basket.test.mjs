import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import {
  analyzeConstantQuantityBasket,
  extractGroupKeyForTest,
  parseBasketConfig,
  suggestBasketConfig,
} from "../apps/web/src/lib/basket.ts";
import { parsePriceBook } from "../apps/web/src/lib/shopping.ts";

const makeEntry = (patch = {}) => ({
  id: "b-1",
  source: "user",
  name: "Fixture Staple",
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

test("suggested one-offer weights retain default provenance through save and reload", () => {
  const entries = [makeEntry(), makeEntry({ id: "b-2", purchased_on: "2026-02-10", quantity: 180 })];
  const suggested = suggestBasketConfig(entries);
  const restored = parseBasketConfig(JSON.stringify(suggested));
  const analysis = analyzeConstantQuantityBasket(entries, restored);
  assert.equal(analysis.status, "ready");
  assert.equal(analysis.usesDefaultUnitWeights, true);
  assert.equal(analysis.matchedItems[0].weightSource, "default_one_offer");
  restored.weights[restored.selectedGroupKeys[0]] = 2;
  const explicit = analyzeConstantQuantityBasket(entries, parseBasketConfig(JSON.stringify(restored)));
  assert.equal(explicit.usesDefaultUnitWeights, false);
  assert.equal(explicit.matchedItems[0].weightSource, "user");
  assert.equal(explicit.matchedItems[0].referenceOffers, 2);
  restored.weights[restored.selectedGroupKeys[0]] = 0;
  const invalid = analyzeConstantQuantityBasket(entries, parseBasketConfig(JSON.stringify(restored)));
  assert.equal(invalid.status, "not_ready");
  assert.equal(invalid.excludedItems[0].reason, "invalid_weight");
});

function assertApprox(actual, expected, tolerance = 1e-6, label = "") {
  assert.ok(
    Number.isFinite(actual) && Math.abs(actual - expected) <= tolerance,
    `${label}: expected ${expected} (+/- ${tolerance}), got ${actual}`,
  );
}

test("golden criterion 1: 200 g to 180 g at same price gives 0% price, -10% contents, +11.1111% unit cost", () => {
  const e0 = makeEntry({ id: "c1-0", purchased_on: "2026-01-10", price: 1.0, quantity: 200, unit: "g", currency: "GBP" });
  const e1 = makeEntry({ id: "c1-1", purchased_on: "2026-02-10", price: 1.0, quantity: 180, unit: "g", currency: "GBP" });
  const key = extractGroupKeyForTest(e0);
  const res = analyzeConstantQuantityBasket([e0, e1], {
    schema_version: 1,
    currency: "GBP",
    period0: { start: "2026-01-01", end: "2026-01-31" },
    period1: { start: "2026-02-01", end: "2026-02-28" },
    maxGapDays: null,
    selectedGroupKeys: [key],
    weights: { [key]: 1 },
  });
  assert.equal(res.status, "ready");
  assertApprox(res.baseTotal0, 1.0, 1e-9);
  assertApprox(res.sameContentsTotal1, 10 / 9, 1e-9);
  assertApprox(res.totalPriceContribution, 0, 1e-9);
  assertApprox(res.totalSizeContribution, 1 / 9, 1e-9);
  const item = res.matchedItems[0];
  assertApprox(item.shelfPriceChangePct, 0, 1e-9);
  assertApprox(item.quantityChangePct, -10, 1e-9);
  assertApprox(item.unitCostChangePct, 11.1111111111, 1e-6);
});

test("golden criterion 2: 400 g at 2.50 to 300 g at 2.20, 1 offer -> B0=2.50, B1=2.933333..., price=-0.35, size=0.783333...", () => {
  const e0 = makeEntry({ id: "c2-0", purchased_on: "2026-01-10", price: 2.5, quantity: 400, unit: "g", currency: "GBP" });
  const e1 = makeEntry({ id: "c2-1", purchased_on: "2026-02-10", price: 2.2, quantity: 300, unit: "g", currency: "GBP" });
  const key = extractGroupKeyForTest(e0);
  const res = analyzeConstantQuantityBasket([e0, e1], {
    schema_version: 1,
    currency: "GBP",
    period0: { start: "2026-01-01", end: "2026-01-31" },
    period1: { start: "2026-02-01", end: "2026-02-28" },
    maxGapDays: null,
    selectedGroupKeys: [key],
    weights: { [key]: 1 },
  });
  assert.equal(res.status, "ready");
  assertApprox(res.baseTotal0, 2.5, 1e-9, "B0");
  assertApprox(res.sameContentsTotal1, 8.8 / 3, 1e-9, "B1");
  assertApprox(res.totalPriceContribution, -0.35, 1e-9, "priceContribution");
  assertApprox(res.totalSizeContribution, 4.7 / 6, 1e-9, "sizeContribution");
  assertApprox(
    res.totalPriceContribution + res.totalSizeContribution,
    res.sameContentsTotal1 - res.baseTotal0,
    1e-12,
    "exact additive Shapley identity",
  );
  assertApprox(res.percentageChange, (res.sameContentsTotal1 / res.baseTotal0 - 1) * 100, 1e-9);
});

test("golden criterion 3: oz, explicit US fl_oz, mixed compatible units, multipacks, and negative contributions", () => {
  // Item A: mass oz -> g with multipack (2 x 10 oz = 20 oz = 566.9904625 g at 8.00 -> 1 x 500 g at 7.50)
  // Plus Item B: US fl_oz -> ml (32 fl_oz -> 1000 ml upsize at lower price: negative size + negative price contributions)
  const a0 = makeEntry({ id: "a0", name: "Oats", barcode: "001", purchased_on: "2026-01-05", price: 8.0, quantity: 10, unit: "oz", packs: 2, currency: "USD" });
  const a1 = makeEntry({ id: "a1", name: "Oats", barcode: "001", purchased_on: "2026-02-05", price: 7.5, quantity: 500, unit: "g", packs: 1, currency: "USD" });
  const b0 = makeEntry({ id: "b0", name: "Broth", barcode: "002", purchased_on: "2026-01-05", price: 4.0, quantity: 32, unit: "fl_oz", packs: 1, currency: "USD" });
  const b1 = makeEntry({ id: "b1", name: "Broth", barcode: "002", purchased_on: "2026-02-05", price: 3.6, quantity: 1, unit: "l", packs: 1, currency: "USD" });

  const keyA = extractGroupKeyForTest(a0);
  const keyB = extractGroupKeyForTest(b0);

  const res = analyzeConstantQuantityBasket([a0, a1, b0, b1], {
    schema_version: 1,
    currency: "USD",
    period0: { start: "2026-01-01", end: "2026-01-31" },
    period1: { start: "2026-02-01", end: "2026-02-28" },
    maxGapDays: null,
    selectedGroupKeys: [keyA, keyB],
    weights: { [keyA]: 2, [keyB]: 3 },
  });
  assert.equal(res.status, "ready");
  assertApprox(res.baseTotal0, 2 * 8.0 + 3 * 4.0, 1e-9);
  assertApprox(res.totalPriceContribution + res.totalSizeContribution, res.absoluteChange, 1e-12);

  const itemA = res.matchedItems.find((i) => i.barcode === "001");
  const itemB = res.matchedItems.find((i) => i.barcode === "002");
  assertApprox(itemA.totalNormalized0, 20 * 28.349523125, 1e-9);
  assertApprox(itemA.totalNormalized1, 500, 1e-9);
  assertApprox(itemB.totalNormalized0, 32 * 29.5735295625, 1e-9);
  assertApprox(itemB.totalNormalized1, 1000, 1e-9);
  assert.ok(itemB.sizeContribution < 0, "Upsizing from 32 US fl oz (~946.35 ml) to 1 L must produce negative size contribution");
  assert.ok(itemB.priceContribution < 0, "Lower price must produce negative price contribution");
  assert.equal(res.usesDefaultUnitWeights, false);
});

test("golden criterion 4: missing periods, same-day conflicts, currencies, incompatible dimensions, staleness, and coverage", () => {
  // Matched item (USD): 10.00 in P0 -> 12.00 in P1
  const m0 = makeEntry({ id: "m0", name: "Coffee", barcode: "100", purchased_on: "2026-01-10", price: 10, quantity: 250, unit: "g", currency: "USD" });
  const m1 = makeEntry({ id: "m1", name: "Coffee", barcode: "100", purchased_on: "2026-03-10", price: 12, quantity: 250, unit: "g", currency: "USD" });
  // Missing Period 1 item (USD): 5.00 in P0, nothing in P1 -> contributes to known P0 expenditure
  const p0Only = makeEntry({ id: "p0o", name: "Tea", barcode: "200", purchased_on: "2026-01-12", price: 5, quantity: 100, unit: "g", currency: "USD" });
  // Same-day conflict in P1 (USD): 4.00 in P0, conflicting entries on 2026-03-15
  const c0 = makeEntry({ id: "c0", name: "Juice", barcode: "300", purchased_on: "2026-01-15", price: 4, quantity: 1, unit: "l", currency: "USD" });
  const c1a = makeEntry({ id: "c1a", name: "Juice", barcode: "300", purchased_on: "2026-03-15", price: 4.5, quantity: 1, unit: "l", currency: "USD" });
  const c1b = makeEntry({ id: "c1b", name: "Juice", barcode: "300", purchased_on: "2026-03-15", price: 4.2, quantity: 1, unit: "l", currency: "USD" });
  // Incompatible dimension across periods: barcode 400 in g in P0 and ml in P1
  const d0 = makeEntry({ id: "d0", name: "Mix", barcode: "400", purchased_on: "2026-01-10", price: 6, quantity: 500, unit: "g", currency: "USD" });
  const d1 = makeEntry({ id: "d1", name: "Mix", barcode: "400", purchased_on: "2026-03-10", price: 6, quantity: 500, unit: "ml", currency: "USD" });
  // Different currency (EUR)
  const eur0 = makeEntry({ id: "e0", name: "Butter", barcode: "500", purchased_on: "2026-01-10", price: 3, quantity: 250, unit: "g", currency: "EUR" });
  const eur1 = makeEntry({ id: "e1", name: "Butter", barcode: "500", purchased_on: "2026-03-10", price: 3.5, quantity: 250, unit: "g", currency: "EUR" });
  // Missing identity
  const noStore = makeEntry({ id: "ns", name: "Bread", barcode: "600", store: "", purchased_on: "2026-01-10", price: 3, quantity: 400, unit: "g", currency: "USD" });

  const entries = [m0, m1, p0Only, c0, c1a, c1b, d0, d1, eur0, eur1, noStore];
  // Verify sd-price-book-v1 compatibility remains completely intact.
  const v1Book = parsePriceBook(JSON.stringify({ schema_version: 1, entries }), "2026-12-06");
  assert.equal(v1Book.entries.length, entries.length);

  const keyM = extractGroupKeyForTest(m0);
  const keyP0Only = extractGroupKeyForTest(p0Only);
  const keyC = extractGroupKeyForTest(c0);
  const keyD = extractGroupKeyForTest(d0);

  const res = analyzeConstantQuantityBasket(v1Book.entries, {
    schema_version: 1,
    currency: "USD",
    period0: { start: "2026-01-01", end: "2026-01-31" },
    period1: { start: "2026-03-01", end: "2026-03-31" },
    maxGapDays: 90,
    selectedGroupKeys: [keyM, keyP0Only, keyC, keyD],
    weights: {}, // explicit empty -> default 1 offer labeled
  });

  assert.equal(res.status, "ready");
  assert.equal(res.usesDefaultUnitWeights, true);
  assert.equal(res.matchedItems.length, 1);
  assert.equal(res.coverage.matchedGroupCount, 1);
  assert.equal(res.coverage.selectedGroupCount, 4);
  assert.equal(res.coverage.isPartialSubset, true);
  // Known Period 0 expenditure across selected USD groups = 10 + 5 + 4 + 6 = 25; matched = 10 -> 40% coverage
  assertApprox(res.coverage.matchedPeriod0Expenditure, 10, 1e-9);
  assertApprox(res.coverage.knownSelectedPeriod0Expenditure, 25, 1e-9);
  assertApprox(res.coverage.expenditureCoveragePct, 40, 1e-9);

  const reasons = new Map(res.excludedItems.map((x) => [x.barcode, x.reason]));
  assert.equal(reasons.get("200"), "missing_period_1");
  assert.equal(reasons.get("300"), "same_day_conflict");
  assert.equal(reasons.get("400"), "incompatible_dimension");
  assert.equal(reasons.get("500"), "different_currency");
  assert.equal(reasons.get("600"), "missing_identity");

  // Tightening maxGapDays to 30 rejects the 59-day gap on Coffee -> no_matched_items
  const staleRes = analyzeConstantQuantityBasket(v1Book.entries, {
    schema_version: 1,
    currency: "USD",
    period0: { start: "2026-01-01", end: "2026-01-31" },
    period1: { start: "2026-03-01", end: "2026-03-31" },
    maxGapDays: 30,
    selectedGroupKeys: [keyM],
    weights: { [keyM]: 1 },
  });
  assert.equal(staleRes.status, "not_ready");
  assert.equal(staleRes.reason, "no_matched_items");
  assert.equal(staleRes.excludedItems.find((x) => x.barcode === "100")?.reason, "stale_observation");

  // Overlapping periods rejected explicitly
  const overlapRes = analyzeConstantQuantityBasket(v1Book.entries, {
    schema_version: 1,
    currency: "USD",
    period0: { start: "2026-01-01", end: "2026-02-15" },
    period1: { start: "2026-02-01", end: "2026-03-31" },
    maxGapDays: null,
    selectedGroupKeys: [keyM],
    weights: { [keyM]: 1 },
  });
  assert.equal(overlapRes.status, "not_ready");
  assert.equal(overlapRes.reason, "invalid_periods");

  // Config serialization & parsing round-trip
  const suggested = suggestBasketConfig(v1Book.entries);
  const roundTripped = parseBasketConfig(JSON.stringify(suggested));
  assert.deepEqual(roundTripped, suggested);
});

test("EN and VI dictionary parity, prose rules, and zero stale Wall of Shame strings", () => {
  const en = JSON.parse(readFileSync(resolve("apps/web/src/i18n/en.json"), "utf8"));
  const vi = JSON.parse(readFileSync(resolve("apps/web/src/i18n/vi.json"), "utf8"));

  assert.deepEqual(Object.keys(en).sort(), Object.keys(vi).sort());

  for (const [lang, dict] of [["en", en], ["vi", vi]]) {
    for (const [key, value] of Object.entries(dict)) {
      assert.equal(typeof value, "string", `${lang}:${key}`);
      assert.ok(value.trim().length > 0, `${lang}:${key} empty`);
      assert.equal(/[\u2013\u2014]/.test(value), false, `${lang}:${key} has em/en dash`);
      assert.equal(/\s-\s/.test(value), false, `${lang}:${key} has spaced hyphen`);
      assert.equal(value.includes("Wall of Shame"), false, `${lang}:${key} still says Wall of Shame`);
    }
  }
  assert.match(vi["basket.title"], /[\u00C0-\u1EF9]/);
  assert.match(vi["matchingLab.title"], /[\u00C0-\u1EF9]/);
  assert.match(vi["real.overviewIntro"], /mình/i);
});
