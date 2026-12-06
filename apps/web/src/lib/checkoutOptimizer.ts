import {
  isValidPurchaseDate,
  normalizeStoreKey,
  observationQuantity,
  SHOPPING_UNITS,
  type PriceBookEntry,
  type RealPrice,
  type ShoppingDimension,
  type ShoppingUnit,
} from "./shopping.ts";

export const CHECKOUT_OPTIMIZER_SCHEMA_VERSION = 1 as const;
export const DEFAULT_MONEY_SCALE_DECIMALS = 4;
export const DEFAULT_MAX_ITEMS = 10;
export const DEFAULT_MAX_OFFERS = 40;
export const DEFAULT_MAX_NODES = 250_000;
export const DEFAULT_MAX_MS = 2_000;

export interface Rational {
  readonly num: bigint;
  readonly den: bigint;
}

function absBigInt(value: bigint): bigint {
  return value < 0n ? -value : value;
}

export function gcdBigInt(a: bigint, b: bigint): bigint {
  let x = absBigInt(a);
  let y = absBigInt(b);
  while (y !== 0n) {
    const t = x % y;
    x = y;
    y = t;
  }
  return x === 0n ? 1n : x;
}

export function lcmBigInt(a: bigint, b: bigint): bigint {
  if (a === 0n || b === 0n) return 0n;
  return (absBigInt(a) / gcdBigInt(a, b)) * absBigInt(b);
}

export function makeRational(num: bigint, den = 1n): Rational {
  if (den === 0n) {
    throw new Error("Rational denominator cannot be zero");
  }
  if (num === 0n) {
    return { num: 0n, den: 1n };
  }
  const sign = den < 0n ? -1n : 1n;
  const g = gcdBigInt(num, den);
  return {
    num: (num * sign) / g,
    den: absBigInt(den) / g,
  };
}

export function addRational(a: Rational, b: Rational): Rational {
  return makeRational(a.num * b.den + b.num * a.den, a.den * b.den);
}

export function subRational(a: Rational, b: Rational): Rational {
  return makeRational(a.num * b.den - b.num * a.den, a.den * b.den);
}

export function mulRational(a: Rational, b: Rational): Rational {
  return makeRational(a.num * b.num, a.den * b.den);
}

export function divRational(a: Rational, b: Rational): Rational {
  if (b.num === 0n) {
    throw new Error("Division by zero rational");
  }
  return makeRational(a.num * b.den, a.den * b.num);
}

export function cmpRational(a: Rational, b: Rational): -1 | 0 | 1 {
  const diff = a.num * b.den - b.num * a.den;
  if (diff < 0n) return -1;
  if (diff > 0n) return 1;
  return 0;
}

export function ceilRational(a: Rational): bigint {
  if (a.num >= 0n) {
    return (a.num + a.den - 1n) / a.den;
  }
  return a.num / a.den;
}

export function rationalToNumber(a: Rational): number {
  if (a.num === 0n) return 0;
  // Scale by 10^15 before converting so large BigInt ratios stay finite and accurate.
  const sign = a.num < 0n ? -1 : 1;
  const scaled = (absBigInt(a.num) * 1_000_000_000_000_000n) / a.den;
  const approx = Number(scaled) / 1e15;
  if (Number.isFinite(approx)) {
    return sign * approx;
  }
  return Number(a.num) / Number(a.den);
}

export function serializeRational(a: Rational): { num: string; den: string } {
  return { num: a.num.toString(), den: a.den.toString() };
}

interface ParsedDecimal {
  digits: bigint;
  decimals: number;
}

function parseNonNegativeDecimal(input: number | string): ParsedDecimal | null {
  let raw: string;
  if (typeof input === "number") {
    if (!Number.isFinite(input) || input < 0) return null;
    raw = String(input);
  } else if (typeof input === "string") {
    raw = input.trim();
    if (raw.length === 0) return null;
  } else {
    return null;
  }

  const match = /^(\d+(?:\.\d+)?|\.\d+)(?:[eE]([+-]?\d+))?$/.exec(raw);
  if (!match) return null;

  const mantissa = match[1];
  const exp = match[2] ? Number.parseInt(match[2], 10) : 0;
  if (!Number.isSafeInteger(exp) || Math.abs(exp) > 24) return null;

  const dotIdx = mantissa.indexOf(".");
  const intPart = dotIdx === -1 ? mantissa : mantissa.slice(0, dotIdx);
  const fracPart = dotIdx === -1 ? "" : mantissa.slice(dotIdx + 1);
  const combinedDigits = `${intPart}${fracPart}`.replace(/^0+/, "") || "0";

  let digits = BigInt(combinedDigits);
  let decimals = fracPart.length - exp;
  if (decimals > 24 || decimals < -24) return null;

  if (decimals < 0) {
    digits *= 10n ** BigInt(-decimals);
    decimals = 0;
  }

  // Strip trailing fractional zeros so 2.20000 parses with 1 decimal digit, not 5.
  while (decimals > 0 && digits % 10n === 0n) {
    digits /= 10n;
    decimals -= 1;
  }
  if (digits === 0n) {
    decimals = 0;
  }

  return { digits, decimals };
}

function parsePositiveDecimalToRational(input: number | string): Rational | null {
  const parsed = parseNonNegativeDecimal(input);
  if (!parsed || parsed.digits <= 0n) return null;
  return makeRational(parsed.digits, 10n ** BigInt(parsed.decimals));
}

const ZERO_DECIMAL_CURRENCIES = new Set([
  "BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW",
  "PYG", "RWF", "UGX", "UYI", "VND", "VUV", "XAF", "XOF", "XPF",
]);
const THREE_DECIMAL_CURRENCIES = new Set([
  "BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND",
]);
const FOUR_DECIMAL_CURRENCIES = new Set(["CLF", "UYW"]);

export type MoneyPrecisionMode = "scale_1e4" | "currency_minor_unit";

export function getMoneyScaleDecimals(
  currency: string,
  mode: MoneyPrecisionMode = "scale_1e4",
): number {
  if (mode === "scale_1e4") return DEFAULT_MONEY_SCALE_DECIMALS;
  if (ZERO_DECIMAL_CURRENCIES.has(currency)) return 0;
  if (THREE_DECIMAL_CURRENCIES.has(currency)) return 3;
  if (FOUR_DECIMAL_CURRENCIES.has(currency)) return 4;
  return 2;
}

export function parseMoneyToScaledBigInt(
  input: number | string,
  scaleDecimals: number,
  allowZero: boolean,
): { ok: true; scaled: bigint } | { ok: false; reason: "invalid_money" | "sub_precision_money" } {
  const parsed = parseNonNegativeDecimal(input);
  if (!parsed) return { ok: false, reason: "invalid_money" };
  if (!allowZero && parsed.digits <= 0n) return { ok: false, reason: "invalid_money" };
  if (parsed.decimals > scaleDecimals) {
    return { ok: false, reason: "sub_precision_money" };
  }
  const factor = 10n ** BigInt(scaleDecimals - parsed.decimals);
  return { ok: true, scaled: parsed.digits * factor };
}

export function scaledMoneyToNumber(scaled: bigint, scaleDecimals: number): number {
  return rationalToNumber(makeRational(scaled, 10n ** BigInt(scaleDecimals)));
}

const RAW_UNIT_DEFS: Record<ShoppingUnit, { dimension: ShoppingDimension; factorStr: string; integerOnly: boolean }> = {
  g: { dimension: "g", factorStr: "1", integerOnly: false },
  kg: { dimension: "g", factorStr: "1000", integerOnly: false },
  oz: { dimension: "g", factorStr: "28.349523125", integerOnly: false },
  lb: { dimension: "g", factorStr: "453.59237", integerOnly: false },
  ml: { dimension: "ml", factorStr: "1", integerOnly: false },
  l: { dimension: "ml", factorStr: "1000", integerOnly: false },
  fl_oz: { dimension: "ml", factorStr: "29.5735295625", integerOnly: false },
  ct: { dimension: "ct", factorStr: "1", integerOnly: true },
  sheet: { dimension: "sheet", factorStr: "1", integerOnly: true },
  roll: { dimension: "roll", factorStr: "1", integerOnly: true },
};

export const EXACT_UNIT_FACTORS: Record<ShoppingUnit, { dimension: ShoppingDimension; factor: Rational; integerOnly: boolean }> =
  Object.fromEntries(
    SHOPPING_UNITS.map((unit) => {
      const def = RAW_UNIT_DEFS[unit];
      const factor = parsePositiveDecimalToRational(def.factorStr);
      if (!factor) throw new Error(`Invalid constant factor for unit ${unit}`);
      return [unit, { dimension: def.dimension, factor, integerOnly: def.integerOnly }];
    }),
  ) as Record<ShoppingUnit, { dimension: ShoppingDimension; factor: Rational; integerOnly: boolean }>;

export type OfferProvenance = "user_price_book" | "public_observation" | "manual_offer";

export type MatchApprovalStatus =
  | "exact_identity"
  | "user_confirmed"
  | "reviewer_approved"
  | "unapproved"
  | "rejected";

export interface OfferComparabilityEvidence {
  status: MatchApprovalStatus;
  evidenceNote?: string;
  sourceId?: string | number | null;
  matchedBarcode?: string;
}

export interface CheckoutOfferInput {
  id: string;
  itemId: string;
  name: string;
  barcode?: string;
  store: string;
  currency: string;
  price: number | string;
  quantity: number | string;
  unit: ShoppingUnit;
  packs: number;
  observedOn: string;
  provenance: OfferProvenance;
  comparability: OfferComparabilityEvidence;
  maxCount?: number | null;
  maxPacks?: number | null;
  priceBasis?: RealPrice["price_basis"];
  contentsConfirmed?: boolean;
}

export interface CheckoutDemandItem {
  itemId: string;
  name: string;
  barcode?: string;
  dimension: ShoppingDimension;
  targetQuantity: number | string;
  targetUnit: ShoppingUnit;
  sourceLabel?: string;
}

export interface CheckoutScenarioRequest {
  schema_version: 1;
  currency: string;
  referenceDate: string;
  comparisonWindow?: { start: string; end: string } | null;
  maxAgeDays: number | null;
  demands: readonly CheckoutDemandItem[];
  offers: readonly CheckoutOfferInput[];
  constraints?: {
    maxStores?: number | null;
    visitCostByStore?: Record<string, number | string>;
    moneyPrecision?: MoneyPrecisionMode;
  };
  limits?: {
    maxItems?: number;
    maxOffers?: number;
    maxNodes?: number;
    maxMs?: number;
    signal?: AbortSignal;
  };
}

