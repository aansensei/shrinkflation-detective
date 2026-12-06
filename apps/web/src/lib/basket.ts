import {
  buildPersonalPurchaseHistory,
  entryNormalizedMetrics,
  isValidPurchaseDate,
  normalizeStoreKey,
  type PersonalHistoryDatePoint,
  type PersonalHistoryGroup,
  type PriceBookEntry,
  type ShoppingDimension,
} from "./shopping.ts";

export const BASKET_CONFIG_KEY = "sd-basket-config-v1";

export interface BasketPeriodWindow {
  start: string;
  end: string;
}

export interface BasketConfig {
  schema_version: 1;
  currency: string;
  period0: BasketPeriodWindow;
  period1: BasketPeriodWindow;
  maxGapDays: number | null;
  selectedGroupKeys: string[];
  weights: Record<string, number>;
}

export type BasketExclusionReason =
  | "invalid_entry"
  | "missing_identity"
  | "different_currency"
  | "incompatible_dimension"
  | "missing_period_0"
  | "missing_period_1"
  | "same_day_conflict"
  | "stale_observation"
  | "invalid_weight";

export interface BasketMatchedItem {
  groupKey: string;
  name: string;
  barcode: string;
  store: string;
  currency: string;
  dimension: ShoppingDimension;
  referenceOffers: number;
  weightSource: "user" | "default_one_offer";
  date0: string;
  date1: string;
  gapDays: number;
  entry0: PriceBookEntry;
  entry1: PriceBookEntry;
  price0: number;
  price1: number;
  totalNormalized0: number;
  totalNormalized1: number;
  equivalentOffersNeeded: number; // r_i = Q_i0 / Q_i1
  unitPrice0: number;
  unitPrice1: number;
  baseCost0: number; // B_i0 = n_i * p_i0
  sameContentsCost1: number; // B_i1 = n_i * p_i1 * r_i
  totalChange: number; // B_i1 - B_i0
  priceContribution: number; // n_i * (p_i1 - p_i0) * (1 + r_i) / 2
  sizeContribution: number; // n_i * (p_i0 + p_i1) * (r_i - 1) / 2
  shelfPriceChangePct: number;
  quantityChangePct: number;
  unitCostChangePct: number;
  contributionPctPoints: number;
}

export interface BasketExcludedItem {
  id: string;
  name: string;
  barcode: string;
  store: string;
  currency: string;
  reason: BasketExclusionReason;
  dates: string[];
  period0PriceContribution: number | null;
}

export interface BasketCoverageSummary {
  selectedGroupCount: number;
  matchedGroupCount: number;
  excludedCount: number;
  matchedPeriod0Expenditure: number;
  knownSelectedPeriod0Expenditure: number;
  expenditureCoveragePct: number | null;
  missingPeriod0Count: number;
  isPartialSubset: boolean;
}

export type BasketStatusReason =
  | "empty_book"
  | "invalid_currency"
  | "invalid_periods"
  | "no_selected_items"
  | "one_period_only"
  | "no_matched_items";

export type BasketAnalysisResult =
  | {
      status: "ready";
      source: "user";
      currency: string;
      period0: BasketPeriodWindow;
      period1: BasketPeriodWindow;
      maxGapDays: number | null;
      usesDefaultUnitWeights: boolean;
      baseTotal0: number;
      sameContentsTotal1: number;
      absoluteChange: number;
      percentageChange: number;
      totalPriceContribution: number;
      totalSizeContribution: number;
      matchedItems: BasketMatchedItem[];
      excludedItems: BasketExcludedItem[];
      coverage: BasketCoverageSummary;
    }
  | {
      status: "not_ready";
      source: "user";
      reason: BasketStatusReason;
      currency: string;
      period0: BasketPeriodWindow;
      period1: BasketPeriodWindow;
      maxGapDays: number | null;
      excludedItems: BasketExcludedItem[];
      coverage: BasketCoverageSummary;
    };

function isCalendarIso(value: string): boolean {
  return isValidPurchaseDate(value, "9999-12-31");
}

