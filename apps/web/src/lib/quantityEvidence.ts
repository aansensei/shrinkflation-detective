import canonicalRegistry from "../data/quantity_evidence.v1.json" with { type: "json" };

export const EVIDENCE_UNITS = [
  "g",
  "kg",
  "oz",
  "lb",
  "ml",
  "l",
  "us_fl_oz",
  "ambiguous_fl_oz",
  "count",
  "ct",
  "sheet",
  "roll",
] as const;

export type QuantityEvidenceUnit = (typeof EVIDENCE_UNITS)[number];
export type QuantityEvidenceDimension = "g" | "ml" | "ct" | "sheet" | "roll";
export type PeriodPrecision = "exact_date" | "month" | "year" | "unknown";
export type ReviewStatus = "prior_manual_review" | "fresh_source_checked" | "structural_only";
export type RetailerScope = "named_retailer" | "unknown_retailer";

const UNIT_TABLE: Record<
  QuantityEvidenceUnit,
  { dimension: QuantityEvidenceDimension | null; factor: number | null; wholeOnly: boolean }
> = {
  g: { dimension: "g", factor: 1, wholeOnly: false },
  kg: { dimension: "g", factor: 1000, wholeOnly: false },
  oz: { dimension: "g", factor: 28.349523125, wholeOnly: false },
  lb: { dimension: "g", factor: 453.59237, wholeOnly: false },
  ml: { dimension: "ml", factor: 1, wholeOnly: false },
  l: { dimension: "ml", factor: 1000, wholeOnly: false },
  us_fl_oz: { dimension: "ml", factor: 29.5735295625, wholeOnly: false },
  ambiguous_fl_oz: { dimension: null, factor: null, wholeOnly: false },
  count: { dimension: "ct", factor: 1, wholeOnly: true },
  ct: { dimension: "ct", factor: 1, wholeOnly: true },
  sheet: { dimension: "sheet", factor: 1, wholeOnly: true },
  roll: { dimension: "roll", factor: 1, wholeOnly: true },
};

export interface ReportedPeriod {
  precision: PeriodPrecision;
  value: string | null;
}

export interface EvaluatedEvidenceSide {
  rawQuantityLabel: string;
  quantity: number;
  unit: QuantityEvidenceUnit;
  packs: number;
  dimension: QuantityEvidenceDimension | null;
  totalNormalized: number | null;
  price: number | null;
  currency: string | null;
  unitPriceBasis: number | null;
  unitPrice: number | null;
  observedPeriod: ReportedPeriod;
}

export interface HistoricalComparisonOutcome {
  status: "ready" | "not_ready";
  reasons: string[];
  dimension: QuantityEvidenceDimension | null;
  currency: string | null;
  unitPriceBasis: number | null;
  quantityChangePct: number | null;
  shelfPriceChangePct: number | null;
  unitCostChangePct: number | null;
}

export interface ExactObservationJoinOutcome {
  status: "eligible" | "blocked";
  reasons: string[];
}

export interface EvaluatedQuantityEvidenceCase {
  id: string;
  product: {
    name: string;
    brand: string;
    variant: string | null;
    market: string;
    barcode: string | null;
    barcodeConfirmed: boolean;
    retailer: string | null;
    retailerScope: RetailerScope;
    locationId: number | null;
  };
  presentation?: {
    shape: "pouch" | "box" | "jar" | "tissue" | "bottle";
    illustration: "chips" | "tea" | "spread" | "biscuits" | "wipes" | "detergent";
  };
  declaredOrder: "before_then_after";
  before: EvaluatedEvidenceSide;
  after: EvaluatedEvidenceSide;
  source: {
    publisher: string;
    url: string;
    locator: string;
    published: ReportedPeriod;
    availableAt: string | null;
  };
  review: {
    status: ReviewStatus;
    reviewedOn: string;
    verifiedClaims: string[];
  };
  eligibility: {
    historicalComparison: HistoricalComparisonOutcome;
    exactObservationJoin: ExactObservationJoinOutcome;
    pointInTimeAvailability: {
      hasAvailableAt: boolean;
      availableAt: string | null;
    };
  };
}

export interface ValidatedQuantityEvidenceRegistry {
  schemaVersion: 1;
  registryKind: string;
  isSynthetic: boolean;
  caseCount: number;
  historicalReadyCount: number;
  exactJoinEligibleCount: number;
  cases: EvaluatedQuantityEvidenceCase[];
}