export type OfferExclusionReason =
  | "incompatible_dimension"
  | "same_day_conflict"
  | "different_currency"
  | "stale_offer"
  | "unapproved_match"
  | "invalid_offer"
  | "zero_stock";

export interface ExcludedCheckoutOffer {
  id: string;
  itemId: string;
  name: string;
  store: string;
  currency: string;
  observedOn: string;
  provenance: OfferProvenance | string;
  reason: OfferExclusionReason;
  detail: string;
}

export interface CheckoutBoughtOffer {
  offerId: string;
  itemId: string;
  name: string;
  store: string;
  provenance: OfferProvenance;
  observedOn: string;
  unit: ShoppingUnit;
  quantity: number;
  packs: number;
  count: number;
  unitPriceScaled: string;
  offerPrice: number;
  subtotalCash: number;
  subtotalCashScaled: string;
  contentsAcquiredNormalized: number;
  contentsAcquiredRational: { num: string; den: string };
}

export interface CheckoutItemAllocation {
  itemId: string;
  name: string;
  dimension: ShoppingDimension;
  targetNormalized: number;
  targetRational: { num: string; den: string };
  acquiredNormalized: number;
  acquiredRational: { num: string; den: string };
  surplusNormalized: number;
  surplusRational: { num: string; den: string };
  cashCost: number;
  cashCostScaled: string;
  fractionalB1Cost: number;
  fractionalB1Rational: { num: string; den: string };
  singleOfferBaselineCost: number | null;
  singleOfferBaselineCount: number | null;
  singleOfferBaselineOfferId: string | null;
  singleOfferBaselineStore: string | null;
  boughtOffers: CheckoutBoughtOffer[];
}

export interface LowerUnitPriceTrap {
  itemId: string;
  itemName: string;
  offerId: string;
  offerName: string;
  store: string;
  offerUnitPricePerBase: number;
  chosenEffectiveUnitPricePerBase: number;
  offerSinglePackageCost: number;
  offerWholePackageBill: number;
  chosenItemCashCost: number;
  surplusNormalized: number;
  dimension: ShoppingDimension;
}

export interface CheckoutBaselineComparison {
  fractionalB1Cost: number;
  fractionalB1Rational: { num: string; den: string };
  discretenessGapOverFractional: number;
  discretenessGapRational: { num: string; den: string };
  singleOfferBaseline: {
    feasible: boolean;
    cashTotal: number | null;
    cashTotalScaled: string | null;
    storeCount: number | null;
    exceedsMaxStores: boolean;
    savingsOverSingleOffer: number | null;
  };
  lowerUnitPriceTraps: LowerUnitPriceTrap[];
  granularitySummary: string;
}

export type CheckoutSolveStatus =
  | "proven_optimum"
  | "feasible_incumbent"
  | "infeasible"
  | "unknown_timeout"
  | "unavailable";

export type CheckoutStopReason =
  | "completed"
  | "node_limit"
  | "time_limit"
  | "cancelled"
  | "precheck_infeasible";

export type CheckoutUnavailableReason =
  | "invalid_schema"
  | "invalid_currency"
  | "invalid_reference_date"
  | "invalid_comparison_window"
  | "invalid_max_age_days"
  | "invalid_max_stores"
  | "invalid_visit_cost"
  | "empty_demands"
  | "invalid_demand"
  | "instance_cap_exceeded"
  | "no_eligible_offers";

export interface CheckoutPlanSolution {
  cashTotal: number;
  cashTotalScaled: string;
  visitCostTotal: number;
  visitCostTotalScaled: string;
  combinedObjectiveTotal: number;
  combinedObjectiveScaled: string;
  storeCount: number;
  storesUsed: string[];
  totalSurplusNormalized: number;
  totalSurplusRational: { num: string; den: string };
  items: CheckoutItemAllocation[];
  boughtOffers: CheckoutBoughtOffer[];
}

export interface CheckoutSolverStats {
  eligibleOfferCount: number;
  prunedOfferCount: number;
  excludedOfferCount: number;
  distinctStoreCount: number;
  nodesVisited: number;
  elapsedMs: number;
  stopReason: CheckoutStopReason;
}

export interface CheckoutScenarioResult {
  schema_version: 1;
  status: CheckoutSolveStatus;
  currency: string;
  referenceDate: string;
  moneyScaleDecimals: number;
  unavailableReason: CheckoutUnavailableReason | null;
  infeasibleReason: string | null;
  solution: CheckoutPlanSolution | null;
  comparison: CheckoutBaselineComparison | null;
  excludedOffers: ExcludedCheckoutOffer[];
  stats: CheckoutSolverStats;
  limitationNotes: string[];
}

function isCalendarIso(value: string): boolean {
  return typeof value === "string" && isValidPurchaseDate(value, "9999-12-31");
}

function diffDays(earlierIso: string, laterIso: string): number {
  return Math.round(
    (Date.parse(`${laterIso}T00:00:00Z`) - Date.parse(`${earlierIso}T00:00:00Z`)) / 86_400_000,
  );
}

function isSafeOfferText(value: unknown, required: boolean): value is string {
  return (
    typeof value === "string" &&
    value.length <= 160 &&
    (!required || value.trim().length > 0) &&
    !/[\u0000-\u001f\u007f]/.test(value)
  );
}

function isUnitValid(unit: unknown): unit is ShoppingUnit {
  return typeof unit === "string" && Object.hasOwn(EXACT_UNIT_FACTORS, unit);
}

interface NormalizedDemand {
  itemIdx: number;
  itemId: string;
  name: string;
  barcode: string;
  dimension: ShoppingDimension;
  targetRational: Rational;
}

interface ValidatedOffer {
  id: string;
  itemId: string;
  itemIdx: number;
  name: string;
  nameKey: string;
  barcode: string;
  store: string;
  storeKey: string;
  currency: string;
  priceScaled: bigint;
  quantity: number;
  packs: number;
  unit: ShoppingUnit;
  observedOn: string;
  provenance: OfferProvenance;
  contentRational: Rational;
  unitPriceRational: Rational;
  maxCount: bigint | null;
}

interface PreparedOffer {
  id: string;
  itemIdx: number;
  storeIdx: number;
  storeName: string;
  storeKey: string;
  name: string;
  provenance: OfferProvenance;
  observedOn: string;
  unit: ShoppingUnit;
  quantity: number;
  packs: number;
  priceScaled: bigint;
  contentRational: Rational;
  contentInt: bigint;
  unitPriceRational: Rational;
  maxCount: bigint;
  hasStockCap: boolean;
}

interface PreparedSearchState {
  currency: string;
  referenceDate: string;
  scaleDecimals: number;
  demands: NormalizedDemand[];
  demandInts: bigint[];
  commonDens: bigint[];
  orderedOffers: PreparedOffer[];
  canonicalOfferIds: string[];
  canonicalIndexByOfferId: Map<string, number>;
  storeNames: string[];
  storeVisitCostsScaled: bigint[];
  maxStores: number | null;
  eligibleOfferCount: number;
  prunedOfferCount: number;
  excludedOffers: ExcludedCheckoutOffer[];
  fractionalB1ByItem: Rational[];
  fractionalB1Total: Rational;
  singleOfferByItem: {
    feasible: boolean;
    offer: PreparedOffer | null;
    count: bigint | null;
    cashScaled: bigint | null;
  }[];
  singleOfferBaselineSummary: CheckoutBaselineComparison["singleOfferBaseline"];
  limitationNotes: string[];
  maxNodes: number;
  maxMs: number;
  signal?: AbortSignal;
}

interface IncumbentState {
  combinedCost: bigint;
  cashTotal: bigint;
  visitCostTotal: bigint;
  storeCount: number;
  surplusNormalized: Rational;
  countsByCanonical: bigint[];
  countsByOrdered: bigint[];
}

function unavailableResult(
  currency: string,
  referenceDate: string,
  scaleDecimals: number,
  reason: CheckoutUnavailableReason,
  excludedOffers: ExcludedCheckoutOffer[],
  eligibleOfferCount: number,
  prunedOfferCount: number,
  distinctStoreCount: number,
  notes: string[],
): CheckoutScenarioResult {
  return {
    schema_version: 1,
    status: "unavailable",
    currency,
    referenceDate,
    moneyScaleDecimals: scaleDecimals,
    unavailableReason: reason,
    infeasibleReason: null,
    solution: null,
    comparison: null,
    excludedOffers,
    stats: {
      eligibleOfferCount,
      prunedOfferCount,
      excludedOfferCount: excludedOffers.length,
      distinctStoreCount,
      nodesVisited: 0,
      elapsedMs: 0,
      stopReason: "completed",
    },
    limitationNotes: notes,
  };
}

function buildExcluded(
  raw: CheckoutOfferInput,
  reason: OfferExclusionReason,
  detail: string,
): ExcludedCheckoutOffer {
  return {
    id: typeof raw?.id === "string" ? raw.id : "invalid",
    itemId: typeof raw?.itemId === "string" ? raw.itemId : "",
    name: typeof raw?.name === "string" && raw.name.trim() ? raw.name.trim() : "Unnamed offer",
    store: typeof raw?.store === "string" ? raw.store.trim() : "",
    currency: typeof raw?.currency === "string" ? raw.currency : "",
    observedOn: typeof raw?.observedOn === "string" ? raw.observedOn : "",
    provenance: typeof raw?.provenance === "string" ? raw.provenance : "unknown",
    reason,
    detail,
  };
}