function diffDays(earlierIso: string, laterIso: string): number {
  return Math.round(
    (Date.parse(`${laterIso}T00:00:00Z`) - Date.parse(`${earlierIso}T00:00:00Z`)) / 86_400_000,
  );
}

function pickPeriodObservation(
  points: readonly PersonalHistoryDatePoint[],
  window: BasketPeriodWindow,
):
  | { status: "found"; point: Extract<PersonalHistoryDatePoint, { status: "unambiguous" }> }
  | { status: "missing" }
  | { status: "conflict"; dates: string[] } {
  const inWindow = points.filter((pt) => pt.date >= window.start && pt.date <= window.end);
  if (inWindow.length === 0) {
    return { status: "missing" };
  }
  const latest = inWindow[inWindow.length - 1];
  // Do not silently fall back past a same-day conflict on the latest date in the window.
  if (latest.status === "conflict") {
    return {
      status: "conflict",
      dates: inWindow.filter((pt) => pt.status === "conflict").map((pt) => pt.date),
    };
  }
  return { status: "found", point: latest };
}

function resolveGroupWeight(
  weights: Record<string, number>,
  groupKey: string,
): { valid: true; n: number; weightSource: "user" | "default_one_offer" } | { valid: false } {
  if (!Object.hasOwn(weights, groupKey)) {
    return { valid: true, n: 1, weightSource: "default_one_offer" };
  }
  const value = weights[groupKey];
  if (typeof value !== "number" || !Number.isFinite(value) || value <= 0) {
    return { valid: false };
  }
  return { valid: true, n: value, weightSource: "user" };
}

export function suggestBasketConfig(
  entries: readonly PriceBookEntry[],
): BasketConfig {
  const summary = buildPersonalPurchaseHistory(entries);
  const readyGroups = summary.readyGroups;
  const targetGroups = readyGroups.length > 0 ? readyGroups : summary.groups;

  const currencyCounts = new Map<string, number>();
  for (const g of targetGroups) {
    currencyCounts.set(g.currency, (currencyCounts.get(g.currency) ?? 0) + 1);
  }
  const sortedCurrencies = [...currencyCounts.entries()].sort((a, b) => b[1] - a[1]);
  const currency = sortedCurrencies[0]?.[0] ?? entries.find((e) => /^[A-Z]{3}$/.test(e.currency))?.currency ?? "USD";

  const currencyGroups = summary.groups.filter((g) => g.currency === currency);
  const allDates = [...new Set(
    currencyGroups.flatMap((g) => g.unambiguousPoints.map((p) => p.date)),
  )].sort();

  let period0: BasketPeriodWindow = { start: "", end: "" };
  let period1: BasketPeriodWindow = { start: "", end: "" };
  if (allDates.length >= 2) {
    const midIndex = Math.floor(allDates.length / 2);
    const p0Dates = allDates.slice(0, midIndex);
    const p1Dates = allDates.slice(midIndex);
    period0 = { start: p0Dates[0], end: p0Dates[p0Dates.length - 1] };
    period1 = { start: p1Dates[0], end: p1Dates[p1Dates.length - 1] };
  } else if (allDates.length === 1) {
    period0 = { start: allDates[0], end: allDates[0] };
    period1 = { start: "", end: "" };
  }

  const selectedGroupKeys = currencyGroups
    .filter((g) => g.status === "ready")
    .map((g) => g.key);
  const fallbackKeys =
    selectedGroupKeys.length > 0 ? selectedGroupKeys : currencyGroups.map((g) => g.key);

  const weights: Record<string, number> = {};

  return {
    schema_version: 1,
    currency,
    period0,
    period1,
    maxGapDays: null,
    selectedGroupKeys: fallbackKeys,
    weights,
  };
}

