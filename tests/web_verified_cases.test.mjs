import test from "node:test";
import assert from "node:assert/strict";
import { VERIFIED_SHRINK_CASES, shrinkFinding, caseUnitPrices } from "../apps/web/src/lib/verifiedShrinkCases.ts";

test("all six featured cases require both source prices and quantities", () => {
  assert.equal(VERIFIED_SHRINK_CASES.length, 6);
  assert.equal(new Set(VERIFIED_SHRINK_CASES.map(c => c.id)).size, 6);
  for (const c of VERIFIED_SHRINK_CASES) {
    assert.ok(["www.which.co.uk", "www.iplc-europe.com"].includes(new URL(c.source.url).hostname));
    assert.ok(c.prices.old > 0 && c.prices.next > 0 && c.oldQuantity > c.newQuantity);
    assert.ok(c.source.published && c.source.locator);
  }
});

test("shelf price, quantity and unit-cost effects stay separate, including lower prices", () => {
  for (const [id, loss, priceChange, unitChange] of [
    ["doritos-2019", -10, 0, 100 / 9],
    ["pgtips-2024", -200 / 9, 27.25, 63.60714285714286],
    ["sunpat-2024", -25, -12, 17.33333333333334],
    ["mcvities-2019", -20, -100 / 11, 150 / 11],
    ["morrisons-2024", -6.25, 30, 38.66666666666667],
    ["ecover-2019", -5, 25 / 6, 9.64912280701755],
  ]) {
    const c = VERIFIED_SHRINK_CASES.find(c => c.id === id);
    const f = shrinkFinding(c);
    for (const [value, expected] of [[f.quantityChangePct, loss], [f.priceChangePct, priceChange], [f.unitPriceChangePct, unitChange]]) {
      assert.ok(Math.abs(value - expected) < 1e-8, `${id}: ${value} vs ${expected}`);
    }
    const units = caseUnitPrices(c);
    assert.equal(units.basis, c.unit === "count" ? 1 : 100);
    assert.ok(Math.abs((units.next / units.old - 1) * 100 - unitChange) < 1e-8);
  }
  const fixture = { oldQuantity: 10, newQuantity: 8.5, unit: "oz", prices: { old: 4.99, next: 4.99 } };
  assert.equal(caseUnitPrices(fixture).basis, 1);
  assert.ok(Math.abs(shrinkFinding(fixture).unitPriceChangePct - 17.6470588235294) < 1e-8);
  for (const bad of [ { oldQuantity: Infinity, newQuantity: 5 }, { oldQuantity: 10, newQuantity: 11 },
    { oldQuantity: 10, newQuantity: 5, prices: null },
    { oldQuantity: 10, newQuantity: 5, prices: { old: 0, next: 1 } } ]) {
    assert.throws(() => shrinkFinding(bad));
  }
});