function prepareScenario(
  request: CheckoutScenarioRequest,
): { ok: true; state: PreparedSearchState } | { ok: false; result: CheckoutScenarioResult } {
  const currency = typeof request?.currency === "string" ? request.currency.trim().toUpperCase() : "";
  const referenceDate = typeof request?.referenceDate === "string" ? request.referenceDate : "";
  const precisionMode: MoneyPrecisionMode =
    request?.constraints?.moneyPrecision === "currency_minor_unit" ? "currency_minor_unit" : "scale_1e4";
  const scaleDecimals = /^[A-Z]{3}$/.test(currency)
    ? getMoneyScaleDecimals(currency, precisionMode)
    : DEFAULT_MONEY_SCALE_DECIMALS;

  if (!request || request.schema_version !== 1) {
    return {
      ok: false,
      result: unavailableResult(
        currency,
        referenceDate,
        scaleDecimals,
        "invalid_schema",
        [],
        0,
        0,
        0,
        ["Scenario requires schema_version 1."],
      ),
    };
  }
  if (!/^[A-Z]{3}$/.test(currency)) {
    return {
      ok: false,
      result: unavailableResult(
        currency,
        referenceDate,
        scaleDecimals,
        "invalid_currency",
        [],
        0,
        0,
        0,
        ["Currency must be a three-letter uppercase ISO code."],
      ),
    };
  }
  if (!isCalendarIso(referenceDate)) {
    return {
      ok: false,
      result: unavailableResult(
        currency,
        referenceDate,
        scaleDecimals,
        "invalid_reference_date",
        [],
        0,
        0,
        0,
        ["Reference date must be a valid YYYY-MM-DD calendar date."],
      ),
    };
  }

  const window = request.comparisonWindow ?? null;
  if (window !== null) {
    if (!isCalendarIso(window.start) || !isCalendarIso(window.end) || window.start > window.end) {
      return {
        ok: false,
        result: unavailableResult(
          currency,
          referenceDate,
          scaleDecimals,
          "invalid_comparison_window",
          [],
          0,
          0,
          0,
          ["Comparison window start and end must be ordered valid YYYY-MM-DD dates."],
        ),
      };
    }
  }

  const maxAgeDays = request.maxAgeDays;
  if (maxAgeDays !== null && (typeof maxAgeDays !== "number" || !Number.isFinite(maxAgeDays) || maxAgeDays < 0)) {
    return {
      ok: false,
      result: unavailableResult(
        currency,
        referenceDate,
        scaleDecimals,
        "invalid_max_age_days",
        [],
        0,
        0,
        0,
        ["maxAgeDays must be null or a nonnegative finite number."],
      ),
    };
  }

  const maxStores = request.constraints?.maxStores ?? null;
  if (maxStores !== null && (typeof maxStores !== "number" || !Number.isInteger(maxStores) || maxStores < 1)) {
    return {
      ok: false,
      result: unavailableResult(
        currency,
        referenceDate,
        scaleDecimals,
        "invalid_max_stores",
        [],
        0,
        0,
        0,
        ["maxStores must be null or a positive integer."],
      ),
    };
  }

  const visitCostByStoreRaw = request.constraints?.visitCostByStore ?? {};
  const visitCostByStoreKey = new Map<string, bigint>();
  for (const [rawStore, rawCost] of Object.entries(visitCostByStoreRaw)) {
    const key = normalizeStoreKey(rawStore);
    if (!key) {
      return {
        ok: false,
        result: unavailableResult(
          currency,
          referenceDate,
          scaleDecimals,
          "invalid_visit_cost",
          [],
          0,
          0,
          0,
          ["Store visit cost entries must use a nonempty store name."],
        ),
      };
    }
    const parsedCost = parseMoneyToScaledBigInt(rawCost, scaleDecimals, true);
    if (!parsedCost.ok) {
      return {
        ok: false,
        result: unavailableResult(
          currency,
          referenceDate,
          scaleDecimals,
          "invalid_visit_cost",
          [],
          0,
          0,
          0,
          [`Invalid visit cost for store "${rawStore}": ${parsedCost.reason}.`],
        ),
      };
    }
    visitCostByStoreKey.set(key, parsedCost.scaled);
  }

  if (!Array.isArray(request.demands) || request.demands.length === 0) {
    return {
      ok: false,
      result: unavailableResult(
        currency,
        referenceDate,
        scaleDecimals,
        "empty_demands",
        [],
        0,
        0,
        0,
        ["Select at least one required item and target quantity."],
      ),
    };
  }

  const maxItems =
    typeof request.limits?.maxItems === "number" && Number.isInteger(request.limits.maxItems) && request.limits.maxItems >= 1
      ? request.limits.maxItems
      : DEFAULT_MAX_ITEMS;
  const maxOffers =
    typeof request.limits?.maxOffers === "number" && Number.isInteger(request.limits.maxOffers) && request.limits.maxOffers >= 1
      ? request.limits.maxOffers
      : DEFAULT_MAX_OFFERS;
  const maxNodes =
    typeof request.limits?.maxNodes === "number" && Number.isInteger(request.limits.maxNodes) && request.limits.maxNodes >= 0
      ? request.limits.maxNodes
      : DEFAULT_MAX_NODES;
  const maxMs =
    typeof request.limits?.maxMs === "number" && Number.isFinite(request.limits.maxMs) && request.limits.maxMs >= 0
      ? request.limits.maxMs
      : DEFAULT_MAX_MS;

  if (request.demands.length > maxItems) {
    return {
      ok: false,
      result: unavailableResult(
        currency,
        referenceDate,
        scaleDecimals,
        "instance_cap_exceeded",
        [],
        0,
        0,
        0,
        [`Requested item count (${request.demands.length}) exceeds declared cap (${maxItems}).`],
      ),
    };
  }

  const demands: NormalizedDemand[] = [];
  const demandById = new Map<string, NormalizedDemand>();
  for (const d of request.demands) {
    if (!d || !isSafeOfferText(d.itemId, true) || !isSafeOfferText(d.name, true)) {
      return {
        ok: false,
        result: unavailableResult(
          currency,
          referenceDate,
          scaleDecimals,
          "invalid_demand",
          [],
          0,
          0,
          0,
          ["Demand items require a nonempty itemId, name, and supported unit."],
        ),
      };
    }
    const targetUnit = d.targetUnit;
    if (!isUnitValid(targetUnit)) {
      return {
        ok: false,
        result: unavailableResult(
          currency,
          referenceDate,
          scaleDecimals,
          "invalid_demand",
          [],
          0,
          0,
          0,
          ["Demand items require a nonempty itemId, name, and supported unit."],
        ),
      };
    }
    const unitSpec = EXACT_UNIT_FACTORS[targetUnit];
    if (unitSpec.dimension !== d.dimension) {
      return {
        ok: false,
        result: unavailableResult(
          currency,
          referenceDate,
          scaleDecimals,
          "invalid_demand",
          [],
          0,
          0,
          0,
          [`Demand item "${d.name}" unit ${d.targetUnit} does not match dimension ${d.dimension}.`],
        ),
      };
    }
    const qtyParsed = parseNonNegativeDecimal(d.targetQuantity);
    if (!qtyParsed || qtyParsed.digits <= 0n || (unitSpec.integerOnly && qtyParsed.decimals > 0)) {
      return {
        ok: false,
        result: unavailableResult(
          currency,
          referenceDate,
          scaleDecimals,
          "invalid_demand",
          [],
          0,
          0,
          0,
          [`Demand item "${d.name}" target quantity must be positive (whole numbers for count units).`],
        ),
      };
    }
    const itemId = d.itemId.trim();
    if (demandById.has(itemId)) {
      return {
        ok: false,
        result: unavailableResult(
          currency,
          referenceDate,
          scaleDecimals,
          "invalid_demand",
          [],
          0,
          0,
          0,
          [`Duplicate demand itemId "${itemId}".`],
        ),
      };
    }
    const qtyRational = makeRational(qtyParsed.digits, 10n ** BigInt(qtyParsed.decimals));
    const targetRational = mulRational(qtyRational, unitSpec.factor);
    const norm: NormalizedDemand = {
      itemIdx: demands.length,
      itemId,
      name: d.name.trim(),
      barcode: typeof d.barcode === "string" ? d.barcode.trim() : "",
      dimension: d.dimension,
      targetRational,
    };
    demands.push(norm);
    demandById.set(itemId, norm);
  }

  const excludedOffers: ExcludedCheckoutOffer[] = [];
  const candidateOffers: ValidatedOffer[] = [];
  const seenOfferIds = new Set<string>();

  for (const raw of request.offers ?? []) {
    if (!raw || !isSafeOfferText(raw.id, true) || !isSafeOfferText(raw.itemId, true) || !isSafeOfferText(raw.name, true)) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "missing_offer_identity"));
      continue;
    }
    const offerId = raw.id.trim();
    if (seenOfferIds.has(offerId)) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "duplicate_offer_id"));
      continue;
    }
    seenOfferIds.add(offerId);

    const demand = demandById.get(raw.itemId.trim());
    if (!demand) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "unknown_demand_item"));
      continue;
    }

    if (!isSafeOfferText(raw.store, true)) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "missing_store"));
      continue;
    }
    const store = raw.store.trim();
    const storeKey = normalizeStoreKey(store);

    const offerCurrency = typeof raw.currency === "string" ? raw.currency.trim().toUpperCase() : "";
    if (!/^[A-Z]{3}$/.test(offerCurrency)) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "invalid_currency"));
      continue;
    }
    if (offerCurrency !== currency) {
      excludedOffers.push(buildExcluded(raw, "different_currency", `expected_${currency}_got_${offerCurrency}`));
      continue;
    }

    if (!isUnitValid(raw.unit)) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "unsupported_unit"));
      continue;
    }
    const unitSpec = EXACT_UNIT_FACTORS[raw.unit];
    if (unitSpec.dimension !== demand.dimension) {
      excludedOffers.push(
        buildExcluded(raw, "incompatible_dimension", `expected_${demand.dimension}_got_${unitSpec.dimension}`),
      );
      continue;
    }

    const validProvenance =
      raw.provenance === "user_price_book" ||
      raw.provenance === "public_observation" ||
      raw.provenance === "manual_offer";
    if (!validProvenance) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "invalid_provenance"));
      continue;
    }

    if (
      raw.provenance === "public_observation" &&
      (raw.priceBasis === "package" || raw.priceBasis === "unknown") &&
      raw.contentsConfirmed !== true
    ) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "unconfirmed_package_contents"));
      continue;
    }

    const compStatus = raw.comparability?.status;
    if (
      compStatus !== "exact_identity" &&
      compStatus !== "user_confirmed" &&
      compStatus !== "reviewer_approved"
    ) {
      excludedOffers.push(buildExcluded(raw, "unapproved_match", compStatus ?? "missing_comparability"));
      continue;
    }
    const offerBarcode = typeof raw.barcode === "string" ? raw.barcode.trim() : "";
    if (offerBarcode && !/^\d{1,32}$/.test(offerBarcode)) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "invalid_barcode"));
      continue;
    }
    if (
      compStatus === "exact_identity" &&
      demand.barcode &&
      offerBarcode &&
      demand.barcode !== offerBarcode
    ) {
      excludedOffers.push(buildExcluded(raw, "unapproved_match", "barcode_mismatch_without_approval"));
      continue;
    }

    if (!isCalendarIso(raw.observedOn)) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "invalid_observation_date"));
      continue;
    }
    if (raw.observedOn > referenceDate) {
      excludedOffers.push(buildExcluded(raw, "stale_offer", "observed_after_reference_date"));
      continue;
    }
    if (window !== null && (raw.observedOn < window.start || raw.observedOn > window.end)) {
      excludedOffers.push(buildExcluded(raw, "stale_offer", "outside_comparison_window"));
      continue;
    }
    if (maxAgeDays !== null) {
      const ageDays = diffDays(raw.observedOn, referenceDate);
      if (ageDays > maxAgeDays) {
        excludedOffers.push(buildExcluded(raw, "stale_offer", `age_${ageDays}_exceeds_${maxAgeDays}`));
        continue;
      }
    }

    const priceParsed = parseMoneyToScaledBigInt(raw.price, scaleDecimals, false);
    if (!priceParsed.ok) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", priceParsed.reason));
      continue;
    }

    const qtyParsed = parseNonNegativeDecimal(raw.quantity);
    if (!qtyParsed || qtyParsed.digits <= 0n || (unitSpec.integerOnly && qtyParsed.decimals > 0)) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "invalid_quantity"));
      continue;
    }
    if (typeof raw.packs !== "number" || !Number.isInteger(raw.packs) || raw.packs < 1) {
      excludedOffers.push(buildExcluded(raw, "invalid_offer", "invalid_packs"));
      continue;
    }

    let resolvedCap: bigint | null = null;
    const hasCount = raw.maxCount !== undefined && raw.maxCount !== null;
    const hasPacks = raw.maxPacks !== undefined && raw.maxPacks !== null;
    if (hasCount) {
      if (typeof raw.maxCount !== "number" || !Number.isInteger(raw.maxCount) || raw.maxCount < 0) {
        excludedOffers.push(buildExcluded(raw, "invalid_offer", "invalid_max_count"));
        continue;
      }
      resolvedCap = BigInt(raw.maxCount);
    }
    if (hasPacks) {
      if (typeof raw.maxPacks !== "number" || !Number.isInteger(raw.maxPacks) || raw.maxPacks < 0) {
        excludedOffers.push(buildExcluded(raw, "invalid_offer", "invalid_max_packs"));
        continue;
      }
      const capPacks = BigInt(raw.maxPacks);
      if (resolvedCap !== null && resolvedCap !== capPacks) {
        excludedOffers.push(buildExcluded(raw, "invalid_offer", "conflicting_stock_caps"));
        continue;
      }
      resolvedCap = capPacks;
    }
    if (resolvedCap === 0n) {
      excludedOffers.push(buildExcluded(raw, "zero_stock", "max_count_zero"));
      continue;
    }

    const qtyRational = makeRational(qtyParsed.digits, 10n ** BigInt(qtyParsed.decimals));
    const contentRational = mulRational(
      mulRational(qtyRational, makeRational(BigInt(raw.packs), 1n)),
      unitSpec.factor,
    );
    const unitPriceRational = divRational(makeRational(priceParsed.scaled, 1n), contentRational);

    candidateOffers.push({
      id: offerId,
      itemId: demand.itemId,
      itemIdx: demand.itemIdx,
      name: raw.name.trim(),
      nameKey: raw.name.trim().toLowerCase(),
      barcode: offerBarcode,
      store,
      storeKey,
      currency: offerCurrency,
      priceScaled: priceParsed.scaled,
      quantity: Number(qtyParsed.digits) / 10 ** qtyParsed.decimals,
      packs: raw.packs,
      unit: raw.unit,
      observedOn: raw.observedOn,
      provenance: raw.provenance,
      contentRational,
      unitPriceRational,
      maxCount: resolvedCap,
    });
  }

  // Step 1: Detect same-day conflicts on (itemId, storeKey, observedOn).
  // Two offers conflict on the same day if they share the exact same content with different prices,
  // or if they share the same nonempty barcode with different price or content.
  const byItemStoreDate = new Map<string, ValidatedOffer[]>();
  for (const offer of candidateOffers) {
    const key = JSON.stringify([offer.itemId, offer.storeKey, offer.observedOn]);
    const list = byItemStoreDate.get(key);
    if (list) list.push(offer);
    else byItemStoreDate.set(key, [offer]);
  }

  const conflictedOfferIds = new Set<string>();
  const conflictedVariantKeys = new Set<string>();
  for (const group of byItemStoreDate.values()) {
    if (group.length < 2) continue;
    for (let a = 0; a < group.length; a += 1) {
      for (let b = a + 1; b < group.length; b += 1) {
        const oa = group[a];
        const ob = group[b];
        const sameContent = cmpRational(oa.contentRational, ob.contentRational) === 0;
        const samePrice = oa.priceScaled === ob.priceScaled;
        const sameBarcode = oa.barcode.length > 0 && oa.barcode === ob.barcode;
        if ((sameContent && !samePrice) || (sameBarcode && (!samePrice || !sameContent))) {
          conflictedOfferIds.add(oa.id);
          conflictedOfferIds.add(ob.id);
          const vKeyA = JSON.stringify([
            oa.itemId,
            oa.storeKey,
            oa.barcode ? `bc:${oa.barcode}` : `sz:${oa.contentRational.num}/${oa.contentRational.den}`,
          ]);
          const vKeyB = JSON.stringify([
            ob.itemId,
            ob.storeKey,
            ob.barcode ? `bc:${ob.barcode}` : `sz:${ob.contentRational.num}/${ob.contentRational.den}`,
          ]);
          conflictedVariantKeys.add(`${vKeyA}|${oa.observedOn}`);
          conflictedVariantKeys.add(`${vKeyB}|${ob.observedOn}`);
        }
      }
    }
  }

  const nonConflictingOffers: ValidatedOffer[] = [];
  for (const offer of candidateOffers) {
    if (conflictedOfferIds.has(offer.id)) {
      excludedOffers.push({
        id: offer.id,
        itemId: offer.itemId,
        name: offer.name,
        store: offer.store,
        currency: offer.currency,
        observedOn: offer.observedOn,
        provenance: offer.provenance,
        reason: "same_day_conflict",
        detail: "conflicting_same_day_price_or_contents",
      });
    } else {
      nonConflictingOffers.push(offer);
    }
  }

  // Step 2: Keep latest observation date per (itemId, storeKey, variantKey), without falling back past a conflicted latest date.
  const latestDateByVariant = new Map<string, string>();
  for (const offer of candidateOffers) {
    const vKey = JSON.stringify([
      offer.itemId,
      offer.storeKey,
      offer.barcode ? `bc:${offer.barcode}` : `sz:${offer.contentRational.num}/${offer.contentRational.den}`,
    ]);
    const prev = latestDateByVariant.get(vKey);
    if (!prev || offer.observedOn > prev) {
      latestDateByVariant.set(vKey, offer.observedOn);
    }
  }

  const eligibleOffers: ValidatedOffer[] = [];
  for (const offer of nonConflictingOffers) {
    const vKey = JSON.stringify([
      offer.itemId,
      offer.storeKey,
      offer.barcode ? `bc:${offer.barcode}` : `sz:${offer.contentRational.num}/${offer.contentRational.den}`,
    ]);
    const latestDate = latestDateByVariant.get(vKey);
    if (latestDate && offer.observedOn < latestDate) {
      const detail = conflictedVariantKeys.has(`${vKey}|${latestDate}`)
        ? "precedes_conflicted_latest_date"
        : "superseded_by_newer_observation";
      excludedOffers.push({
        id: offer.id,
        itemId: offer.itemId,
        name: offer.name,
        store: offer.store,
        currency: offer.currency,
        observedOn: offer.observedOn,
        provenance: offer.provenance,
        reason: "stale_offer",
        detail,
      });
      continue;
    }
    eligibleOffers.push(offer);
  }

  // Deduplicate exact economic duplicates at the same (itemId, storeKey, observedOn, content, price).
  const dedupedEligible: ValidatedOffer[] = [];
  const exactDupMap = new Map<string, ValidatedOffer>();
  const sortedForDedup = [...eligibleOffers].sort((a, b) => a.id.localeCompare(b.id));
  for (const offer of sortedForDedup) {
    const dupKey = JSON.stringify([
      offer.itemId,
      offer.storeKey,
      offer.observedOn,
      offer.contentRational.num.toString(),
      offer.contentRational.den.toString(),
      offer.priceScaled.toString(),
    ]);
    const existing = exactDupMap.get(dupKey);
    if (existing) {
      // Only collapse duplicates when both have identical stock cap (or both uncapped) so caps are never lost.
      if (existing.maxCount === offer.maxCount) {
        continue;
      }
    } else {
      exactDupMap.set(dupKey, offer);
    }
    dedupedEligible.push(offer);
  }

  if (dedupedEligible.length > maxOffers) {
    return {
      ok: false,
      result: unavailableResult(
        currency,
        referenceDate,
        scaleDecimals,
        "instance_cap_exceeded",
        excludedOffers,
        dedupedEligible.length,
        0,
        0,
        [`Eligible offer count (${dedupedEligible.length}) exceeds declared cap (${maxOffers}).`],
      ),
    };
  }

  // Ensure every demanded item has at least one eligible comparable offer.
  const eligibleCountByItem = new Array<number>(demands.length).fill(0);
  for (const offer of dedupedEligible) {
    eligibleCountByItem[offer.itemIdx] += 1;
  }
  const missingItems = demands.filter((d) => eligibleCountByItem[d.itemIdx] === 0);
  if (missingItems.length > 0) {
    const distinctStores = new Set(dedupedEligible.map((o) => o.storeKey)).size;
    return {
      ok: false,
      result: unavailableResult(
        currency,
        referenceDate,
        scaleDecimals,
        "no_eligible_offers",
        excludedOffers,
        dedupedEligible.length,
        0,
        distinctStores,
        missingItems.map((m) => `No eligible comparable offer exists for "${m.name}".`),
      ),
    };
  }

  // Step 3: Store-preserving lossless dominance pruning.
  // An offer B dominates offer A only when itemId ===, storeKey ===, B.maxCount === null (uncapped),
  // B.content >= A.content, and B.price < A.price (or exact tie on price & content with B.id < A.id).
  const prunedFlags = new Array<boolean>(dedupedEligible.length).fill(false);
  for (let i = 0; i < dedupedEligible.length; i += 1) {
    const a = dedupedEligible[i];
    for (let j = 0; j < dedupedEligible.length; j += 1) {
      if (i === j) continue;
      const b = dedupedEligible[j];
      if (b.itemIdx !== a.itemIdx || b.storeKey !== a.storeKey) continue;
      if (b.maxCount !== null) continue;
      const cmpContent = cmpRational(b.contentRational, a.contentRational);
      if (cmpContent < 0) continue;
      if (b.priceScaled < a.priceScaled) {
        prunedFlags[i] = true;
        break;
      }
      if (b.priceScaled === a.priceScaled && cmpContent === 0 && b.id.localeCompare(a.id) < 0) {
        prunedFlags[i] = true;
        break;
      }
    }
  }

  const keptOffers = dedupedEligible.filter((_, idx) => !prunedFlags[idx]);
  const prunedOfferCount = dedupedEligible.length - keptOffers.length;

  // Step 4: Scale contents per item to exact BigInt integers via LCM of denominators.
  const commonDens = new Array<bigint>(demands.length).fill(1n);
  for (const d of demands) {
    commonDens[d.itemIdx] = lcmBigInt(commonDens[d.itemIdx], d.targetRational.den);
  }
  for (const offer of keptOffers) {
    commonDens[offer.itemIdx] = lcmBigInt(commonDens[offer.itemIdx], offer.contentRational.den);
  }

  const demandInts = demands.map(
    (d) => d.targetRational.num * (commonDens[d.itemIdx] / d.targetRational.den),
  );

  // Build deterministic store directory over kept offers (sorted by storeKey).
  const storeKeyToName = new Map<string, string>();
  for (const offer of keptOffers) {
    if (!storeKeyToName.has(offer.storeKey)) {
      storeKeyToName.set(offer.storeKey, offer.store);
    }
  }
  const sortedStoreKeys = [...storeKeyToName.keys()].sort();
  const storeIndexByKey = new Map<string, number>();
  const storeNames: string[] = [];
  const storeVisitCostsScaled: bigint[] = [];
  for (let i = 0; i < sortedStoreKeys.length; i += 1) {
    const sk = sortedStoreKeys[i];
    storeIndexByKey.set(sk, i);
    storeNames.push(storeKeyToName.get(sk)!);
    storeVisitCostsScaled.push(visitCostByStoreKey.get(sk) ?? 0n);
  }

  const preparedAll: PreparedOffer[] = keptOffers.map((offer) => {
    const den = commonDens[offer.itemIdx];
    const contentInt = offer.contentRational.num * (den / offer.contentRational.den);
    const demandNeed = demandInts[offer.itemIdx];
    const demandCap = (demandNeed + contentInt - 1n) / contentInt;
    const maxCount =
      offer.maxCount !== null && offer.maxCount < demandCap ? offer.maxCount : demandCap;
    return {
      id: offer.id,
      itemIdx: offer.itemIdx,
      storeIdx: storeIndexByKey.get(offer.storeKey)!,
      storeName: offer.store,
      storeKey: offer.storeKey,
      name: offer.name,
      provenance: offer.provenance,
      observedOn: offer.observedOn,
      unit: offer.unit,
      quantity: offer.quantity,
      packs: offer.packs,
      priceScaled: offer.priceScaled,
      contentRational: offer.contentRational,
      contentInt,
      unitPriceRational: offer.unitPriceRational,
      maxCount,
      hasStockCap: offer.maxCount !== null,
    };
  });

  // Canonical ID ordering for deterministic tie-breaking.
  const canonicalOfferIds = [...preparedAll.map((o) => o.id)].sort((a, b) => a.localeCompare(b));
  const canonicalIndexByOfferId = new Map<string, number>();
  for (let i = 0; i < canonicalOfferIds.length; i += 1) {
    canonicalIndexByOfferId.set(canonicalOfferIds[i], i);
  }

  // Group prepared offers by itemIdx, ordered by unitPrice asc, content desc, canonical id asc.
  const offersByItem: PreparedOffer[][] = Array.from({ length: demands.length }, () => []);
  for (const offer of preparedAll) {
    offersByItem[offer.itemIdx].push(offer);
  }
  for (const list of offersByItem) {
    list.sort((a, b) => {
      const uCmp = cmpRational(a.unitPriceRational, b.unitPriceRational);
      if (uCmp !== 0) return uCmp;
      const cCmp = cmpRational(b.contentRational, a.contentRational);
      if (cCmp !== 0) return cCmp;
      return a.id.localeCompare(b.id);
    });
  }

  // Order items by fewest candidate offers first for tighter search pruning.
  const itemOrder = demands
    .map((d) => d.itemIdx)
    .sort((a, b) => {
      const diff = offersByItem[a].length - offersByItem[b].length;
      if (diff !== 0) return diff;
      return demands[a].itemId.localeCompare(demands[b].itemId);
    });

  const orderedOffers: PreparedOffer[] = [];
  for (const itemIdx of itemOrder) {
    orderedOffers.push(...offersByItem[itemIdx]);
  }

  // Step 5: Compute analytical fractional B1 cost and single-offer baseline per item.
  // Use dedupedEligible per item for baselines so reporting reflects all eligible offers.
  const eligibleByItem: ValidatedOffer[][] = Array.from({ length: demands.length }, () => []);
  for (const offer of dedupedEligible) {
    eligibleByItem[offer.itemIdx].push(offer);
  }

  const fractionalB1ByItem: Rational[] = [];
  let fractionalB1Total = makeRational(0n, 1n);
  const singleOfferByItem: PreparedSearchState["singleOfferByItem"] = [];
  const singleOfferStoreSet = new Set<string>();
  let singleOfferCashSum = 0n;
  let allSingleOfferFeasible = true;

  for (let itemIdx = 0; itemIdx < demands.length; itemIdx += 1) {
    const demand = demands[itemIdx];
    const pool = [...eligibleByItem[itemIdx]].sort((a, b) => {
      const uCmp = cmpRational(a.unitPriceRational, b.unitPriceRational);
      if (uCmp !== 0) return uCmp;
      return a.id.localeCompare(b.id);
    });

    // Continuous LP fractional cost respecting stock caps if present.
    let remFrac = demand.targetRational;
    let fracItemCostScaled = makeRational(0n, 1n);
    for (const offer of pool) {
      if (cmpRational(remFrac, makeRational(0n, 1n)) <= 0) break;
      const offerCapContent =
        offer.maxCount === null
          ? remFrac
          : mulRational(offer.contentRational, makeRational(offer.maxCount, 1n));
      const take = cmpRational(remFrac, offerCapContent) <= 0 ? remFrac : offerCapContent;
      fracItemCostScaled = addRational(fracItemCostScaled, mulRational(take, offer.unitPriceRational));
      remFrac = subRational(remFrac, take);
    }
    const fracItemCurrency = divRational(fracItemCostScaled, makeRational(10n ** BigInt(scaleDecimals), 1n));
    fractionalB1ByItem.push(fracItemCurrency);
    fractionalB1Total = addRational(fractionalB1Total, fracItemCurrency);

    // Single-offer whole-package baseline: cheapest single eligible offer repeated to meet demand.
    const preparedPool = offersByItem[itemIdx];
    let bestSingle: { offer: PreparedOffer; count: bigint; cashScaled: bigint; surplusInt: bigint } | null = null;
    for (const offer of preparedPool) {
      const neededCount = (demandInts[itemIdx] + offer.contentInt - 1n) / offer.contentInt;
      if (neededCount > offer.maxCount) continue;
      const cashScaled = neededCount * offer.priceScaled;
      const surplusInt = neededCount * offer.contentInt - demandInts[itemIdx];
      if (
        !bestSingle ||
        cashScaled < bestSingle.cashScaled ||
        (cashScaled === bestSingle.cashScaled &&
          (surplusInt < bestSingle.surplusInt ||
            (surplusInt === bestSingle.surplusInt && offer.id.localeCompare(bestSingle.offer.id) < 0)))
      ) {
        bestSingle = { offer, count: neededCount, cashScaled, surplusInt };
      }
    }
    if (bestSingle) {
      singleOfferByItem.push({
        feasible: true,
        offer: bestSingle.offer,
        count: bestSingle.count,
        cashScaled: bestSingle.cashScaled,
      });
      singleOfferCashSum += bestSingle.cashScaled;
      singleOfferStoreSet.add(bestSingle.offer.storeKey);
    } else {
      allSingleOfferFeasible = false;
      singleOfferByItem.push({
        feasible: false,
        offer: null,
        count: null,
        cashScaled: null,
      });
    }
  }

  const limitationNotes: string[] = [
    "Calculations apply strictly to recorded dated offers and do not guarantee live store stock, current prices, or identical product formulation.",
  ];
  if (excludedOffers.length > 0) {
    limitationNotes.push(`${excludedOffers.length} offer(s) were excluded before optimization; review excluded reasons below.`);
  }

  return {
    ok: true,
    state: {
      currency,
      referenceDate,
      scaleDecimals,
      demands,
      demandInts,
      commonDens,
      orderedOffers,
      canonicalOfferIds,
      canonicalIndexByOfferId,
      storeNames,
      storeVisitCostsScaled,
      maxStores,
      eligibleOfferCount: dedupedEligible.length,
      prunedOfferCount,
      excludedOffers,
      fractionalB1ByItem,
      fractionalB1Total,
      singleOfferByItem,
      singleOfferBaselineSummary: {
        feasible: allSingleOfferFeasible,
        cashTotal: allSingleOfferFeasible ? scaledMoneyToNumber(singleOfferCashSum, scaleDecimals) : null,
        cashTotalScaled: allSingleOfferFeasible ? singleOfferCashSum.toString() : null,
        storeCount: allSingleOfferFeasible ? singleOfferStoreSet.size : null,
        exceedsMaxStores:
          allSingleOfferFeasible && maxStores !== null ? singleOfferStoreSet.size > maxStores : false,
        savingsOverSingleOffer: null,
      },
      limitationNotes,
      maxNodes,
      maxMs,
      signal: request.limits?.signal,
    },
  };
}

