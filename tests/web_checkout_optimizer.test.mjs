import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import {
  EXACT_UNIT_FACTORS,
  addRational,
  cmpRational,
  demandFromPriceBookEntry,
  makeRational,
  mulRational,
  offerFromPriceBookEntry,
  offerFromPublicObservation,
  rationalToNumber,
  solveCheckoutPlan,
  solveCheckoutPlanAsync,
} from "../apps/web/src/lib/checkoutOptimizer.ts";
import { compareOffers, PRICE_BOOK_KEY, SHOPPING_UNITS } from "../apps/web/src/lib/shopping.ts";

function makePrng(seed) {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(1664525, state) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

function randInt(rng, min, max) {
  return min + Math.floor(rng() * (max - min + 1));
}

function approxEqual(actual, expected, tol = 1e-9, label = "") {
  assert.ok(
    Number.isFinite(actual) && Math.abs(actual - expected) <= tol,
    `${label}: expected ${expected} (+/- ${tol}), got ${actual}`,
  );
}

// Independent exhaustive brute-force oracle over unpruned offers using exact BigInt/Rational arithmetic.
function bruteForceOracle(request) {
  const scale = 10_000n;
  const demands = request.demands.map((d) => {
    const spec = EXACT_UNIT_FACTORS[d.targetUnit];
    const q = makeRational(BigInt(Math.round(Number(d.targetQuantity) * 1000)), 1000n);
    return {
      itemId: d.itemId,
      target: mulRational(q, spec.factor),
    };
  });
  const demandIdxById = new Map(demands.map((d, i) => [d.itemId, i]));

  const visitByStore = new Map();
  for (const [k, v] of Object.entries(request.constraints?.visitCostByStore ?? {})) {
    visitByStore.set(k.trim().toLowerCase(), BigInt(Math.round(Number(v) * Number(scale))));
  }

  const offers = request.offers.map((o) => {
    const spec = EXACT_UNIT_FACTORS[o.unit];
    const q = makeRational(BigInt(Math.round(Number(o.quantity) * 1000)), 1000n);
    const content = mulRational(mulRational(q, makeRational(BigInt(o.packs), 1n)), spec.factor);
    const itemIdx = demandIdxById.get(o.itemId);
    const need = demands[itemIdx].target;
    const ratio = makeRational(need.num * content.den, need.den * content.num);
    const ceilNeed = Number((ratio.num + ratio.den - 1n) / ratio.den);
    const cap = o.maxCount !== null && o.maxCount !== undefined ? Math.min(o.maxCount, ceilNeed) : ceilNeed;
    return {
      id: o.id,
      itemIdx,
      storeKey: o.store.trim().toLowerCase(),
      priceScaled: BigInt(Math.round(Number(o.price) * Number(scale))),
      content,
      cap,
    };
  });

  const canonicalIds = offers.map((o) => o.id).sort((a, b) => a.localeCompare(b));
  const canonIdx = new Map(canonicalIds.map((id, i) => [id, i]));
  const maxStores = request.constraints?.maxStores ?? null;

  let best = null;
  const counts = new Array(offers.length).fill(0);

  function better(cand, cur) {
    if (!cur) return true;
    if (cand.combined !== cur.combined) return cand.combined < cur.combined;
    if (cand.cash !== cur.cash) return cand.cash < cur.cash;
    if (cand.storeCount !== cur.storeCount) return cand.storeCount < cur.storeCount;
    const sCmp = cmpRational(cand.surplus, cur.surplus);
    if (sCmp !== 0) return sCmp < 0;
    for (let i = 0; i < cand.canonCounts.length; i += 1) {
      if (cand.canonCounts[i] !== cur.canonCounts[i]) {
        return cand.canonCounts[i] > cur.canonCounts[i];
      }
    }
    return false;
  }

  function search(idx) {
    if (idx === offers.length) {
      const acquired = demands.map(() => makeRational(0n, 1n));
      const stores = new Set();
      let cash = 0n;
      const canonCounts = new Array(canonicalIds.length).fill(0);

      for (let j = 0; j < offers.length; j += 1) {
        const c = counts[j];
        if (c === 0) continue;
        const off = offers[j];
        acquired[off.itemIdx] = addRational(
          acquired[off.itemIdx],
          mulRational(off.content, makeRational(BigInt(c), 1n)),
        );
        stores.add(off.storeKey);
        cash += BigInt(c) * off.priceScaled;
        canonCounts[canonIdx.get(off.id)] = c;
      }

      if (maxStores !== null && stores.size > maxStores) return;

      let surplus = makeRational(0n, 1n);
      for (let i = 0; i < demands.length; i += 1) {
        if (cmpRational(acquired[i], demands[i].target) < 0) return;
        const diff = addRational(
          acquired[i],
          makeRational(-demands[i].target.num, demands[i].target.den),
        );
        surplus = addRational(surplus, diff);
      }

      let visit = 0n;
      for (const sk of stores) {
        visit += visitByStore.get(sk) ?? 0n;
      }
      const cand = {
        combined: cash + visit,
        cash,
        visit,
        storeCount: stores.size,
        surplus,
        canonCounts,
      };
      if (better(cand, best)) best = cand;
      return;
    }

    for (let c = 0; c <= offers[idx].cap; c += 1) {
      counts[idx] = c;
      search(idx + 1);
    }
    counts[idx] = 0;
  }

  search(0);
  return { best, canonicalIds };
}

test("exact unit conversion factors match shopping.ts for all 10 units", () => {
  for (const unit of SHOPPING_UNITS) {
    const cmp = compareOffers(
      { price: 10, quantity: 1, packs: 1, unit, currency: "USD" },
      { price: 10, quantity: 1, packs: 1, unit, currency: "USD" },
    );
    assert.equal(cmp.status, "ready");
    const spec = EXACT_UNIT_FACTORS[unit];
    assert.equal(spec.dimension, cmp.dimension);
    const expectedFactor =
      unit === "kg" || unit === "l"
        ? 1000
        : unit === "oz"
          ? 28.349523125
          : unit === "lb"
            ? 453.59237
            : unit === "fl_oz"
              ? 29.5735295625
              : 1;
    approxEqual(rationalToNumber(spec.factor), expectedFactor, 1e-12, unit);
  }
  assert.notEqual(EXACT_UNIT_FACTORS.oz.dimension, EXACT_UNIT_FACTORS.fl_oz.dimension);
});

test("greedy counterexample: 10 needed with 6 @ 5 and 10 @ 9 yields 1x10 cost 9, not 2x6 cost 10", () => {
  const res = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-03-01",
    maxAgeDays: 30,
    demands: [
      { itemId: "soap", name: "Soap Bars", dimension: "ct", targetQuantity: 10, targetUnit: "ct" },
    ],
    offers: [
      {
        id: "pack-6",
        itemId: "soap",
        name: "6-pack Soap",
        store: "Store A",
        currency: "USD",
        price: 5,
        quantity: 6,
        unit: "ct",
        packs: 1,
        observedOn: "2026-02-28",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "pack-10",
        itemId: "soap",
        name: "10-pack Soap",
        store: "Store A",
        currency: "USD",
        price: 9,
        quantity: 10,
        unit: "ct",
        packs: 1,
        observedOn: "2026-02-28",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
    ],
  });

  assert.equal(res.status, "proven_optimum");
  assert.equal(res.solution.cashTotal, 9);
  assert.equal(res.solution.boughtOffers.length, 1);
  assert.equal(res.solution.boughtOffers[0].offerId, "pack-10");
  assert.equal(res.solution.boughtOffers[0].count, 1);
  assert.equal(res.solution.totalSurplusNormalized, 0);
  // 6-pack has lower unit price (5/6 = 0.8333 < 0.90) yet buying whole packs costs 10 > 9.
  assert.equal(res.comparison.lowerUnitPriceTraps.length, 1);
  assert.equal(res.comparison.lowerUnitPriceTraps[0].offerId, "pack-6");
  assert.equal(res.comparison.lowerUnitPriceTraps[0].offerWholePackageBill, 10);
});