export interface PublicSeriesLike {
  id: string;
  barcode: string;
  store: string | null;
  currency: string;
  country: string;
  location_id: number;
  price_basis: string;
  points: readonly { observed_at: string; price?: string }[];
}

export interface MatchedSeriesEvidence {
  seriesId: string;
  barcode: string;
  store: string;
  currency: string;
  caseId: string;
  beforeDate: string;
  afterDate: string;
  dimension: QuantityEvidenceDimension;
  beforeTotalNormalized: number;
  afterTotalNormalized: number;
  sourceAvailableAt: string | null;
}

export interface EvidenceHistoryMatchResult {
  evaluatedSeriesCount: number;
  eligibleCaseCount: number;
  matchedSeriesCount: number;
  matchedPairCount: number;
  unmatchedSeriesCount: number;
  conflictCount: number;
  matchedSeries: MatchedSeriesEvidence[];
  conflicts: { seriesId: string; barcode: string; conflictingDates: string[]; caseIds: string[] }[];
  blockedCases: { caseId: string; reasons: string[] }[];
}

const ID_RE = /^[a-z0-9][a-z0-9_-]{1,79}$/;
const BARCODE_RE = /^\d{1,32}$/;
const CURRENCY_RE = /^[A-Z]{3}$/;
const MARKET_RE = /^[A-Z]{2,8}$/;
const EXACT_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const MONTH_RE = /^\d{4}-\d{2}$/;
const YEAR_RE = /^\d{4}$/;
const CONTROL_RE = /[\u0000-\u001f\u007f]/;

function assertSafeText(value: unknown, required: boolean, maxLen: number, label: string): string | null {
  if (value === null || value === undefined) {
    if (required) throw new Error(`${label} is required`);
    return null;
  }
  if (typeof value !== "string") throw new Error(`${label} must be a string`);
  if (CONTROL_RE.test(value)) throw new Error(`${label} contains control characters`);
  const cleaned = value.trim();
  if (required && cleaned.length === 0) throw new Error(`${label} cannot be blank`);
  if (cleaned.length > maxLen) throw new Error(`${label} exceeds ${maxLen} characters`);
  return cleaned.length > 0 ? cleaned : null;
}

function parsePositiveNumber(value: unknown, label: string): number {
  if (typeof value === "boolean" || value === null || value === undefined) {
    throw new Error(`${label} must be a positive finite number`);
  }
  if (typeof value === "string" && !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value.trim())) {
    throw new Error(`${label} must use decimal notation`);
  }
  const num = typeof value === "number" ? value : typeof value === "string" ? Number(value.trim()) : Number.NaN;
  if (!Number.isFinite(num) || num <= 0) {
    throw new Error(`${label} must be finite and strictly positive`);
  }
  return num;
}

function isRealCalendarDate(iso: string): boolean {
  if (!EXACT_DATE_RE.test(iso)) return false;
  const parsed = new Date(`${iso}T00:00:00Z`);
  return (
    Number.isFinite(parsed.getTime()) &&
    parsed.getUTCFullYear() >= 1900 &&
    parsed.toISOString().slice(0, 10) === iso
  );
}

function validatePeriod(raw: unknown, label: string): ReportedPeriod {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new Error(`${label} must be an object`);
  }
  const obj = raw as Record<string, unknown>;
  const precision = obj.precision;
  const value = obj.value;
  if (
    precision !== "exact_date" &&
    precision !== "month" &&
    precision !== "year" &&
    precision !== "unknown"
  ) {
    throw new Error(`${label}.precision is invalid`);
  }
  if (precision === "unknown") {
    if (value !== null) throw new Error(`${label}.value must be null when precision is unknown`);
    return { precision: "unknown", value: null };
  }
  if (typeof value !== "string") throw new Error(`${label}.value must be a string`);
  const cleaned = value.trim();
  if (precision === "exact_date") {
    if (!isRealCalendarDate(cleaned)) throw new Error(`${label}.value is not a valid YYYY-MM-DD date`);
  } else if (precision === "month") {
    if (!MONTH_RE.test(cleaned)) throw new Error(`${label}.value must be YYYY-MM`);
    const y = Number(cleaned.slice(0, 4));
    const m = Number(cleaned.slice(5, 7));
    if (y < 1900 || m < 1 || m > 12) throw new Error(`${label}.value has invalid year/month`);
  } else if (precision === "year") {
    if (!YEAR_RE.test(cleaned) || Number(cleaned) < 1900) {
      throw new Error(`${label}.value must be a 4-digit year >= 1900`);
    }
  }
  return { precision, value: cleaned };
}