function isBetterIncumbent(cand: IncumbentState, best: IncumbentState | null): boolean {
  if (!best) return true;
  if (cand.combinedCost !== best.combinedCost) return cand.combinedCost < best.combinedCost;
  if (cand.cashTotal !== best.cashTotal) return cand.cashTotal < best.cashTotal;
  if (cand.storeCount !== best.storeCount) return cand.storeCount < best.storeCount;
  const surCmp = cmpRational(cand.surplusNormalized, best.surplusNormalized);
  if (surCmp !== 0) return surCmp < 0;
  // Canonical order: at the first canonical offer index where counts differ, higher count wins.
  for (let i = 0; i < cand.countsByCanonical.length; i += 1) {
    if (cand.countsByCanonical[i] !== best.countsByCanonical[i]) {
      return cand.countsByCanonical[i] > best.countsByCanonical[i];
    }
  }
  return false;
}

interface SearchContext {
  state: PreparedSearchState;
  remDemand: bigint[];
  currentCounts: bigint[];
  storeUseCounts: number[];
  usedStoreCount: number;
  cashSoFar: bigint;
  visitCostSoFar: bigint;
  isLastForItem: boolean[];
  itemOfferIndices: number[][];
  best: IncumbentState | null;
  nodesVisited: number;
  startMs: number;
  stopReason: CheckoutStopReason;
}