export function parseBasketConfig(raw: string): BasketConfig | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return null;
  const obj = parsed as Record<string, unknown>;
  if (obj.schema_version !== 1) return null;
  if (typeof obj.currency !== "string" || !/^[A-Z]{3}$/.test(obj.currency)) return null;

  const p0 = obj.period0 as Record<string, unknown> | undefined;
  const p1 = obj.period1 as Record<string, unknown> | undefined;
  if (!p0 || !p1 || typeof p0 !== "object" || typeof p1 !== "object") return null;
  if (
    typeof p0.start !== "string" ||
    typeof p0.end !== "string" ||
    typeof p1.start !== "string" ||
    typeof p1.end !== "string"
  ) {
    return null;
  }
  if (obj.maxGapDays !== null && (typeof obj.maxGapDays !== "number" || !Number.isFinite(obj.maxGapDays) || obj.maxGapDays <= 0)) {
    return null;
  }
  if (!Array.isArray(obj.selectedGroupKeys) || !obj.selectedGroupKeys.every((k) => typeof k === "string")) {
    return null;
  }
  if (!obj.weights || typeof obj.weights !== "object" || Array.isArray(obj.weights)) {
    return null;
  }
  const cleanWeights: Record<string, number> = {};
  for (const [k, v] of Object.entries(obj.weights as Record<string, unknown>)) {
    if (typeof v !== "number" || !Number.isFinite(v)) return null;
    // Preserve explicit invalid choices so reload cannot silently replace them with one.
    cleanWeights[k] = v;
  }
  return {
    schema_version: 1,
    currency: obj.currency,
    period0: { start: p0.start, end: p0.end },
    period1: { start: p1.start, end: p1.end },
    maxGapDays: obj.maxGapDays === null ? null : Math.round(obj.maxGapDays),
    selectedGroupKeys: obj.selectedGroupKeys,
    weights: cleanWeights,
  };
}

export function readBasketConfig(
  storage: Pick<Storage, "getItem"> | null | undefined,
): BasketConfig | null {
  if (!storage) return null;
  try {
    const raw = storage.getItem(BASKET_CONFIG_KEY);
    if (!raw) return null;
    return parseBasketConfig(raw);
  } catch {
    return null;
  }
}

export function writeBasketConfig(
  storage: Pick<Storage, "setItem"> | null | undefined,
  config: BasketConfig,
): boolean {
  if (!storage) return false;
  try {
    storage.setItem(BASKET_CONFIG_KEY, JSON.stringify(config));
    return true;
  } catch {
    return false;
  }
}