function periodBounds(period: ReportedPeriod): [string, string] | null {
  if (period.precision === "unknown" || !period.value) return null;
  if (period.precision === "exact_date") return [period.value, period.value];
  if (period.precision === "month") {
    const y = Number(period.value.slice(0, 4));
    const m = Number(period.value.slice(5, 7));
    const lastDay = new Date(Date.UTC(y, m, 0)).getUTCDate();
    return [`${period.value}-01`, `${period.value}-${String(lastDay).padStart(2, "0")}`];
  }
  return [`${period.value}-01-01`, `${period.value}-12-31`];
}

function checkTemporalConsistency(before: ReportedPeriod, after: ReportedPeriod): void {
  const b = periodBounds(before);
  const a = periodBounds(after);
  if (!b || !a) return;
  if (before.precision === "exact_date" && after.precision === "exact_date") {
    if (b[0] >= a[0]) {
      throw new Error(`Contradictory exact dates: before (${b[0]}) must precede after (${a[0]})`);
    }
  } else if (b[0] > a[1]) {
    throw new Error(`Contradictory temporal periods: before (${before.value}) follows after (${after.value})`);
  }
}

function validateHttpsUrl(value: unknown, label: string): string {
  const text = assertSafeText(value, true, 500, label);
  if (!text) throw new Error(`${label} is required`);
  let parsed: URL;
  try {
    parsed = new URL(text);
  } catch {
    throw new Error(`${label} is not a valid URL`);
  }
  if (parsed.protocol !== "https:" || !parsed.hostname || parsed.username || parsed.password) {
    throw new Error(`${label} must be a safe HTTPS URL`);
  }
  return text;
}

function validateSide(raw: unknown, label: string): EvaluatedEvidenceSide {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new Error(`${label} must be an object`);
  }
  const obj = raw as Record<string, unknown>;
  const rawQuantityLabel = assertSafeText(obj.raw_quantity_label, true, 120, `${label}.raw_quantity_label`)!;
  const unit = obj.unit;
  if (typeof unit !== "string" || !Object.hasOwn(UNIT_TABLE, unit)) {
    throw new Error(`${label}.unit is unsupported`);
  }
  const typedUnit = unit as QuantityEvidenceUnit;
  const spec = UNIT_TABLE[typedUnit];
  const quantity = parsePositiveNumber(obj.quantity, `${label}.quantity`);
  if (spec.wholeOnly && !Number.isInteger(quantity)) {
    throw new Error(`${label}.quantity must be a whole number for unit ${unit}`);
  }
  const packsRaw = obj.packs === undefined ? 1 : obj.packs;
  if (typeof packsRaw !== "number" || !Number.isInteger(packsRaw) || packsRaw < 1 || packsRaw > 10000) {
    throw new Error(`${label}.packs must be an integer between 1 and 10000`);
  }

  let price: number | null = null;
  let currency: string | null = null;
  if (obj.price !== null && obj.price !== undefined && obj.currency !== null && obj.currency !== undefined) {
    price = parsePositiveNumber(obj.price, `${label}.price`);
    if (typeof obj.currency !== "string" || !CURRENCY_RE.test(obj.currency)) {
      throw new Error(`${label}.currency must be a 3-letter uppercase code`);
    }
    currency = obj.currency;
  } else if (
    (obj.price !== null && obj.price !== undefined) ||
    (obj.currency !== null && obj.currency !== undefined)
  ) {
    throw new Error(`${label}.price and ${label}.currency must both be set or both be null`);
  }

  const observedPeriod = validatePeriod(obj.observed_period, `${label}.observed_period`);
  const totalNormalized = spec.factor !== null ? quantity * packsRaw * spec.factor : null;
  if (totalNormalized !== null && (!Number.isFinite(totalNormalized) || totalNormalized <= 0)) {
    throw new Error(`${label} exceeds supported numeric precision`);
  }
  const unitPriceBasis =
    spec.dimension === "g" || spec.dimension === "ml" ? 100 : spec.dimension !== null ? 1 : null;
  const unitPrice =
    price !== null && totalNormalized !== null && unitPriceBasis !== null
      ? (price / totalNormalized) * unitPriceBasis
      : null;
  if (unitPrice !== null && (!Number.isFinite(unitPrice) || unitPrice <= 0)) {
    throw new Error(`${label} unit price exceeds supported numeric precision`);
  }

  return {
    rawQuantityLabel,
    quantity,
    unit: typedUnit,
    packs: packsRaw,
    dimension: spec.dimension,
    totalNormalized,
    price,
    currency,
    unitPriceBasis,
    unitPrice,
    observedPeriod,
  };
}