function createSearchContext(state: PreparedSearchState): SearchContext {
  const m = state.orderedOffers.length;
  const isLastForItem = new Array<boolean>(m).fill(false);
  const itemOfferIndices: number[][] = Array.from({ length: state.demands.length }, () => []);
  for (let idx = 0; idx < m; idx += 1) {
    itemOfferIndices[state.orderedOffers[idx].itemIdx].push(idx);
  }
  for (const list of itemOfferIndices) {
    if (list.length > 0) {
      isLastForItem[list[list.length - 1]] = true;
    }
  }

  return {
    state,
    remDemand: [...state.demandInts],
    currentCounts: new Array<bigint>(m).fill(0n),
    storeUseCounts: new Array<number>(state.storeNames.length).fill(0),
    usedStoreCount: 0,
    cashSoFar: 0n,
    visitCostSoFar: 0n,
    isLastForItem,
    itemOfferIndices,
    best: null,
    nodesVisited: 0,
    startMs: Date.now(),
    stopReason: "completed",
  };
}

function computeLowerBound(ctx: SearchContext, nextOfferIdx: number): { feasible: boolean; lbCombined: bigint; lbCash: bigint } {
  const { state, remDemand, storeUseCounts, usedStoreCount, cashSoFar, visitCostSoFar, itemOfferIndices } = ctx;
  const atStoreCap = state.maxStores !== null && usedStoreCount >= state.maxStores;
  let lbCashItems = 0n;
  let extraVisitLb = 0n;

  for (let itemIdx = 0; itemIdx < state.demands.length; itemIdx += 1) {
    const rem = remDemand[itemIdx];
    if (rem <= 0n) continue;

    let needed = rem;
    let itemCashLb = 0n;
    let hasAlreadyUsedStoreOffer = false;
    let minNewStoreVisitCost: bigint | null = null;

    const indices = itemOfferIndices[itemIdx];
    for (let k = 0; k < indices.length; k += 1) {
      const idx = indices[k];
      if (idx < nextOfferIdx) continue;
      const offer = state.orderedOffers[idx];
      const storeUsed = storeUseCounts[offer.storeIdx] > 0;
      if (atStoreCap && !storeUsed) continue;

      if (storeUsed) {
        hasAlreadyUsedStoreOffer = true;
      } else {
        const vc = state.storeVisitCostsScaled[offer.storeIdx];
        if (minNewStoreVisitCost === null || vc < minNewStoreVisitCost) {
          minNewStoreVisitCost = vc;
        }
      }

      if (needed > 0n) {
        const maxOfferContent = offer.maxCount * offer.contentInt;
        if (maxOfferContent <= needed) {
          itemCashLb += offer.maxCount * offer.priceScaled;
          needed -= maxOfferContent;
        } else {
          // Only the single partial offer contributes a fractional rational term; ceiling preserves validity.
          itemCashLb += (needed * offer.priceScaled + offer.contentInt - 1n) / offer.contentInt;
          needed = 0n;
        }
      }
    }

    if (needed > 0n) {
      return { feasible: false, lbCombined: 0n, lbCash: 0n };
    }
    lbCashItems += itemCashLb;
    if (!hasAlreadyUsedStoreOffer && minNewStoreVisitCost !== null && minNewStoreVisitCost > extraVisitLb) {
      extraVisitLb = minNewStoreVisitCost;
    }
  }

  const lbCash = cashSoFar + lbCashItems;
  return {
    feasible: true,
    lbCash,
    lbCombined: lbCash + visitCostSoFar + extraVisitLb,
  };
}

