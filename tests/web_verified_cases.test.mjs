import test from "node:test";
import assert from "node:assert/strict";
import { VERIFIED_SHRINK_CASES, shrinkFinding } from "../apps/web/src/lib/verifiedShrinkCases.ts";

test("featured shrink cases have distinct source-reviewed identities and compatible quantities", () => {
  assert.equal(VERIFIED_SHRINK_CASES.length, 6);
  assert.equal(new Set(VERIFIED_SHRINK_CASES.map(c => c.id)).size, 6);
  assert.deepEqual(new Set(VERIFIED_SHRINK_CASES.map(c => c.unit)), new Set(["oz", "g", "ml", "count"]));
  for (const entry of VERIFIED_SHRINK_CASES) {
    assert.ok(entry.oldQuantity > entry.newQuantity && entry.newQuantity > 0);
    assert.ok(["www.which.co.uk", "economics.yale.edu"].includes(new URL(entry.source.url).hostname));
    assert.ok(entry.source.locator && entry.source.published);
    assert.ok(shrinkFinding(entry).quantityChangePct < 0);
  }
});

test("ounce loss and reported tea prices yield different quantity and unit-cost changes", () => {
  const doritos = shrinkFinding(VERIFIED_SHRINK_CASES.find(c => c.id === "doritos-2021"));
  assert.ok(Math.abs(doritos.quantityChangePct + 5.1282051282) < 1e-8);
  assert.equal(doritos.unitPriceChangePct, null);
  const tea = shrinkFinding(VERIFIED_SHRINK_CASES.find(c => c.id === "pgtips-2024"));
  assert.ok(Math.abs(tea.quantityChangePct + 22.2222222222) < 1e-8);
  assert.ok(Math.abs(tea.unitPriceChangePct - 63.6071428571) < 1e-8);
  for (const entry of VERIFIED_SHRINK_CASES.filter(c => !c.prices)) {
    assert.equal(shrinkFinding(entry).unitPriceChangePct, null);
  }
  assert.throws(() => shrinkFinding({ oldQuantity: 10, newQuantity: 11 }));
  assert.throws(() => shrinkFinding({ oldQuantity: 10, newQuantity: 0 }));
  assert.throws(() => shrinkFinding({ oldQuantity: Infinity, newQuantity: 5 }));
  assert.throws(() => shrinkFinding({ oldQuantity: 10, newQuantity: 5, prices: { old: 0, next: 1 } }));
});