export function evaluateQuantityEvidenceCase(raw: unknown): EvaluatedQuantityEvidenceCase {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new Error("Case must be an object");
  }
  const obj = raw as Record<string, unknown>;
  const id = obj.id;
  if (typeof id !== "string" || !ID_RE.test(id)) {
    throw new Error(`Invalid case id: ${String(id)}`);
  }

  const productRaw = obj.product as Record<string, unknown> | undefined;
  if (!productRaw || typeof productRaw !== "object" || Array.isArray(productRaw)) {
    throw new Error(`${id}: product must be an object`);
  }
  const name = assertSafeText(productRaw.name, true, 160, `${id}.product.name`)!;
  const brand = assertSafeText(productRaw.brand, true, 120, `${id}.product.brand`)!;
  const variant = assertSafeText(productRaw.variant, false, 120, `${id}.product.variant`);
  const market = productRaw.market;
  if (typeof market !== "string" || !MARKET_RE.test(market)) {
    throw new Error(`${id}: product.market must be uppercase letters`);
  }
  const barcodeRaw = productRaw.barcode;
  const barcodeConfirmed = productRaw.barcode_confirmed;
  if (typeof barcodeConfirmed !== "boolean") {
    throw new Error(`${id}: product.barcode_confirmed must be boolean`);
  }
  let barcode: string | null = null;
  if (barcodeRaw === null || barcodeRaw === undefined) {
    if (barcodeConfirmed) throw new Error(`${id}: barcode_confirmed cannot be true without barcode`);
  } else if (typeof barcodeRaw === "string" && BARCODE_RE.test(barcodeRaw)) {
    barcode = barcodeRaw;
  } else {
    throw new Error(`${id}: product.barcode must contain digits only`);
  }

  const retailer = assertSafeText(productRaw.retailer, false, 120, `${id}.product.retailer`);
  const retailerScope = productRaw.retailer_scope;
  if (retailerScope !== "named_retailer" && retailerScope !== "unknown_retailer") {
    throw new Error(`${id}: invalid retailer_scope`);
  }
  if (retailerScope === "named_retailer" && !retailer) {
    throw new Error(`${id}: named_retailer requires retailer name`);
  }
  if (retailerScope === "unknown_retailer" && retailer) {
    throw new Error(`${id}: unknown_retailer must have retailer=null`);
  }

  const declaredOrder = obj.declared_order ?? "before_then_after";
  if (declaredOrder !== "before_then_after") {
    throw new Error(`${id}: unsupported declared_order`);
  }

  const before = validateSide(obj.before, `${id}.before`);
  const after = validateSide(obj.after, `${id}.after`);
  checkTemporalConsistency(before.observedPeriod, after.observedPeriod);

  const sourceRaw = obj.source as Record<string, unknown> | undefined;
  if (!sourceRaw || typeof sourceRaw !== "object" || Array.isArray(sourceRaw)) {
    throw new Error(`${id}: source must be an object`);
  }
  const publisher = assertSafeText(sourceRaw.publisher, true, 160, `${id}.source.publisher`)!;
  const url = validateHttpsUrl(sourceRaw.url, `${id}.source.url`);
  const locator = assertSafeText(sourceRaw.locator, true, 240, `${id}.source.locator`)!;
  const published = validatePeriod(sourceRaw.published, `${id}.source.published`);
  let availableAt: string | null = null;
  if (sourceRaw.available_at !== null && sourceRaw.available_at !== undefined) {
    if (
      typeof sourceRaw.available_at !== "string" ||
      !/(Z|[+-]\d{2}:\d{2})$/.test(sourceRaw.available_at.trim()) ||
      !Number.isFinite(Date.parse(sourceRaw.available_at))
    ) {
      throw new Error(`${id}: source.available_at must be timezone-aware ISO-8601`);
    }
    availableAt = sourceRaw.available_at.trim();
  }

  const reviewRaw = obj.review as Record<string, unknown> | undefined;
  if (!reviewRaw || typeof reviewRaw !== "object" || Array.isArray(reviewRaw)) {
    throw new Error(`${id}: review must be an object`);
  }
  const reviewStatus = reviewRaw.status;
  if (
    reviewStatus !== "prior_manual_review" &&
    reviewStatus !== "fresh_source_checked" &&
    reviewStatus !== "structural_only"
  ) {
    throw new Error(`${id}: invalid review.status`);
  }
  const reviewedOn = assertSafeText(reviewRaw.reviewed_on, true, 32, `${id}.review.reviewed_on`)!;
  if (!isRealCalendarDate(reviewedOn)) {
    throw new Error(`${id}: review.reviewed_on must be YYYY-MM-DD`);
  }
  if (
    !Array.isArray(reviewRaw.verified_claims) ||
    reviewRaw.verified_claims.length === 0 ||
    !reviewRaw.verified_claims.every((item) => typeof item === "string" && item.trim().length > 0)
  ) {
    throw new Error(`${id}: review.verified_claims must be a non-empty string list`);
  }

  const histReasons: string[] = [];
  if (before.unit === "ambiguous_fl_oz" || after.unit === "ambiguous_fl_oz") {
    histReasons.push("ambiguous_fluid_ounce");
  } else if (before.dimension !== after.dimension) {
    histReasons.push("incompatible_dimension");
  }
  if (before.price === null || after.price === null) {
    histReasons.push("missing_price_pair");
  } else if (before.currency !== after.currency) {
    histReasons.push("different_currency");
  }

  const historicalComparison: HistoricalComparisonOutcome =
    histReasons.length === 0 &&
    before.totalNormalized !== null &&
    after.totalNormalized !== null &&
    before.price !== null &&
    after.price !== null
      ? {
          status: "ready",
          reasons: [],
          dimension: before.dimension,
          currency: before.currency,
          unitPriceBasis: before.unitPriceBasis,
          quantityChangePct: (after.totalNormalized / before.totalNormalized - 1) * 100,
          shelfPriceChangePct: (after.price / before.price - 1) * 100,
          unitCostChangePct:
            ((after.price / after.totalNormalized) / (before.price / before.totalNormalized) - 1) * 100,
        }
      : {
          status: "not_ready",
          reasons: histReasons,
          dimension: before.dimension === after.dimension ? before.dimension : null,
          currency: before.currency === after.currency ? before.currency : null,
          unitPriceBasis: null,
          quantityChangePct: null,
          shelfPriceChangePct: null,
          unitCostChangePct: null,
        };

  if (historicalComparison.status === "ready" &&
    ![historicalComparison.quantityChangePct, historicalComparison.shelfPriceChangePct,
      historicalComparison.unitCostChangePct].every(value => value !== null && Number.isFinite(value))) {
    throw new Error("Comparison exceeds supported numeric precision");
  }
  const joinReasons: string[] = [];
  const locationId = productRaw.location_id ?? null;
  if (locationId !== null && (typeof locationId !== "number" || !Number.isInteger(locationId) || locationId < 1)) {
    throw new Error(`${id}: product.location_id must be a positive integer or null`);
  }
  if (!barcodeConfirmed || !barcode) joinReasons.push("unconfirmed_barcode");
  if (retailerScope !== "named_retailer" || !retailer) joinReasons.push("unknown_retailer");
  if (locationId === null) joinReasons.push("unknown_location");
  if (before.observedPeriod.precision !== "exact_date") joinReasons.push("missing_exact_before_date");
  if (after.observedPeriod.precision !== "exact_date") joinReasons.push("missing_exact_after_date");
  if (before.unit === "ambiguous_fl_oz" || after.unit === "ambiguous_fl_oz") {
    joinReasons.push("ambiguous_fluid_ounce");
  } else if (before.dimension !== after.dimension) {
    joinReasons.push("incompatible_dimension");
  }
  if (before.currency && after.currency && before.currency !== after.currency) {
    joinReasons.push("different_currency");
  }
  if (before.price === null || after.price === null) joinReasons.push("missing_price_pair");

  const evaluated: EvaluatedQuantityEvidenceCase = {
    id,
    product: {
      name,
      brand,
      variant,
      market,
      barcode,
      barcodeConfirmed,
      retailer,
      retailerScope,
      locationId,
    },
    declaredOrder: "before_then_after",
    before,
    after,
    source: {
      publisher,
      url,
      locator,
      published,
      availableAt,
    },
    review: {
      status: reviewStatus,
      reviewedOn,
      verifiedClaims: [...reviewRaw.verified_claims],
    },
    eligibility: {
      historicalComparison,
      exactObservationJoin: {
        status: joinReasons.length === 0 ? "eligible" : "blocked",
        reasons: joinReasons,
      },
      pointInTimeAvailability: {
        hasAvailableAt: availableAt !== null,
        availableAt,
      },
    },
  };

  if (obj.presentation && typeof obj.presentation === "object" && !Array.isArray(obj.presentation)) {
    const pres = obj.presentation as Record<string, unknown>;
    if (typeof pres.shape === "string" && typeof pres.illustration === "string") {
      evaluated.presentation = {
        shape: pres.shape as NonNullable<EvaluatedQuantityEvidenceCase["presentation"]>["shape"],
        illustration: pres.illustration as NonNullable<
          EvaluatedQuantityEvidenceCase["presentation"]
        >["illustration"],
      };
    }
  }
  return evaluated;
}