function recordLeafIncumbent(ctx: SearchContext): void {
  const { state, currentCounts, storeUseCounts, usedStoreCount, cashSoFar, visitCostSoFar } = ctx;
  const acquiredInts = new Array<bigint>(state.demands.length).fill(0n);
  const countsByCanonical = new Array<bigint>(state.canonicalOfferIds.length).fill(0n);

  for (let idx = 0; idx < state.orderedOffers.length; idx += 1) {
    const count = currentCounts[idx];
    if (count <= 0n) continue;
    const offer = state.orderedOffers[idx];
    acquiredInts[offer.itemIdx] += count * offer.contentInt;
    const canonIdx = state.canonicalIndexByOfferId.get(offer.id)!;
    countsByCanonical[canonIdx] = count;
  }

  let surplusNormalized = makeRational(0n, 1n);
  for (let itemIdx = 0; itemIdx < state.demands.length; itemIdx += 1) {
    const surplusInt = acquiredInts[itemIdx] - state.demandInts[itemIdx];
    if (surplusInt < 0n) return;
    surplusNormalized = addRational(
      surplusNormalized,
      makeRational(surplusInt, state.commonDens[itemIdx]),
    );
  }
  void storeUseCounts;

  const candidate: IncumbentState = {
    combinedCost: cashSoFar + visitCostSoFar,
    cashTotal: cashSoFar,
    visitCostTotal: visitCostSoFar,
    storeCount: usedStoreCount,
    surplusNormalized,
    countsByCanonical,
    countsByOrdered: [...currentCounts],
  };

  if (isBetterIncumbent(candidate, ctx.best)) {
    ctx.best = candidate;
  }
}

function checkBudget(ctx: SearchContext): boolean {
  if (ctx.state.signal?.aborted) {
    ctx.stopReason = "cancelled";
    return false;
  }
  if (ctx.nodesVisited >= ctx.state.maxNodes) {
    ctx.stopReason = "node_limit";
    return false;
  }
  if ((ctx.nodesVisited & 127) === 0 && Date.now() - ctx.startMs >= ctx.state.maxMs) {
    ctx.stopReason = "time_limit";
    return false;
  }
  return true;
}

function runDfsSync(ctx: SearchContext, idx: number): void {
  if (ctx.stopReason !== "completed") return;
  if (!checkBudget(ctx)) return;
  ctx.nodesVisited += 1;

  const { state, remDemand, storeUseCounts, isLastForItem } = ctx;
  if (idx === state.orderedOffers.length) {
    if (remDemand.every((r) => r <= 0n)) {
      recordLeafIncumbent(ctx);
    }
    return;
  }

  const lb = computeLowerBound(ctx, idx);
  if (!lb.feasible) return;
  if (ctx.best) {
    if (lb.lbCombined > ctx.best.combinedCost) return;
    if (lb.lbCombined === ctx.best.combinedCost && lb.lbCash > ctx.best.cashTotal) return;
  }

  const offer = state.orderedOffers[idx];
  const rem = remDemand[offer.itemIdx];
  const atStoreCap = state.maxStores !== null && ctx.usedStoreCount >= state.maxStores;
  const storeUsed = storeUseCounts[offer.storeIdx] > 0;

  if (rem <= 0n || (atStoreCap && !storeUsed)) {
    ctx.currentCounts[idx] = 0n;
    runDfsSync(ctx, idx + 1);
    return;
  }

  const neededCeil = (rem + offer.contentInt - 1n) / offer.contentInt;
  const maxHere = neededCeil < offer.maxCount ? neededCeil : offer.maxCount;
  const minHere = isLastForItem[idx] ? neededCeil : 0n;
  if (minHere > offer.maxCount) return;

  for (let c = maxHere; c >= minHere; c -= 1n) {
    if (ctx.stopReason !== "completed") break;

    const addedContent = c * offer.contentInt;
    const prevRem = remDemand[offer.itemIdx];
    const nextRem = prevRem > addedContent ? prevRem - addedContent : 0n;
    const addedCash = c * offer.priceScaled;
    const openedStore = c > 0n && storeUseCounts[offer.storeIdx] === 0;

    ctx.currentCounts[idx] = c;
    remDemand[offer.itemIdx] = nextRem;
    ctx.cashSoFar += addedCash;
    if (c > 0n) {
      storeUseCounts[offer.storeIdx] += 1;
      if (openedStore) {
        ctx.usedStoreCount += 1;
        ctx.visitCostSoFar += state.storeVisitCostsScaled[offer.storeIdx];
      }
    }

    runDfsSync(ctx, idx + 1);

    if (c > 0n) {
      storeUseCounts[offer.storeIdx] -= 1;
      if (openedStore) {
        ctx.usedStoreCount -= 1;
        ctx.visitCostSoFar -= state.storeVisitCostsScaled[offer.storeIdx];
      }
    }
    ctx.cashSoFar -= addedCash;
    remDemand[offer.itemIdx] = prevRem;
    ctx.currentCounts[idx] = 0n;
  }
}

interface IterativeFrame {
  idx: number;
  nextCount: bigint;
  minCount: bigint;
  entered: boolean;
  prevRem: bigint;
  openedStore: boolean;
  addedCash: bigint;
}

