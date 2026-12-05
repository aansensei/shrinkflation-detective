import test from "node:test";
import assert from "node:assert/strict";
import { isHistoryCatalog, compareHistoryPoints, annualSpendingChange, detectiveCases,
  clampDetectiveLoupe } from "../apps/web/src/lib/priceHistory.ts";

const point = (id, observed_at, price, unit_price = null) => ({ id, observed_at, price,
  unit_price, available_at: "2026-12-05T00:00:00Z", discounted: null, snapshot_sha256: "a".repeat(64) });
const series = { id: "history-001", name: "Northvale Oats", brand: "Northvale", barcode: "00123",
  location_id: 20, store: "Pinecrest Market", city: "Madison", country: "US", currency: "USD",
  price_basis: "package", base_unit: null, observed_days: 2, conflicting_days: 1,
  previous_price: "4", latest_price: "5", price_change_pct: "25", unit_price_change_pct: null,
  gap_days: 30, shrinkflation_status: "not_ready", forecast_status: "not_ready",
  points: [point(1, "2026-11-01", "4"), point(2, "2026-12-01", "5")] };
const catalog = { schema_version: 1, is_sample: false, license: "ODbL-1.0",
  generated_at: "2026-12-05T00:00:00Z", source_observations: 10, eligible_observations: 8,
  history: { schema_version: 1, eligible_series: 1, conflicting_days: 1, total_limit: 200,
    per_country_limit: 20, per_series_limit: 60, series: [series] },
  readiness: { status: "not_ready", decision: "NO GO", reasons: ["historical_revision_availability_unverified"],
    series: 1, unambiguous_series_dates: 2, conflicting_series_dates: 1,
    complete_normalized_windows: 0, series_with_130_day_run: 0, snapshot_availability_days: 1 } };

test("accepts only real typed history with ordered distinct observed dates", () => {
  assert.equal(isHistoryCatalog(catalog), true);
  for (const value of [null, { ...catalog, is_sample: true },
    { ...catalog, history: undefined },
    { ...catalog, history: { ...catalog.history, series: [{ ...series, points: [...series.points].reverse() }] } },
    { ...catalog, history: { ...catalog.history, series: [{ ...series, currency: "usd" }] } },
    { ...catalog, history: { ...catalog.history, series: [{ ...series, price_change_pct: "99" }] } },
    { ...catalog, history: { ...catalog.history, series: [{ ...series, points: [point(1, "2026-02-30", "4"), point(2, "2026-12-01", "5")] }] } },
  ]) assert.equal(isHistoryCatalog(value), false);
});

test("compares actual selected observations and preserves unavailable unit prices", () => {
  const result = compareHistoryPoints(series, 1, 2);
  assert.equal(result.status, "ready");
  assert.equal(result.priceChangePct, 25);
  assert.equal(result.unitPriceChangePct, null);
  assert.equal(result.gapDays, 30);
  assert.equal(result.old.id, 1);
  assert.equal(compareHistoryPoints(series, 2, 1).status, "not_ready");
  assert.equal(compareHistoryPoints(series, 1, 999).status, "not_ready");
  assert.equal(compareHistoryPoints(series, 1, 1).status, "not_ready");
});

test("explicit per-kilogram observations support normalized arithmetic", () => {
  const normalized = { ...series, price_basis: "kg", base_unit: "g",
    latest_price: "3", price_change_pct: "-25", unit_price_change_pct: "-25",
    points: [point(1, "2026-11-01", "4", "0.004"), point(2, "2026-12-01", "3", "0.003")] };
  assert.equal(isHistoryCatalog({ ...catalog, history: { ...catalog.history, series: [normalized] } }), true);
  assert.equal(compareHistoryPoints(normalized, 1, 2).unitPriceChangePct, -25);
});

test("annual cost is an explicit purchase-frequency scenario, including reductions", () => {
  assert.equal(annualSpendingChange(4, 5, 2), 104);
  assert.equal(annualSpendingChange(5, 4, 1), -52);
  assert.equal(annualSpendingChange(4, 5, 0), 0);
  for (const args of [[0, 5, 1], [4, 5, -1], [4, 5, Infinity], [4, NaN, 1]]) {
    assert.equal(annualSpendingChange(...args), null);
  }
});

test("detective shelf retains real identities and selects distinct products with actual photos", () => {
  const photo = "https://images.openfoodfacts.org/images/products/00123/front.400.jpg";
  const rows = [series, { ...series, id: "another-store", location_id: 21 },
    ...Array.from({ length: 8 }, (_, index) => ({ ...series, id: `case-${index}`,
      barcode: `000${index}`, image_url: photo }))];
  const result = detectiveCases(rows);
  assert.equal(result.length, 6);
  assert.equal(new Set(result.map((entry) => entry.series.barcode)).size, 6);
  assert.ok(result.every((entry) => rows.includes(entry.series)));
  assert.ok(result.every((entry) => entry.series.image_url === photo));
  assert.ok(result.every((entry) => entry.comparison.priceChangePct === 25));
  assert.equal(detectiveCases([series, rows[1]]).length, 1);
  assert.deepEqual(detectiveCases([]), []);
});

test("loupe stays within a resized mobile or desktop evidence board", () => {
  assert.deepEqual(clampDetectiveLoupe(-100, 1000, 320, 600, 120), { x: 60, y: 540 });
  assert.deepEqual(clampDetectiveLoupe(500, 200, 1000, 500, 180), { x: 500, y: 200 });
  assert.deepEqual(clampDetectiveLoupe(20, 50, 80, 60, 120), { x: 40, y: 30 });
});