export function validateQuantityEvidenceRegistry(payload: unknown): ValidatedQuantityEvidenceRegistry {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    throw new Error("Quantity evidence registry must be an object");
  }
  const obj = payload as Record<string, unknown>;
  if (obj.schema_version !== 1) {
    throw new Error("Quantity evidence registry schema_version must be 1");
  }
  if (typeof obj.is_synthetic !== "boolean") {
    throw new Error("Quantity evidence registry is_synthetic must be boolean");
  }
  if (!Array.isArray(obj.cases) || obj.cases.length === 0) {
    throw new Error("Quantity evidence registry cases must be a non-empty list");
  }
  const seen = new Set<string>();
  const cases = obj.cases.map((entry) => {
    const evaluated = evaluateQuantityEvidenceCase(entry);
    if (!obj.is_synthetic && evaluated.review.status === "structural_only") {
      evaluated.eligibility.exactObservationJoin.status = "blocked";
      evaluated.eligibility.exactObservationJoin.reasons.push("unreviewed_evidence");
    }
    if (seen.has(evaluated.id)) {
      throw new Error(`Duplicate quantity evidence case id: ${evaluated.id}`);
    }
    seen.add(evaluated.id);
    return evaluated;
  });

  return {
    schemaVersion: 1,
    registryKind:
      typeof obj.registry_kind === "string"
        ? obj.registry_kind
        : "curated_historical_quantity_evidence",
    isSynthetic: obj.is_synthetic,
    caseCount: cases.length,
    historicalReadyCount: cases.filter((c) => c.eligibility.historicalComparison.status === "ready").length,
    exactJoinEligibleCount: cases.filter((c) => c.eligibility.exactObservationJoin.status === "eligible").length,
    cases,
  };
}