function runDfsIterativeStep(
  ctx: SearchContext,
  stack: IterativeFrame[],
  budgetChunk: number,
): boolean {
  let stepCount = 0;
  while (stack.length > 0) {
    if (ctx.state.signal?.aborted) {
      ctx.stopReason = "cancelled";
      return true;
    }
    if (ctx.nodesVisited >= ctx.state.maxNodes) {
      ctx.stopReason = "node_limit";
      return true;
    }
    if (Date.now() - ctx.startMs >= ctx.state.maxMs) {
      ctx.stopReason = "time_limit";
      return true;
    }
    if (stepCount >= budgetChunk) {
      return false;
    }
    stepCount += 1;

    const frame = stack[stack.length - 1];
    const { state, remDemand, storeUseCounts, isLastForItem } = ctx;

    if (!frame.entered) {
      frame.entered = true;
      ctx.nodesVisited += 1;

      if (frame.idx === state.orderedOffers.length) {
        if (remDemand.every((r) => r <= 0n)) {
          recordLeafIncumbent(ctx);
        }
        stack.pop();
        continue;
      }

      const lb = computeLowerBound(ctx, frame.idx);
      if (!lb.feasible) {
        stack.pop();
        continue;
      }
      if (ctx.best) {
        if (lb.lbCombined > ctx.best.combinedCost) {
          stack.pop();
          continue;
        }
        if (lb.lbCombined === ctx.best.combinedCost && lb.lbCash > ctx.best.cashTotal) {
          stack.pop();
          continue;
        }
      }

      const offer = state.orderedOffers[frame.idx];
      const rem = remDemand[offer.itemIdx];
      const atStoreCap = state.maxStores !== null && ctx.usedStoreCount >= state.maxStores;
      const storeUsed = storeUseCounts[offer.storeIdx] > 0;

      if (rem <= 0n || (atStoreCap && !storeUsed)) {
        frame.nextCount = 0n;
        frame.minCount = 0n;
      } else {
        const neededCeil = (rem + offer.contentInt - 1n) / offer.contentInt;
        frame.nextCount = neededCeil < offer.maxCount ? neededCeil : offer.maxCount;
        frame.minCount = isLastForItem[frame.idx] ? neededCeil : 0n;
        if (frame.minCount > offer.maxCount) {
          stack.pop();
          continue;
        }
      }
      frame.prevRem = rem;
    } else {
      // Undo the child's application before advancing to the next count.
      const offer = state.orderedOffers[frame.idx];
      const appliedCount = frame.nextCount + 1n;
      if (appliedCount > 0n) {
        storeUseCounts[offer.storeIdx] -= 1;
        if (frame.openedStore) {
          ctx.usedStoreCount -= 1;
          ctx.visitCostSoFar -= state.storeVisitCostsScaled[offer.storeIdx];
        }
      }
      ctx.cashSoFar -= frame.addedCash;
      remDemand[offer.itemIdx] = frame.prevRem;
      ctx.currentCounts[frame.idx] = 0n;
      frame.openedStore = false;
      frame.addedCash = 0n;
    }

    if (frame.nextCount < frame.minCount) {
      stack.pop();
      continue;
    }

    const c = frame.nextCount;
    frame.nextCount -= 1n;
    const offer = state.orderedOffers[frame.idx];
    const addedContent = c * offer.contentInt;
    const nextRem = frame.prevRem > addedContent ? frame.prevRem - addedContent : 0n;
    const addedCash = c * offer.priceScaled;
    const openedStore = c > 0n && storeUseCounts[offer.storeIdx] === 0;

    frame.openedStore = openedStore;
    frame.addedCash = addedCash;
    ctx.currentCounts[frame.idx] = c;
    remDemand[offer.itemIdx] = nextRem;
    ctx.cashSoFar += addedCash;
    if (c > 0n) {
      storeUseCounts[offer.storeIdx] += 1;
      if (openedStore) {
        ctx.usedStoreCount += 1;
        ctx.visitCostSoFar += state.storeVisitCostsScaled[offer.storeIdx];
      }
    }

    stack.push({
      idx: frame.idx + 1,
      nextCount: -1n,
      minCount: 0n,
      entered: false,
      prevRem: 0n,
      openedStore: false,
      addedCash: 0n,
    });
  }

  return true;
}

function finalizeResult(ctx: SearchContext): CheckoutScenarioResult {
  const { state, best, nodesVisited, startMs, stopReason } = ctx;
  const elapsedMs = Date.now() - startMs;
  const scaleDecimals = state.scaleDecimals;

  const stats: CheckoutSolverStats = {
    eligibleOfferCount: state.eligibleOfferCount,
    prunedOfferCount: state.prunedOfferCount,
    excludedOfferCount: state.excludedOffers.length,
    distinctStoreCount: state.storeNames.length,
    nodesVisited,
    elapsedMs,
    stopReason,
  };

  if (!best) {
    const status: CheckoutSolveStatus =
      stopReason === "completed" || stopReason === "precheck_infeasible"
        ? "infeasible"
        : "unknown_timeout";

    let infeasibleReason: string | null = null;
    if (status === "infeasible") {
      if (state.maxStores !== null) {
        infeasibleReason = `No combination of eligible offers meets all target contents within ${state.maxStores} store(s) and stock caps.`;
      } else {
        infeasibleReason = "Available stock caps on eligible offers cannot meet the required contents.";
      }
    }

    return {
      schema_version: 1,
      status,
      currency: state.currency,
      referenceDate: state.referenceDate,
      moneyScaleDecimals: scaleDecimals,
      unavailableReason: null,
      infeasibleReason,
      solution: null,
      comparison: null,
      excludedOffers: state.excludedOffers,
      stats,
      limitationNotes: state.limitationNotes,
    };
  }

  const boughtOffers: CheckoutBoughtOffer[] = [];
  const boughtByItem: CheckoutBoughtOffer[][] = Array.from({ length: state.demands.length }, () => []);
  const acquiredIntByItem = new Array<bigint>(state.demands.length).fill(0n);
  const cashByItemScaled = new Array<bigint>(state.demands.length).fill(0n);
  const storesUsedSet = new Set<string>();

  for (let idx = 0; idx < state.orderedOffers.length; idx += 1) {
    const count = best.countsByOrdered[idx];
    if (count <= 0n) continue;
    const offer = state.orderedOffers[idx];
    const subtotalScaled = count * offer.priceScaled;
    const acquiredRational = mulRational(offer.contentRational, makeRational(count, 1n));

    const entry: CheckoutBoughtOffer = {
      offerId: offer.id,
      itemId: state.demands[offer.itemIdx].itemId,
      name: offer.name,
      store: offer.storeName,
      provenance: offer.provenance,
      observedOn: offer.observedOn,
      unit: offer.unit,
      quantity: offer.quantity,
      packs: offer.packs,
      count: Number(count),
      unitPriceScaled: offer.priceScaled.toString(),
      offerPrice: scaledMoneyToNumber(offer.priceScaled, scaleDecimals),
      subtotalCash: scaledMoneyToNumber(subtotalScaled, scaleDecimals),
      subtotalCashScaled: subtotalScaled.toString(),
      contentsAcquiredNormalized: rationalToNumber(acquiredRational),
      contentsAcquiredRational: serializeRational(acquiredRational),
    };

    boughtOffers.push(entry);
    boughtByItem[offer.itemIdx].push(entry);
    acquiredIntByItem[offer.itemIdx] += count * offer.contentInt;
    cashByItemScaled[offer.itemIdx] += subtotalScaled;
    storesUsedSet.add(offer.storeName);
  }

  boughtOffers.sort((a, b) => a.offerId.localeCompare(b.offerId));
  for (const list of boughtByItem) {
    list.sort((a, b) => a.offerId.localeCompare(b.offerId));
  }

  const items: CheckoutItemAllocation[] = state.demands.map((d, itemIdx) => {
    const den = state.commonDens[itemIdx];
    const acqRational = makeRational(acquiredIntByItem[itemIdx], den);
    const surplusRational = makeRational(acquiredIntByItem[itemIdx] - state.demandInts[itemIdx], den);
    const fracRational = state.fractionalB1ByItem[itemIdx];
    const single = state.singleOfferByItem[itemIdx];

    return {
      itemId: d.itemId,
      name: d.name,
      dimension: d.dimension,
      targetNormalized: rationalToNumber(d.targetRational),
      targetRational: serializeRational(d.targetRational),
      acquiredNormalized: rationalToNumber(acqRational),
      acquiredRational: serializeRational(acqRational),
      surplusNormalized: rationalToNumber(surplusRational),
      surplusRational: serializeRational(surplusRational),
      cashCost: scaledMoneyToNumber(cashByItemScaled[itemIdx], scaleDecimals),
      cashCostScaled: cashByItemScaled[itemIdx].toString(),
      fractionalB1Cost: rationalToNumber(fracRational),
      fractionalB1Rational: serializeRational(fracRational),
      singleOfferBaselineCost:
        single.feasible && single.cashScaled !== null
          ? scaledMoneyToNumber(single.cashScaled, scaleDecimals)
          : null,
      singleOfferBaselineCount: single.feasible && single.count !== null ? Number(single.count) : null,
      singleOfferBaselineOfferId: single.offer?.id ?? null,
      singleOfferBaselineStore: single.offer?.storeName ?? null,
      boughtOffers: boughtByItem[itemIdx],
    };
  });

  const cashRational = makeRational(best.cashTotal, 10n ** BigInt(scaleDecimals));
  const discretenessGapRational = subRational(cashRational, state.fractionalB1Total);

  // Detect any eligible offer with strictly lower continuous unit price whose whole-package bill exceeds chosen item cash.
  const lowerUnitPriceTraps: LowerUnitPriceTrap[] = [];
  const moneyScaleRatio = makeRational(10n ** BigInt(scaleDecimals), 1n);
  for (let itemIdx = 0; itemIdx < state.demands.length; itemIdx += 1) {
    const demand = state.demands[itemIdx];
    const chosenCashScaled = cashByItemScaled[itemIdx];
    const acqRational = makeRational(acquiredIntByItem[itemIdx], state.commonDens[itemIdx]);
    const chosenEffUnitPrice = divRational(
      makeRational(chosenCashScaled, 10n ** BigInt(scaleDecimals)),
      acqRational,
    );
    const itemOffers = state.orderedOffers.filter((o) => o.itemIdx === itemIdx);
    for (const offer of itemOffers) {
      const offerUnitCurrency = divRational(offer.unitPriceRational, moneyScaleRatio);
      if (cmpRational(offerUnitCurrency, chosenEffUnitPrice) >= 0) continue;
      const neededCount = (state.demandInts[itemIdx] + offer.contentInt - 1n) / offer.contentInt;
      if (neededCount > offer.maxCount) continue;
      const wholeBillScaled = neededCount * offer.priceScaled;
      if (wholeBillScaled > chosenCashScaled) {
        const surplusInt = neededCount * offer.contentInt - state.demandInts[itemIdx];
        lowerUnitPriceTraps.push({
          itemId: demand.itemId,
          itemName: demand.name,
          offerId: offer.id,
          offerName: offer.name,
          store: offer.storeName,
          offerUnitPricePerBase: rationalToNumber(offerUnitCurrency),
          chosenEffectiveUnitPricePerBase: rationalToNumber(chosenEffUnitPrice),
          offerSinglePackageCost: scaledMoneyToNumber(offer.priceScaled, scaleDecimals),
          offerWholePackageBill: scaledMoneyToNumber(wholeBillScaled, scaleDecimals),
          chosenItemCashCost: scaledMoneyToNumber(chosenCashScaled, scaleDecimals),
          surplusNormalized: rationalToNumber(makeRational(surplusInt, state.commonDens[itemIdx])),
          dimension: demand.dimension,
        });
      }
    }
  }

  const singleSummary = { ...state.singleOfferBaselineSummary };
  if (singleSummary.feasible && singleSummary.cashTotalScaled !== null) {
    const singleScaled = BigInt(singleSummary.cashTotalScaled);
    singleSummary.savingsOverSingleOffer = scaledMoneyToNumber(
      singleScaled - best.cashTotal,
      scaleDecimals,
    );
  }

  let granularitySummary: string;
  if (lowerUnitPriceTraps.length > 0) {
    granularitySummary =
      "A lower unit price can still raise your checkout bill when whole packages force buying extra unused contents.";
  } else if (cmpRational(discretenessGapRational, makeRational(0n, 1n)) > 0) {
    granularitySummary =
      "Whole packages cost more at the register than the theoretical fractional B1 cost because leftover contents must be paid for in full.";
  } else {
    granularitySummary =
      "Selected whole packages align cleanly with your target contents without package-rounding excess.";
  }

  const status: CheckoutSolveStatus =
    stopReason === "completed" ? "proven_optimum" : "feasible_incumbent";

  return {
    schema_version: 1,
    status,
    currency: state.currency,
    referenceDate: state.referenceDate,
    moneyScaleDecimals: scaleDecimals,
    unavailableReason: null,
    infeasibleReason: null,
    solution: {
      cashTotal: scaledMoneyToNumber(best.cashTotal, scaleDecimals),
      cashTotalScaled: best.cashTotal.toString(),
      visitCostTotal: scaledMoneyToNumber(best.visitCostTotal, scaleDecimals),
      visitCostTotalScaled: best.visitCostTotal.toString(),
      combinedObjectiveTotal: scaledMoneyToNumber(best.combinedCost, scaleDecimals),
      combinedObjectiveScaled: best.combinedCost.toString(),
      storeCount: best.storeCount,
      storesUsed: [...storesUsedSet].sort(),
      totalSurplusNormalized: rationalToNumber(best.surplusNormalized),
      totalSurplusRational: serializeRational(best.surplusNormalized),
      items,
      boughtOffers,
    },
    comparison: {
      fractionalB1Cost: rationalToNumber(state.fractionalB1Total),
      fractionalB1Rational: serializeRational(state.fractionalB1Total),
      discretenessGapOverFractional: rationalToNumber(discretenessGapRational),
      discretenessGapRational: serializeRational(discretenessGapRational),
      singleOfferBaseline: singleSummary,
      lowerUnitPriceTraps,
      granularitySummary,
    },
    excludedOffers: state.excludedOffers,
    stats,
    limitationNotes: state.limitationNotes,
  };
}