test("400 g demand with 300 g @ 2.20 gives fractional B1 2.933333..., actual bill 4.40, 600 g bought, 200 g surplus", () => {
  const res = solveCheckoutPlan({
    schema_version: 1,
    currency: "GBP",
    referenceDate: "2026-02-15",
    maxAgeDays: 30,
    demands: [
      { itemId: "oats", name: "Oats", dimension: "g", targetQuantity: 400, targetUnit: "g" },
    ],
    offers: [
      {
        id: "oats-300",
        itemId: "oats",
        name: "Oats 300 g",
        store: "Corner Grocer",
        currency: "GBP",
        price: "2.20",
        quantity: 300,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-10",
        provenance: "user_price_book",
        comparability: { status: "exact_identity" },
      },
    ],
  });

  assert.equal(res.status, "proven_optimum");
  assert.equal(res.solution.cashTotal, 4.4);
  assert.equal(res.solution.items[0].acquiredNormalized, 600);
  assert.equal(res.solution.items[0].surplusNormalized, 200);
  assert.deepEqual(res.comparison.fractionalB1Rational, { num: "44", den: "15" });
  approxEqual(res.comparison.fractionalB1Cost, 44 / 15, 1e-12);
  approxEqual(res.comparison.discretenessGapOverFractional, 22 / 15, 1e-12);
  assert.equal(res.comparison.singleOfferBaseline.cashTotal, 4.4);

  // When a 400 g @ 3.20 option also exists, explain why lower unit price 300 g @ 2.20 still raises bill.
  const withAlternative = solveCheckoutPlan({
    schema_version: 1,
    currency: "GBP",
    referenceDate: "2026-02-15",
    maxAgeDays: 30,
    demands: [
      { itemId: "oats", name: "Oats", dimension: "g", targetQuantity: 400, targetUnit: "g" },
    ],
    offers: [
      {
        id: "oats-300",
        itemId: "oats",
        name: "Oats 300 g",
        store: "Corner Grocer",
        currency: "GBP",
        price: "2.20",
        quantity: 300,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-10",
        provenance: "user_price_book",
        comparability: { status: "exact_identity" },
      },
      {
        id: "oats-400",
        itemId: "oats",
        name: "Oats 400 g",
        store: "Corner Grocer",
        currency: "GBP",
        price: "3.20",
        quantity: 400,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-10",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(withAlternative.solution.cashTotal, 3.2);
  assert.equal(withAlternative.comparison.lowerUnitPriceTraps.length, 1);
  assert.equal(withAlternative.comparison.lowerUnitPriceTraps[0].offerId, "oats-300");
  assert.equal(withAlternative.comparison.lowerUnitPriceTraps[0].offerWholePackageBill, 4.4);
});

test("multipacks and mixed compatible units (oz + g, fl_oz + l) compute exact rationals", () => {
  const res = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-02-15",
    maxAgeDays: 30,
    demands: [
      { itemId: "oats", name: "Oats", dimension: "g", targetQuantity: 500, targetUnit: "g" },
      { itemId: "broth", name: "Broth", dimension: "ml", targetQuantity: 1, targetUnit: "l" },
    ],
    offers: [
      {
        id: "oats-multipack",
        itemId: "oats",
        name: "Oats 2x10 oz",
        store: "Market A",
        currency: "USD",
        price: 7.5,
        quantity: 10,
        unit: "oz",
        packs: 2,
        observedOn: "2026-02-10",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "broth-floz",
        itemId: "broth",
        name: "Broth 32 fl_oz",
        store: "Market A",
        currency: "USD",
        price: 3.0,
        quantity: 32,
        unit: "fl_oz",
        packs: 1,
        observedOn: "2026-02-10",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "broth-1l",
        itemId: "broth",
        name: "Broth 1 L",
        store: "Market A",
        currency: "USD",
        price: 4.0,
        quantity: 1,
        unit: "l",
        packs: 1,
        observedOn: "2026-02-10",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
    ],
  });

  assert.equal(res.status, "proven_optimum");
  // 20 oz = 566.9904625 g >= 500 g -> 1 pack (7.50).
  // 32 fl_oz = 946.352946 ml < 1000 ml -> 2 packs cost 6.00 > 1 L at 4.00 -> picks 1 L (4.00).
  assert.equal(res.solution.cashTotal, 11.5);
  const oatsItem = res.solution.items.find((i) => i.itemId === "oats");
  approxEqual(oatsItem.acquiredNormalized, 20 * 28.349523125, 1e-9);
  approxEqual(oatsItem.surplusNormalized, 20 * 28.349523125 - 500, 1e-9);
});

test("fractional money normalization and explicit sub-precision rejection", () => {
  const rejected = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-02-15",
    maxAgeDays: 30,
    demands: [
      { itemId: "i1", name: "Item", dimension: "g", targetQuantity: 100, targetUnit: "g" },
    ],
    offers: [
      {
        id: "subprec",
        itemId: "i1",
        name: "Too precise",
        store: "Store A",
        currency: "USD",
        price: "1.23456",
        quantity: 100,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-10",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "norm-ok",
        itemId: "i1",
        name: "Normalized trailing zeros",
        store: "Store A",
        currency: "USD",
        price: "2.50000",
        quantity: 100,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-10",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(rejected.status, "proven_optimum");
  assert.equal(rejected.solution.cashTotal, 2.5);
  assert.equal(rejected.excludedOffers.length, 1);
  assert.equal(rejected.excludedOffers[0].id, "subprec");
  assert.equal(rejected.excludedOffers[0].reason, "invalid_offer");
  assert.equal(rejected.excludedOffers[0].detail, "sub_precision_money");

  // Currency minor-unit mode rejects 3 decimals on USD and decimals on VND.
  const usdCentsRejected = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-02-15",
    maxAgeDays: 30,
    constraints: { moneyPrecision: "currency_minor_unit" },
    demands: [
      { itemId: "i1", name: "Item", dimension: "g", targetQuantity: 100, targetUnit: "g" },
    ],
    offers: [
      {
        id: "half-cent",
        itemId: "i1",
        name: "Half cent",
        store: "Store A",
        currency: "USD",
        price: "1.995",
        quantity: 100,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-10",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(usdCentsRejected.status, "unavailable");
  assert.equal(usdCentsRejected.unavailableReason, "no_eligible_offers");
  assert.equal(usdCentsRejected.excludedOffers[0].detail, "sub_precision_money");

  const vndRejected = solveCheckoutPlan({
    schema_version: 1,
    currency: "VND",
    referenceDate: "2026-02-15",
    maxAgeDays: 30,
    constraints: { moneyPrecision: "currency_minor_unit" },
    demands: [
      { itemId: "i1", name: "Rice", dimension: "g", targetQuantity: 1000, targetUnit: "g" },
    ],
    offers: [
      {
        id: "vnd-frac",
        itemId: "i1",
        name: "Rice",
        store: "Cho",
        currency: "VND",
        price: "25000.5",
        quantity: 1,
        unit: "kg",
        packs: 1,
        observedOn: "2026-02-10",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(vndRejected.status, "unavailable");
  assert.equal(vndRejected.excludedOffers[0].detail, "sub_precision_money");
});

test("exclusions cover dimension, same-day conflict, currency, staleness, unapproved match, zero stock, and unconfirmed public package", () => {
  const pkgPublicRow = {
    id: 9001,
    barcode: "000111222",
    name: "Cereal",
    brand: "Acme",
    location_id: 1,
    store: "ShopOne",
    city: "Austin",
    country: "US",
    currency: "USD",
    price: "4.50",
    observed_at: "2026-02-14",
    available_at: "2026-02-14",
    price_basis: "package",
    base_unit: null,
    unit_price: null,
    discounted: null,
    snapshot_sha256: "abc",
  };
  const unconfirmedPublic = offerFromPublicObservation(pkgPublicRow, "item1", {
    status: "user_confirmed",
  });

  const res = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-02-15",
    maxAgeDays: 10,
    demands: [
      {
        itemId: "item1",
        name: "Cereal",
        barcode: "000111222",
        dimension: "g",
        targetQuantity: 400,
        targetUnit: "g",
      },
    ],
    offers: [
      unconfirmedPublic,
      {
        id: "wrong-dim",
        itemId: "item1",
        name: "Liquid",
        store: "ShopOne",
        currency: "USD",
        price: 3,
        quantity: 12,
        unit: "fl_oz",
        packs: 1,
        observedOn: "2026-02-14",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "wrong-curr",
        itemId: "item1",
        name: "Euro Pack",
        store: "ShopOne",
        currency: "EUR",
        price: 3,
        quantity: 400,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-14",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "stale",
        itemId: "item1",
        name: "Old Pack",
        store: "ShopOne",
        currency: "USD",
        price: 2,
        quantity: 400,
        unit: "g",
        packs: 1,
        observedOn: "2026-01-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "unapproved",
        itemId: "item1",
        name: "Unapproved Brand",
        store: "ShopOne",
        currency: "USD",
        price: 2,
        quantity: 400,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-14",
        provenance: "manual_offer",
        comparability: { status: "unapproved" },
      },
      {
        id: "out-of-stock",
        itemId: "item1",
        name: "Zero Stock",
        store: "ShopOne",
        currency: "USD",
        price: 1,
        quantity: 400,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-14",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
        maxCount: 0,
      },
      {
        id: "conflict-a",
        itemId: "item1",
        name: "Cereal",
        barcode: "000111222",
        store: "ConflictStore",
        currency: "USD",
        price: 3.5,
        quantity: 400,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-14",
        provenance: "user_price_book",
        comparability: { status: "exact_identity" },
      },
      {
        id: "conflict-b",
        itemId: "item1",
        name: "Cereal",
        barcode: "000111222",
        store: "ConflictStore",
        currency: "USD",
        price: 4.1,
        quantity: 400,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-14",
        provenance: "user_price_book",
        comparability: { status: "exact_identity" },
      },
      {
        id: "conflict-older",
        itemId: "item1",
        name: "Cereal",
        barcode: "000111222",
        store: "ConflictStore",
        currency: "USD",
        price: 2.0,
        quantity: 400,
        unit: "g",
        packs: 1,
        observedOn: "2026-02-10",
        provenance: "user_price_book",
        comparability: { status: "exact_identity" },
      },
    ],
  });

  // Never falls back to fictional offers or pre-conflict older quotes!
  assert.equal(res.status, "unavailable");
  assert.equal(res.unavailableReason, "no_eligible_offers");
  const byId = new Map(res.excludedOffers.map((e) => [e.id, e.reason]));
  assert.equal(byId.get("op-9001"), "invalid_offer");
  assert.equal(byId.get("wrong-dim"), "incompatible_dimension");
  assert.equal(byId.get("wrong-curr"), "different_currency");
  assert.equal(byId.get("stale"), "stale_offer");
  assert.equal(byId.get("unapproved"), "unapproved_match");
  assert.equal(byId.get("out-of-stock"), "zero_stock");
  assert.equal(byId.get("conflict-a"), "same_day_conflict");
  assert.equal(byId.get("conflict-b"), "same_day_conflict");
  assert.equal(byId.get("conflict-older"), "stale_offer");
});

test("pruning preserves store identity under maxStores and explicit user visitCost stays separate from cash total", () => {
  // Store A has cheaper Item 1 ($2 vs $3 at Store B), but Item 2 is ONLY at Store B ($4).
  // With maxStores = 1, Store B's Item 1 offer MUST NOT be pruned by Store A's cheaper offer!
  const constrained = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-03-01",
    maxAgeDays: 30,
    constraints: { maxStores: 1 },
    demands: [
      { itemId: "item1", name: "Item 1", dimension: "g", targetQuantity: 100, targetUnit: "g" },
      { itemId: "item2", name: "Item 2", dimension: "g", targetQuantity: 100, targetUnit: "g" },
    ],
    offers: [
      {
        id: "i1-storeA",
        itemId: "item1",
        name: "Item 1",
        store: "Store A",
        currency: "USD",
        price: 2,
        quantity: 100,
        unit: "g",
        packs: 1,
        observedOn: "2026-03-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "i1-storeB",
        itemId: "item1",
        name: "Item 1",
        store: "Store B",
        currency: "USD",
        price: 3,
        quantity: 100,
        unit: "g",
        packs: 1,
        observedOn: "2026-03-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "i2-storeB",
        itemId: "item2",
        name: "Item 2",
        store: "Store B",
        currency: "USD",
        price: 4,
        quantity: 100,
        unit: "g",
        packs: 1,
        observedOn: "2026-03-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(constrained.status, "proven_optimum");
  assert.equal(constrained.solution.cashTotal, 7);
  assert.equal(constrained.solution.storeCount, 1);
  assert.deepEqual(constrained.solution.storesUsed, ["Store B"]);

  // Explicit user visitCost keeps Store B optimal when Store A has $5 visitCost,
  // and keeps visitCost strictly separate from cashTotal!
  const withVisitCost = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-03-01",
    maxAgeDays: 30,
    constraints: {
      visitCostByStore: { "Store A": 5, "Store B": 1.5 },
    },
    demands: [
      { itemId: "item1", name: "Item 1", dimension: "g", targetQuantity: 100, targetUnit: "g" },
      { itemId: "item2", name: "Item 2", dimension: "g", targetQuantity: 100, targetUnit: "g" },
    ],
    offers: [
      {
        id: "i1-storeA",
        itemId: "item1",
        name: "Item 1",
        store: "Store A",
        currency: "USD",
        price: 2,
        quantity: 100,
        unit: "g",
        packs: 1,
        observedOn: "2026-03-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "i1-storeB",
        itemId: "item1",
        name: "Item 1",
        store: "Store B",
        currency: "USD",
        price: 3,
        quantity: 100,
        unit: "g",
        packs: 1,
        observedOn: "2026-03-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "i2-storeB",
        itemId: "item2",
        name: "Item 2",
        store: "Store B",
        currency: "USD",
        price: 4,
        quantity: 100,
        unit: "g",
        packs: 1,
        observedOn: "2026-03-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(withVisitCost.status, "proven_optimum");
  assert.equal(withVisitCost.solution.cashTotal, 7);
  assert.equal(withVisitCost.solution.visitCostTotal, 1.5);
  assert.equal(withVisitCost.solution.combinedObjectiveTotal, 8.5);
  assert.deepEqual(withVisitCost.solution.storesUsed, ["Store B"]);
});

test("stock caps, infeasible instances, node/time limits, and deterministic tie-breaking", () => {
  // Stock cap makes 1-store impossible and forces splitting across 2 stores.
  const capped = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-03-01",
    maxAgeDays: 30,
    demands: [
      { itemId: "flour", name: "Flour", dimension: "g", targetQuantity: 1000, targetUnit: "g" },
    ],
    offers: [
      {
        id: "cheap-capped",
        itemId: "flour",
        name: "Flour 500 g",
        store: "Store A",
        currency: "USD",
        price: 1.5,
        quantity: 500,
        unit: "g",
        packs: 1,
        maxPacks: 1,
        observedOn: "2026-03-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "backup",
        itemId: "flour",
        name: "Flour 500 g",
        store: "Store B",
        currency: "USD",
        price: 2.0,
        quantity: 500,
        unit: "g",
        packs: 1,
        observedOn: "2026-03-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(capped.status, "proven_optimum");
  assert.equal(capped.solution.cashTotal, 3.5);
  assert.equal(capped.solution.storeCount, 2);

  // Unsatisfiable due to stock cap.
  const infStock = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-03-01",
    maxAgeDays: 30,
    demands: [
      { itemId: "flour", name: "Flour", dimension: "g", targetQuantity: 1000, targetUnit: "g" },
    ],
    offers: [
      {
        id: "only-one",
        itemId: "flour",
        name: "Flour 500 g",
        store: "Store A",
        currency: "USD",
        price: 1.5,
        quantity: 500,
        unit: "g",
        packs: 1,
        maxCount: 1,
        observedOn: "2026-03-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(infStock.status, "infeasible");

  // Unsatisfiable due to maxStores = 1 across disjoint stores.
  const infStores = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-03-01",
    maxAgeDays: 30,
    constraints: { maxStores: 1 },
    demands: [
      { itemId: "a", name: "Item A", dimension: "ct", targetQuantity: 1, targetUnit: "ct" },
      { itemId: "b", name: "Item B", dimension: "ct", targetQuantity: 1, targetUnit: "ct" },
    ],
    offers: [
      {
        id: "oa",
        itemId: "a",
        name: "A",
        store: "S1",
        currency: "USD",
        price: 1,
        quantity: 1,
        unit: "ct",
        packs: 1,
        observedOn: "2026-03-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
      {
        id: "ob",
        itemId: "b",
        name: "B",
        store: "S2",
        currency: "USD",
        price: 1,
        quantity: 1,
        unit: "ct",
        packs: 1,
        observedOn: "2026-03-01",
        provenance: "manual_offer",
        comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(infStores.status, "infeasible");

  // Node limit before any leaf -> unknown_timeout (never proven_optimum or infeasible).
  const timeoutNoLeaf = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-03-01",
    maxAgeDays: 30,
    limits: { maxNodes: 2 },
    demands: [
      { itemId: "a", name: "A", dimension: "g", targetQuantity: 500, targetUnit: "g" },
      { itemId: "b", name: "B", dimension: "g", targetQuantity: 500, targetUnit: "g" },
    ],
    offers: [
      {
        id: "a1", itemId: "a", name: "A1", store: "S1", currency: "USD", price: 2, quantity: 200, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
      {
        id: "a2", itemId: "a", name: "A2", store: "S2", currency: "USD", price: 3, quantity: 300, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
      {
        id: "b1", itemId: "b", name: "B1", store: "S1", currency: "USD", price: 2, quantity: 200, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
      {
        id: "b2", itemId: "b", name: "B2", store: "S2", currency: "USD", price: 3, quantity: 300, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(timeoutNoLeaf.status, "unknown_timeout");
  assert.equal(timeoutNoLeaf.stats.stopReason, "node_limit");

  // Node limit after finding a feasible leaf -> feasible_incumbent (never proven_optimum).
  const timeoutIncumbent = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-03-01",
    maxAgeDays: 30,
    limits: { maxNodes: 7 },
    demands: [
      { itemId: "a", name: "A", dimension: "g", targetQuantity: 500, targetUnit: "g" },
      { itemId: "b", name: "B", dimension: "g", targetQuantity: 500, targetUnit: "g" },
    ],
    offers: [
      {
        id: "a1", itemId: "a", name: "A1", store: "S1", currency: "USD", price: 2, quantity: 200, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
      {
        id: "a2", itemId: "a", name: "A2", store: "S2", currency: "USD", price: 3, quantity: 300, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
      {
        id: "b1", itemId: "b", name: "B1", store: "S1", currency: "USD", price: 2, quantity: 200, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
      {
        id: "b2", itemId: "b", name: "B2", store: "S2", currency: "USD", price: 3, quantity: 300, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(timeoutIncumbent.status, "feasible_incumbent");
  assert.notEqual(timeoutIncumbent.solution, null);

  // AbortSignal cancellation returns unknown_timeout.
  const ac = new AbortController();
  ac.abort();
  const aborted = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-03-01",
    maxAgeDays: 30,
    limits: { signal: ac.signal },
    demands: [
      { itemId: "a", name: "A", dimension: "ct", targetQuantity: 1, targetUnit: "ct" },
    ],
    offers: [
      {
        id: "o1", itemId: "a", name: "A", store: "S1", currency: "USD", price: 1, quantity: 1, unit: "ct", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(aborted.status, "unknown_timeout");
  assert.equal(aborted.stats.stopReason, "cancelled");

  // Deterministic tie-break: same cash, same store count, lower surplus wins, then canonical ID.
  const tied = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-03-01",
    maxAgeDays: 30,
    demands: [
      { itemId: "a", name: "A", dimension: "g", targetQuantity: 200, targetUnit: "g" },
    ],
    offers: [
      {
        id: "z-exact", itemId: "a", name: "A", store: "S1", currency: "USD", price: 2, quantity: 200, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
      {
        id: "a-surplus", itemId: "a", name: "A", store: "S2", currency: "USD", price: 2, quantity: 250, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(tied.solution.boughtOffers[0].offerId, "z-exact");

  const canonTied = solveCheckoutPlan({
    schema_version: 1,
    currency: "USD",
    referenceDate: "2026-03-01",
    maxAgeDays: 30,
    demands: [
      { itemId: "a", name: "A", dimension: "g", targetQuantity: 200, targetUnit: "g" },
    ],
    offers: [
      {
        id: "offer-b", itemId: "a", name: "A", store: "S2", currency: "USD", price: 2, quantity: 200, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
      {
        id: "offer-a", itemId: "a", name: "A", store: "S1", currency: "USD", price: 2, quantity: 200, unit: "g", packs: 1, observedOn: "2026-03-01", provenance: "manual_offer", comparability: { status: "user_confirmed" },
      },
    ],
  });
  assert.equal(canonTied.solution.boughtOffers[0].offerId, "offer-a");
});

test("exhaustive brute-force oracle matches branch-and-bound solver across 60 seeded randomized instances", async () => {
  const rng = makePrng(20261206);
  const massUnits = ["g", "kg", "oz", "lb"];
  const volUnits = ["ml", "l", "fl_oz"];
  const stores = ["Alpha", "Beta", "Gamma"];

  for (let trial = 0; trial < 60; trial += 1) {
    const itemCount = randInt(rng, 1, 2);
    const demands = [];
    const offers = [];

    for (let i = 0; i < itemCount; i += 1) {
      const useVol = rng() < 0.4;
      const dimension = useVol ? "ml" : "g";
      const targetQuantity = useVol ? randInt(rng, 300, 1200) : randInt(rng, 250, 900);
      demands.push({
        itemId: `item-${i}`,
        name: `Item ${i}`,
        dimension,
        targetQuantity,
        targetUnit: dimension,
      });

      const offerCount = randInt(rng, 2, 3);
      const seenItemStoreContent = new Set();
      let j = 0;
      while (j < offerCount) {
        const store = stores[randInt(rng, 0, stores.length - 1)];
        const unitPool = useVol ? volUnits : massUnits;
        const unit = unitPool[randInt(rng, 0, unitPool.length - 1)];
        let quantity;
        if (unit === "kg" || unit === "l") {
          quantity = [0.25, 0.5, 1][randInt(rng, 0, 2)];
        } else if (unit === "oz" || unit === "fl_oz") {
          quantity = randInt(rng, 6, 16);
        } else if (unit === "lb") {
          quantity = [0.5, 1][randInt(rng, 0, 1)];
        } else {
          quantity = randInt(rng, 150, 600);
        }
        const packs = randInt(rng, 1, 2);
        const contentKey = `${store}|${(Number(quantity) * packs * rationalToNumber(EXACT_UNIT_FACTORS[unit].factor)).toFixed(6)}`;
        if (seenItemStoreContent.has(contentKey)) {
          continue;
        }
        seenItemStoreContent.add(contentKey);
        const price = (randInt(rng, 100, 750) / 100).toFixed(2);
        const maxCount = rng() < 0.35 ? randInt(rng, 1, 3) : null;
        offers.push({
          id: `o-${i}-${j}`,
          itemId: `item-${i}`,
          name: `Offer ${i}-${j}`,
          store,
          currency: "USD",
          price,
          quantity,
          unit,
          packs,
          maxCount,
          observedOn: "2026-03-01",
          provenance: "manual_offer",
          comparability: { status: "user_confirmed" },
        });
        j += 1;
      }
    }

    const useMaxStores = rng() < 0.4;
    const maxStores = useMaxStores ? randInt(rng, 1, 2) : null;
    const visitCostByStore = {};
    if (rng() < 0.5) {
      for (const s of stores) {
        if (rng() < 0.6) {
          visitCostByStore[s] = (randInt(rng, 0, 300) / 100).toFixed(2);
        }
      }
    }

    const request = {
      schema_version: 1,
      currency: "USD",
      referenceDate: "2026-03-01",
      maxAgeDays: 30,
      demands,
      offers,
      constraints: { maxStores, visitCostByStore },
    };

    const oracle = bruteForceOracle(request);
    const actual = solveCheckoutPlan(request);

    if (oracle.best === null) {
      assert.equal(actual.status, "infeasible", `Trial ${trial} should be infeasible`);
    } else {
      assert.equal(actual.status, "proven_optimum", `Trial ${trial} should find optimum`);
      assert.equal(actual.solution.cashTotalScaled, oracle.best.cash.toString(), `Trial ${trial} cash`);
      assert.equal(actual.solution.visitCostTotalScaled, oracle.best.visit.toString(), `Trial ${trial} visit`);
      assert.equal(
        actual.solution.combinedObjectiveScaled,
        oracle.best.combined.toString(),
        `Trial ${trial} combined`,
      );
      assert.equal(actual.solution.storeCount, oracle.best.storeCount, `Trial ${trial} stores`);
      assert.equal(
        actual.solution.totalSurplusRational.num,
        oracle.best.surplus.num.toString(),
        `Trial ${trial} surplus num`,
      );
      assert.equal(
        actual.solution.totalSurplusRational.den,
        oracle.best.surplus.den.toString(),
        `Trial ${trial} surplus den`,
      );

      const actualCanonCounts = new Array(oracle.canonicalIds.length).fill(0);
      const countById = new Map(actual.solution.boughtOffers.map((b) => [b.offerId, b.count]));
      for (let k = 0; k < oracle.canonicalIds.length; k += 1) {
        actualCanonCounts[k] = countById.get(oracle.canonicalIds[k]) ?? 0;
      }
      assert.deepEqual(actualCanonCounts, oracle.best.canonCounts, `Trial ${trial} vector`);
    }

    if (trial < 10) {
      const asyncRes = await solveCheckoutPlanAsync(request, 20);
      assert.equal(asyncRes.status, actual.status, `Async status mismatch on trial ${trial}`);
      assert.equal(
        asyncRes.solution?.combinedObjectiveScaled ?? null,
        actual.solution?.combinedObjectiveScaled ?? null,
        `Async objective mismatch on trial ${trial}`,
      );
    }
  }
});

test("zero mutation of sd-price-book-v1 and input structures", () => {
  const savedEntry = {
    id: "pb-1",
    source: "user",
    name: "Oats",
    barcode: "00012345",
    store: "Local Market",
    purchased_on: "2026-02-10",
    price: 2.2,
    quantity: 300,
    unit: "g",
    packs: 1,
    currency: "GBP",
  };
  const serializedBefore = JSON.stringify({ schema_version: 1, entries: [savedEntry] });
  const storageMutations = [];
  const fakeStorage = {
    getItem(key) {
      return key === PRICE_BOOK_KEY ? serializedBefore : null;
    },
    setItem(key, val) {
      storageMutations.push([key, val]);
    },
    removeItem(key) {
      storageMutations.push(["remove", key]);
    },
  };
  globalThis.localStorage = fakeStorage;

  const entrySnapshot = JSON.stringify(savedEntry);
  const demand = demandFromPriceBookEntry(savedEntry, "oats-1", 1);
  const offer = offerFromPriceBookEntry(savedEntry, "oats-1", { status: "exact_identity" });
  const res = solveCheckoutPlan({
    schema_version: 1,
    currency: "GBP",
    referenceDate: "2026-02-15",
    maxAgeDays: 30,
    demands: [demand],
    offers: [offer],
  });

  assert.equal(res.status, "proven_optimum");
  assert.equal(storageMutations.length, 0);
  assert.equal(JSON.stringify(savedEntry), entrySnapshot);
  assert.equal(fakeStorage.getItem(PRICE_BOOK_KEY), serializedBefore);
});

test("checkout source and shipped EN/VI translations preserve prose and key parity", () => {
  const root = process.cwd();
  const checkoutTranslations = (locale) => Object.fromEntries(
    Object.entries(JSON.parse(readFileSync(resolve(root, `apps/web/src/i18n/${locale}.json`), "utf8")))
      .filter(([key]) => key.startsWith("checkout.")),
  );
  const i18n = { en: checkoutTranslations("en"), vi: checkoutTranslations("vi") };
  const enKeys = Object.keys(i18n.en).sort();
  const viKeys = Object.keys(i18n.vi).sort();
  assert.ok(enKeys.length > 0, "Shipped checkout translations must exist");
  assert.deepEqual(enKeys, viKeys);

  const filesToCheck = [
    "apps/web/src/lib/checkoutOptimizer.ts",
    "apps/web/src/components/CheckoutPlanner.tsx",
    "docs/CHECKOUT_OPTIMIZER_CONTRACT.md",
  ];
  const emojiRe = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}]/u;
  const dashRe = /[\u2014\u2013]/;

  for (const rel of filesToCheck) {
    const content = readFileSync(resolve(root, rel), "utf8");
    assert.equal(emojiRe.test(content), false, `Emoji found in ${rel}`);
    assert.equal(dashRe.test(content), false, `Em or en dash found in ${rel}`);
  }

  for (const dict of [i18n.en, i18n.vi]) {
    for (const [k, v] of Object.entries(dict)) {
      assert.equal(typeof v, "string");
      assert.ok(v.trim().length > 0, `Empty translation for ${k}`);
      assert.equal(v.includes(" - "), false, `Spaced hyphen in ${k}`);
      assert.equal(dashRe.test(v), false, `Dash punctuation in ${k}`);
      assert.equal(emojiRe.test(v), false, `Emoji in ${k}`);
    }
  }
});