let cachedCanonical: ValidatedQuantityEvidenceRegistry | null = null;

export function loadCanonicalQuantityEvidence(): ValidatedQuantityEvidenceRegistry {
  if (!cachedCanonical) {
    cachedCanonical = validateQuantityEvidenceRegistry(canonicalRegistry);
    if (cachedCanonical.isSynthetic) throw new Error("The public registry cannot be synthetic");
  }
  return cachedCanonical;
}

function normStore(value: string | null | undefined): string {
  return (value ?? "").trim().toLowerCase().replace(/\s+/g, " ");
}

export function matchQuantityEvidenceToSeries(
  registry: ValidatedQuantityEvidenceRegistry,
  seriesList: readonly PublicSeriesLike[],
  options: { allowSynthetic?: boolean } = {},
): EvidenceHistoryMatchResult {
  if (registry.isSynthetic && !options.allowSynthetic) {
    throw new Error("Synthetic quantity evidence fixtures cannot match real public histories");
  }
  const blockedCases: { caseId: string; reasons: string[] }[] = [];
  const eligibleCases: EvaluatedQuantityEvidenceCase[] = [];

  for (const item of registry.cases) {
    if (item.eligibility.exactObservationJoin.status === "eligible") {
      eligibleCases.push(item);
    } else {
      blockedCases.push({
        caseId: item.id,
        reasons: [...item.eligibility.exactObservationJoin.reasons],
      });
    }
  }

  const byIdentity = new Map<string, EvaluatedQuantityEvidenceCase[]>();
  for (const item of eligibleCases) {
    const key = JSON.stringify([item.product.barcode, normStore(item.product.retailer)]);
    const bucket = byIdentity.get(key);
    if (bucket) bucket.push(item);
    else byIdentity.set(key, [item]);
  }

  const matchedSeries: MatchedSeriesEvidence[] = [];
  const conflicts: { seriesId: string; barcode: string; conflictingDates: string[]; caseIds: string[] }[] = [];
  const matchedIds = new Set<string>();

  for (const series of seriesList) {
    const barcode = (series.barcode ?? "").trim();
    const storeKey = normStore(series.store);
    if (!barcode || !storeKey) continue;
    const candidates = byIdentity.get(JSON.stringify([barcode, storeKey]));
    if (!candidates || candidates.length === 0) continue;

    const observedDates = new Set(series.points.map((pt) => pt.observed_at));
    const perDate = new Map<string, Set<string>>();
    const validMatches: EvaluatedQuantityEvidenceCase[] = [];

    for (const item of [...candidates].sort((a, b) => a.id.localeCompare(b.id))) {
      const market = item.product.market === "UK" ? "GB" : item.product.market;
      const country = series.country === "UK" ? "GB" : series.country;
      if (market !== country || item.product.locationId !== series.location_id || series.price_basis !== "package") continue;
      if (item.before.currency && item.before.currency !== series.currency) continue;
      const bDate = item.before.observedPeriod.value;
      const aDate = item.after.observedPeriod.value;
      if (!bDate || !aDate || !observedDates.has(bDate) || !observedDates.has(aDate)) continue;
      const pricesAgree = ([[item.before, bDate], [item.after, aDate]] as const).every(([side, day]) => {
        const prices = series.points.filter((pt) => pt.observed_at === day);
        return side.price !== null && prices.length > 0 && prices.every((pt) => {
          try { return parsePositiveNumber(pt.price, "history.price") === side.price; }
          catch { return false; }
        });
      });
      if (!pricesAgree) continue;
      if (item.before.dimension === null || item.before.totalNormalized === null || item.after.totalNormalized === null) {
        continue;
      }
      const addSig = (d: string, sig: string) => {
        const set = perDate.get(d) ?? new Set<string>();
        set.add(sig);
        perDate.set(d, set);
      };
      addSig(bDate, `${item.before.dimension}:${item.before.totalNormalized}`);
      addSig(aDate, `${item.after.dimension}:${item.after.totalNormalized}`);
      validMatches.push(item);
    }

    if (validMatches.length === 0) continue;

    const conflictDates = [...perDate.entries()]
      .filter(([, sigs]) => sigs.size > 1)
      .map(([d]) => d)
      .sort();
    if (conflictDates.length > 0) {
      conflicts.push({
        seriesId: series.id,
        barcode,
        conflictingDates: conflictDates,
        caseIds: validMatches.map((c) => c.id),
      });
      continue;
    }

    const seenSig = new Set<string>();
    for (const item of validMatches) {
      const bDate = item.before.observedPeriod.value!;
      const aDate = item.after.observedPeriod.value!;
      const sig = `${bDate}|${aDate}|${item.before.dimension}|${item.before.totalNormalized}|${item.after.totalNormalized}`;
      if (seenSig.has(sig)) continue;
      seenSig.add(sig);
      matchedIds.add(series.id);
      matchedSeries.push({
        seriesId: series.id,
        barcode,
        store: series.store ?? item.product.retailer ?? "",
        currency: series.currency,
        caseId: item.id,
        beforeDate: bDate,
        afterDate: aDate,
        dimension: item.before.dimension!,
        beforeTotalNormalized: item.before.totalNormalized!,
        afterTotalNormalized: item.after.totalNormalized!,
        sourceAvailableAt: item.source.availableAt,
      });
    }
  }

  return {
    evaluatedSeriesCount: seriesList.length,
    eligibleCaseCount: eligibleCases.length,
    matchedSeriesCount: matchedIds.size,
    matchedPairCount: matchedSeries.length,
    unmatchedSeriesCount: seriesList.length - matchedIds.size,
    conflictCount: conflicts.length,
    matchedSeries,
    conflicts,
    blockedCases,
  };
}
