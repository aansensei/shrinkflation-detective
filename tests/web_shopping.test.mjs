import test from "node:test";
import assert from "node:assert/strict";
import { compareOffers, filterPrices, isRealCatalog, observationQuantity } from "../apps/web/src/lib/shopping.ts";

const offer = (price, quantity, unit = "g", packs = 1, currency = "VND") =>
  ({ price, quantity, unit, packs, currency });

test("compares actual user inputs per 100 g with savings relative to the dearer offer", () => {
  const result = compareOffers(offer(55000, 500), offer(50000, 400));
  assert.equal(result.status, "ready");
  assert.deepEqual(result.unitPrices, [11000, 12500]);
  assert.equal(result.cheaper, 0);
  assert.equal(result.savingPercent, 12);
});

test("multipacks and compatible physical units use the same basis", () => {
  assert.equal(compareOffers(offer(10, 250, "g", 4), offer(10, 1, "kg")).cheaper, null);
  assert.equal(compareOffers(offer(10, 16, "oz"), offer(10, 1, "lb")).cheaper, null);
  assert.equal(compareOffers(offer(10, 1, "l"), offer(10, 1000, "ml")).cheaper, null);
  assert.equal(compareOffers(offer(10, 1, "fl_oz"), offer(10, 29.5735295625, "ml")).cheaper, null);
});

test("imports only the observation's explicit basis without guessing package contents", () => {
  assert.deepEqual(observationQuantity({ price_basis: "package" }), { quantity: "", unit: "g" });
  assert.deepEqual(observationQuantity({ price_basis: "unknown" }), { quantity: "", unit: "g" });
  assert.deepEqual(observationQuantity({ price_basis: "kg" }), { quantity: "1000", unit: "g" });
  assert.deepEqual(observationQuantity({ price_basis: "l" }), { quantity: "1000", unit: "ml" });
  assert.deepEqual(observationQuantity({ price_basis: "unit" }), { quantity: "1", unit: "ct" });
});

test("currency, dimension and invalid quantity are rejected rather than guessed", () => {
  assert.equal(compareOffers(offer(10, 100), offer(10, 100, "ml")).reason, "different_dimension");
  assert.equal(compareOffers(offer(10, 100, "sheet"), offer(10, 12, "roll")).reason, "different_dimension");
  assert.equal(compareOffers(offer(10, 100), offer(10, 100, "g", 1, "USD")).reason, "different_currency");
  for (const entry of [offer(0, 100), offer(1, 0), offer(1, 2.5, "ct"), offer(1, 10, "g", 1.5)]) {
    assert.equal(compareOffers(entry, offer(1, 100)).reason, "invalid_input");
  }
});

test("real catalog filtering preserves dates, currencies and barcode zeros", () => {
  const row = { name: "Northvale Café", brand: "Northvale", barcode: "00123", country: "US",
    currency: "USD", observed_at: "2026-12-01" };
  const now = Date.parse("2026-12-04");
  assert.equal(filterPrices([row], "cafe", "US", "USD", 7, now).length, 1);
  assert.equal(filterPrices([row], "00123", "", "", 1, now).length, 0);
  assert.equal(filterPrices([row], "", "FR", "", 0, now).length, 0);
  assert.equal(filterPrices([row], "", "", "EUR", 0, now).length, 0);
  assert.equal(isRealCatalog({ is_sample: true }), false);
  assert.equal(isRealCatalog(null), false);
});

test("accepts the published contract and rejects cap, currency and price defects", () => {
  const row = { id: 1, name: "Northvale Oats", barcode: "00123", price: "2.50",
    country: "US", currency: "USD", observed_at: "2026-12-01", price_basis: "package" };
  const catalog = { schema_version: 1, is_sample: false, license: "ODbL-1.0",
    generated_at: "2026-12-04T00:00:00Z", source_observations: 3, eligible_observations: 2,
    total_limit: 1, per_country_limit: 1,
    countries: [{ code: "US", eligible: 2, published: 1 }], observations: [row] };
  assert.equal(isRealCatalog(catalog), true);
  assert.equal(isRealCatalog({ ...catalog, observations: [row, row] }), false);
  assert.equal(isRealCatalog({ ...catalog, observations: [{ ...row, currency: "usd" }] }), false);
  assert.equal(isRealCatalog({ ...catalog, observations: [{ ...row, price: "NaN" }] }), false);
  assert.equal(isRealCatalog({ ...catalog, countries: [{ code: "US", eligible: 0, published: 1 }] }), false);
});