export function solveCheckoutPlan(request: CheckoutScenarioRequest): CheckoutScenarioResult {
  const prepared = prepareScenario(request);
  if (!prepared.ok) return prepared.result;

  const ctx = createSearchContext(prepared.state);
  // Precheck item capacity before DFS so unconstrained impossible stock returns infeasible immediately.
  const initialLb = computeLowerBound(ctx, 0);
  if (!initialLb.feasible) {
    ctx.stopReason = "precheck_infeasible";
    return finalizeResult(ctx);
  }

  runDfsSync(ctx, 0);
  return finalizeResult(ctx);
}

export async function solveCheckoutPlanAsync(
  request: CheckoutScenarioRequest,
  chunkNodes = 2_500,
): Promise<CheckoutScenarioResult> {
  const prepared = prepareScenario(request);
  if (!prepared.ok) return prepared.result;

  const ctx = createSearchContext(prepared.state);
  const initialLb = computeLowerBound(ctx, 0);
  if (!initialLb.feasible) {
    ctx.stopReason = "precheck_infeasible";
    return finalizeResult(ctx);
  }

  const stack: IterativeFrame[] = [
    {
      idx: 0,
      nextCount: -1n,
      minCount: 0n,
      entered: false,
      prevRem: 0n,
      openedStore: false,
      addedCash: 0n,
    },
  ];

  while (stack.length > 0) {
    const done = runDfsIterativeStep(ctx, stack, Math.max(1, chunkNodes));
    if (done) break;
    await new Promise<void>((resolve) => {
      setTimeout(resolve, 0);
    });
  }

  return finalizeResult(ctx);
}

export function demandFromPriceBookEntry(
  entry: PriceBookEntry,
  itemId: string,
  referenceOffers = 1,
): CheckoutDemandItem | null {
  if (!entry || !isUnitValid(entry.unit)) return null;
  if (!Number.isInteger(entry.packs) || entry.packs < 1) return null;
  const qty = parsePositiveDecimalToRational(entry.quantity);
  const ref = parsePositiveDecimalToRational(referenceOffers);
  if (!qty || !ref) return null;

  const spec = EXACT_UNIT_FACTORS[entry.unit];
  if (spec.integerOnly) {
    const total = mulRational(mulRational(qty, makeRational(BigInt(entry.packs), 1n)), ref);
    if (total.den !== 1n) return null;
    return {
      itemId,
      name: entry.name,
      barcode: entry.barcode,
      dimension: spec.dimension,
      targetQuantity: total.num.toString(),
      targetUnit: entry.unit,
      sourceLabel: `Price book (${entry.purchased_on})`,
    };
  }

  const totalNormalized = mulRational(
    mulRational(mulRational(qty, makeRational(BigInt(entry.packs), 1n)), ref),
    spec.factor,
  );
  // Express exact target in base dimension unit when exact finite decimal, else convert via rational multiplication.
  const exactInEntryUnit = mulRational(mulRational(qty, makeRational(BigInt(entry.packs), 1n)), ref);
  const numStr = rationalToExactDecimalString(exactInEntryUnit);
  if (numStr !== null) {
    return {
      itemId,
      name: entry.name,
      barcode: entry.barcode,
      dimension: spec.dimension,
      targetQuantity: numStr,
      targetUnit: entry.unit,
      sourceLabel: `Price book (${entry.purchased_on})`,
    };
  }
  const baseStr = rationalToExactDecimalString(totalNormalized);
  if (baseStr === null) return null;
  return {
    itemId,
    name: entry.name,
    barcode: entry.barcode,
    dimension: spec.dimension,
    targetQuantity: baseStr,
    targetUnit: spec.dimension,
    sourceLabel: `Price book (${entry.purchased_on})`,
  };
}

function rationalToExactDecimalString(r: Rational): string | null {
  if (r.num === 0n) return "0";
  let d = r.den;
  let twos = 0;
  let fives = 0;
  while (d % 2n === 0n) {
    d /= 2n;
    twos += 1;
  }
  while (d % 5n === 0n) {
    d /= 5n;
    fives += 1;
  }
  if (d !== 1n) return null;
  const decimals = Math.max(twos, fives);
  if (decimals > 24) return null;
  const mult = 2n ** BigInt(decimals - twos) * 5n ** BigInt(decimals - fives);
  const scaled = absBigInt(r.num) * mult;
  if (decimals === 0) return scaled.toString();
  const padded = scaled.toString().padStart(decimals + 1, "0");
  const split = padded.length - decimals;
  const trimmedFrac = padded.slice(split).replace(/0+$/, "");
  return trimmedFrac.length > 0 ? `${padded.slice(0, split)}.${trimmedFrac}` : padded.slice(0, split);
}

export function offerFromPriceBookEntry(
  entry: PriceBookEntry,
  itemId: string,
  comparability: OfferComparabilityEvidence,
  maxCount: number | null = null,
): CheckoutOfferInput {
  return {
    id: `pb-${entry.id}`,
    itemId,
    name: entry.name,
    barcode: entry.barcode,
    store: entry.store,
    currency: entry.currency,
    price: entry.price,
    quantity: entry.quantity,
    unit: entry.unit,
    packs: entry.packs,
    observedOn: entry.purchased_on,
    provenance: "user_price_book",
    comparability,
    maxCount,
    contentsConfirmed: true,
  };
}

export function offerFromPublicObservation(
  row: RealPrice,
  itemId: string,
  comparability: OfferComparabilityEvidence,
  userConfirmedContents?: { quantity: number | string; unit: ShoppingUnit; packs: number } | null,
  maxCount: number | null = null,
): CheckoutOfferInput {
  const autoQty = observationQuantity(row);
  const hasExplicitBasis = row.price_basis === "kg" || row.price_basis === "l" || row.price_basis === "unit";
  const confirmed = Boolean(userConfirmedContents);

  return {
    id: `op-${row.id}`,
    itemId,
    name: row.name,
    barcode: row.barcode,
    store: row.store?.trim() ?? "",
    currency: row.currency,
    price: row.price,
    quantity: userConfirmedContents
      ? userConfirmedContents.quantity
      : hasExplicitBasis
        ? autoQty.quantity
        : "",
    unit: userConfirmedContents ? userConfirmedContents.unit : autoQty.unit,
    packs: userConfirmedContents ? userConfirmedContents.packs : 1,
    observedOn: row.observed_at.slice(0, 10),
    provenance: "public_observation",
    comparability,
    maxCount,
    priceBasis: row.price_basis,
    contentsConfirmed: hasExplicitBasis ? true : confirmed,
  };
}