export function analyzeConstantQuantityBasket(
  entries: readonly PriceBookEntry[],
  config: BasketConfig,
): BasketAnalysisResult {
  const currency = typeof config.currency === "string" ? config.currency.trim().toUpperCase() : "";
  if (entries.length === 0) {
    return {
      status: "not_ready",
      source: "user",
      reason: "empty_book",
      currency,
      period0: config.period0,
      period1: config.period1,
      maxGapDays: config.maxGapDays,
      excludedItems: [],
      coverage: {
        selectedGroupCount: 0,
        matchedGroupCount: 0,
        excludedCount: 0,
        matchedPeriod0Expenditure: 0,
        knownSelectedPeriod0Expenditure: 0,
        expenditureCoveragePct: null,
        missingPeriod0Count: 0,
        isPartialSubset: false,
      },
    };
  }

  const summary = buildPersonalPurchaseHistory(entries);
  const excludedItems: BasketExcludedItem[] = [];

  for (const invalid of summary.invalidEntries) {
    excludedItems.push({
      id: invalid?.id ?? "invalid",
      name: invalid?.name ?? "Invalid entry",
      barcode: invalid?.barcode ?? "",
      store: invalid?.store ?? "",
      currency: invalid?.currency ?? "",
      reason: "invalid_entry",
      dates: invalid?.purchased_on ? [invalid.purchased_on] : [],
      period0PriceContribution: null,
    });
  }

  for (const missing of summary.missingIdentityEntries) {
    excludedItems.push({
      id: missing.id,
      name: missing.name,
      barcode: missing.barcode,
      store: missing.store,
      currency: missing.currency,
      reason: "missing_identity",
      dates: [missing.purchased_on],
      period0PriceContribution: null,
    });
  }

  if (!/^[A-Z]{3}$/.test(currency)) {
    return {
      status: "not_ready",
      source: "user",
      reason: "invalid_currency",
      currency,
      period0: config.period0,
      period1: config.period1,
      maxGapDays: config.maxGapDays,
      excludedItems,
      coverage: {
        selectedGroupCount: config.selectedGroupKeys.length,
        matchedGroupCount: 0,
        excludedCount: excludedItems.length,
        matchedPeriod0Expenditure: 0,
        knownSelectedPeriod0Expenditure: 0,
        expenditureCoveragePct: null,
        missingPeriod0Count: 0,
        isPartialSubset: false,
      },
    };
  }

  const p0Valid =
    isCalendarIso(config.period0.start) &&
    isCalendarIso(config.period0.end) &&
    config.period0.start <= config.period0.end;
  const p1Valid =
    isCalendarIso(config.period1.start) &&
    isCalendarIso(config.period1.end) &&
    config.period1.start <= config.period1.end;
  const orderedPeriods = p0Valid && p1Valid && config.period0.end < config.period1.start;

  if (!orderedPeriods) {
    const distinctDates = new Set(
      summary.groups
        .filter((g) => g.currency === currency)
        .flatMap((g) => g.unambiguousPoints.map((pt) => pt.date)),
    );
    const reason: BasketStatusReason =
      distinctDates.size <= 1 ? "one_period_only" : "invalid_periods";
    return {
      status: "not_ready",
      source: "user",
      reason,
      currency,
      period0: config.period0,
      period1: config.period1,
      maxGapDays: config.maxGapDays,
      excludedItems,
      coverage: {
        selectedGroupCount: config.selectedGroupKeys.length,
        matchedGroupCount: 0,
        excludedCount: excludedItems.length,
        matchedPeriod0Expenditure: 0,
        knownSelectedPeriod0Expenditure: 0,
        expenditureCoveragePct: null,
        missingPeriod0Count: 0,
        isPartialSubset: false,
      },
    };
  }

  const selectedSet = new Set(config.selectedGroupKeys);
  if (selectedSet.size === 0) {
    return {
      status: "not_ready",
      source: "user",
      reason: "no_selected_items",
      currency,
      period0: config.period0,
      period1: config.period1,
      maxGapDays: config.maxGapDays,
      excludedItems,
      coverage: {
        selectedGroupCount: 0,
        matchedGroupCount: 0,
        excludedCount: excludedItems.length,
        matchedPeriod0Expenditure: 0,
        knownSelectedPeriod0Expenditure: 0,
        expenditureCoveragePct: null,
        missingPeriod0Count: 0,
        isPartialSubset: false,
      },
    };
  }

  // Group siblings by (barcode, storeKey, currency) to detect incompatible dimensions across periods.
  const siblingsByIdentity = new Map<string, PersonalHistoryGroup[]>();
  for (const group of summary.groups) {
    const idKey = JSON.stringify([group.barcode, group.storeKey, group.currency]);
    const list = siblingsByIdentity.get(idKey);
    if (list) list.push(group);
    else siblingsByIdentity.set(idKey, [group]);
  }

  const matchedRaw: Omit<BasketMatchedItem, "contributionPctPoints">[] = [];
  let knownSelectedPeriod0Expenditure = 0;
  let missingPeriod0Count = 0;
  let usesDefaultUnitWeights = false;

  for (const group of summary.groups) {
    const isSelected = selectedSet.has(group.key);
    if (group.currency !== currency) {
      excludedItems.push({
        id: group.key,
        name: group.name,
        barcode: group.barcode,
        store: group.store,
        currency: group.currency,
        reason: "different_currency",
        dates: group.points.map((pt) => pt.date),
        period0PriceContribution: null,
      });
      continue;
    }

    if (!isSelected) {
      continue;
    }

    const weightCheck = resolveGroupWeight(config.weights, group.key);
    if (!weightCheck.valid) {
      excludedItems.push({
        id: group.key,
        name: group.name,
        barcode: group.barcode,
        store: group.store,
        currency: group.currency,
        reason: "invalid_weight",
        dates: group.points.map((pt) => pt.date),
        period0PriceContribution: null,
      });
      missingPeriod0Count += 1;
      continue;
    }
    const n = weightCheck.n;
    if (weightCheck.weightSource === "default_one_offer") {
      usesDefaultUnitWeights = true;
    }

    const obs0 = pickPeriodObservation(group.points, config.period0);
    const obs1 = pickPeriodObservation(group.points, config.period1);

    const p0KnownCost = obs0.status === "found" ? n * obs0.point.entry.price : null;
    if (p0KnownCost !== null) {
      knownSelectedPeriod0Expenditure += p0KnownCost;
    } else {
      missingPeriod0Count += 1;
    }

    const idKey = JSON.stringify([group.barcode, group.storeKey, group.currency]);
    const siblings = (siblingsByIdentity.get(idKey) ?? []).filter((s) => s.key !== group.key);

    if (obs0.status === "conflict" || obs1.status === "conflict") {
      const conflictDates = [
        ...(obs0.status === "conflict" ? obs0.dates : []),
        ...(obs1.status === "conflict" ? obs1.dates : []),
      ];
      excludedItems.push({
        id: group.key,
        name: group.name,
        barcode: group.barcode,
        store: group.store,
        currency: group.currency,
        reason: "same_day_conflict",
        dates: conflictDates,
        period0PriceContribution: p0KnownCost,
      });
      continue;
    }

    if (obs0.status === "missing" || obs1.status === "missing") {
      const missingWindow = obs0.status === "missing" ? config.period0 : config.period1;
      const otherDimInMissingWindow = siblings.some((sib) =>
        sib.points.some((pt) => pt.date >= missingWindow.start && pt.date <= missingWindow.end),
      );
      excludedItems.push({
        id: group.key,
        name: group.name,
        barcode: group.barcode,
        store: group.store,
        currency: group.currency,
        reason: otherDimInMissingWindow
          ? "incompatible_dimension"
          : obs0.status === "missing"
            ? "missing_period_0"
            : "missing_period_1",
        dates: group.points.map((pt) => pt.date),
        period0PriceContribution: p0KnownCost,
      });
      continue;
    }

    const entry0 = obs0.point.entry;
    const entry1 = obs1.point.entry;
    const metrics0 = entryNormalizedMetrics(entry0);
    const metrics1 = entryNormalizedMetrics(entry1);
    if (!metrics0 || !metrics1) {
      excludedItems.push({
        id: group.key,
        name: group.name,
        barcode: group.barcode,
        store: group.store,
        currency: group.currency,
        reason: "invalid_entry",
        dates: [obs0.point.date, obs1.point.date],
        period0PriceContribution: p0KnownCost,
      });
      continue;
    }

    if (metrics0.dimension !== metrics1.dimension) {
      excludedItems.push({
        id: group.key,
        name: group.name,
        barcode: group.barcode,
        store: group.store,
        currency: group.currency,
        reason: "incompatible_dimension",
        dates: [obs0.point.date, obs1.point.date],
        period0PriceContribution: p0KnownCost,
      });
      continue;
    }

    const gapDays = diffDays(obs0.point.date, obs1.point.date);
    if (
      config.maxGapDays !== null &&
      Number.isFinite(config.maxGapDays) &&
      gapDays > config.maxGapDays
    ) {
      excludedItems.push({
        id: group.key,
        name: group.name,
        barcode: group.barcode,
        store: group.store,
        currency: group.currency,
        reason: "stale_observation",
        dates: [obs0.point.date, obs1.point.date],
        period0PriceContribution: p0KnownCost,
      });
      continue;
    }

    // Exact constant-quantity basket arithmetic from PRODUCT_PLAN.md (unrounded).
    const p0 = entry0.price;
    const p1 = entry1.price;
    const q0 = metrics0.totalNormalized;
    const q1 = metrics1.totalNormalized;
    const r = q0 / q1;
    const baseCost0 = n * p0;
    const sameContentsCost1 = n * p1 * r;
    const totalChange = sameContentsCost1 - baseCost0;
    const priceContribution = n * (p1 - p0) * (1 + r) / 2;
    const sizeContribution = n * (p0 + p1) * (r - 1) / 2;
    const shelfPriceChangePct = (p1 / p0 - 1) * 100;
    const quantityChangePct = (q1 / q0 - 1) * 100;
    const unitCostChangePct = ((p1 / q1) / (p0 / q0) - 1) * 100;

    matchedRaw.push({
      groupKey: group.key,
      name: group.name,
      barcode: group.barcode,
      store: group.store,
      currency: group.currency,
      dimension: metrics0.dimension,
      referenceOffers: n,
      weightSource: weightCheck.weightSource,
      date0: obs0.point.date,
      date1: obs1.point.date,
      gapDays,
      entry0,
      entry1,
      price0: p0,
      price1: p1,
      totalNormalized0: q0,
      totalNormalized1: q1,
      equivalentOffersNeeded: r,
      unitPrice0: metrics0.unitPrice,
      unitPrice1: metrics1.unitPrice,
      baseCost0,
      sameContentsCost1,
      totalChange,
      priceContribution,
      sizeContribution,
      shelfPriceChangePct,
      quantityChangePct,
      unitCostChangePct,
    });
  }

  // Flag any selectedGroupKeys whose group does not exist in the current price book
  // (for example, deleted entries or missing identity that never entered a group).
  const presentKeys = new Set(summary.groups.map((g) => g.key));
  for (const selectedKey of selectedSet) {
    if (!presentKeys.has(selectedKey)) {
      missingPeriod0Count += 1;
    }
  }

  const baseTotal0 = matchedRaw.reduce((acc, item) => acc + item.baseCost0, 0);
  const sameContentsTotal1 = matchedRaw.reduce((acc, item) => acc + item.sameContentsCost1, 0);
  const absoluteChange = sameContentsTotal1 - baseTotal0;

  const coverage: BasketCoverageSummary = {
    selectedGroupCount: selectedSet.size,
    matchedGroupCount: matchedRaw.length,
    excludedCount: excludedItems.length,
    matchedPeriod0Expenditure: baseTotal0,
    knownSelectedPeriod0Expenditure,
    expenditureCoveragePct:
      knownSelectedPeriod0Expenditure > 0
        ? (baseTotal0 / knownSelectedPeriod0Expenditure) * 100
        : null,
    missingPeriod0Count,
    isPartialSubset: matchedRaw.length < selectedSet.size || excludedItems.length > 0,
  };

  if (matchedRaw.length === 0 || baseTotal0 <= 0) {
    return {
      status: "not_ready",
      source: "user",
      reason: "no_matched_items",
      currency,
      period0: config.period0,
      period1: config.period1,
      maxGapDays: config.maxGapDays,
      excludedItems,
      coverage,
    };
  }

  const totalPriceContribution = matchedRaw.reduce((acc, item) => acc + item.priceContribution, 0);
  const totalSizeContribution = matchedRaw.reduce((acc, item) => acc + item.sizeContribution, 0);
  const percentageChange = (sameContentsTotal1 / baseTotal0 - 1) * 100;

  const matchedItems: BasketMatchedItem[] = matchedRaw
    .map((item) => ({
      ...item,
      contributionPctPoints: (item.totalChange / baseTotal0) * 100,
    }))
    .sort((a, b) => {
      const diff = Math.abs(b.totalChange) - Math.abs(a.totalChange);
      if (Math.abs(diff) > 1e-12) return diff;
      return a.name.localeCompare(b.name);
    });

  return {
    status: "ready",
    source: "user",
    currency,
    period0: config.period0,
    period1: config.period1,
    maxGapDays: config.maxGapDays,
    usesDefaultUnitWeights,
    baseTotal0,
    sameContentsTotal1,
    absoluteChange,
    percentageChange,
    totalPriceContribution,
    totalSizeContribution,
    matchedItems,
    excludedItems,
    coverage,
  };
}

export function extractGroupKeyForTest(entry: PriceBookEntry): string | null {
  const metrics = entryNormalizedMetrics(entry);
  const barcode = entry.barcode.trim();
  const storeKey = normalizeStoreKey(entry.store);
  if (!metrics || !barcode || !storeKey) return null;
  return JSON.stringify([barcode, storeKey, entry.currency, metrics.dimension]);
}
