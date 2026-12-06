export const SHOPPING_UNITS = ["g", "kg", "oz", "lb", "ml", "l", "fl_oz", "ct", "sheet", "roll"] as const;
export type ShoppingUnit = (typeof SHOPPING_UNITS)[number];
export type ShoppingDimension = "g" | "ml" | "ct" | "sheet" | "roll";
type Dimension = ShoppingDimension;

const UNITS: Record<ShoppingUnit, { dimension: Dimension; factor: number }> = {
  g: { dimension: "g", factor: 1 }, kg: { dimension: "g", factor: 1000 },
  oz: { dimension: "g", factor: 28.349523125 }, lb: { dimension: "g", factor: 453.59237 },
  ml: { dimension: "ml", factor: 1 }, l: { dimension: "ml", factor: 1000 },
  fl_oz: { dimension: "ml", factor: 29.5735295625 }, ct: { dimension: "ct", factor: 1 },
  sheet: { dimension: "sheet", factor: 1 }, roll: { dimension: "roll", factor: 1 },
};

export interface PackageOffer {
  price: number;
  quantity: number;
  packs: number;
  unit: ShoppingUnit;
  currency: string;
}

export type Comparison = {
  status: "ready";
  dimension: Dimension;
  currency: string;
  per: number;
  unitPrices: [number, number];
  cheaper: 0 | 1 | null;
  savingPercent: number;
} | {
  status: "not_ready";
  reason: "invalid_input" | "different_currency" | "different_dimension";
};

export function compareOffers(a: PackageOffer, b: PackageOffer): Comparison {
  const offers = [a, b];
  if (offers.some((offer) => !Object.hasOwn(UNITS, offer.unit) ||
    ![offer.price, offer.quantity, offer.packs].every((value) => Number.isFinite(value) && value > 0) ||
    !Number.isInteger(offer.packs) || !/^[A-Z]{3}$/.test(offer.currency) ||
    (["ct", "sheet", "roll"].includes(offer.unit) && !Number.isInteger(offer.quantity)))) {
    return { status: "not_ready", reason: "invalid_input" };
  }
  if (a.currency !== b.currency) return { status: "not_ready", reason: "different_currency" };
  if (UNITS[a.unit].dimension !== UNITS[b.unit].dimension) {
    return { status: "not_ready", reason: "different_dimension" };
  }
  const dimension = UNITS[a.unit].dimension;
  const per = dimension === "g" || dimension === "ml" ? 100 : 1;
  const normalized = offers.map((offer) =>
    offer.price / (offer.quantity * offer.packs * UNITS[offer.unit].factor) * per);
  if (!normalized.every((value) => Number.isFinite(value) && value > 0)) {
    return { status: "not_ready", reason: "invalid_input" };
  }
  const prices: [number, number] = [normalized[0], normalized[1]];
  const high = Math.max(...prices);
  const tie = Math.abs(prices[0] - prices[1]) <= high * 1e-10;
  return {
    status: "ready", dimension, currency: a.currency, per, unitPrices: prices,
    cheaper: tie ? null : prices[0] < prices[1] ? 0 : 1,
    savingPercent: tie ? 0 : (high - Math.min(...prices)) / high * 100,
  };
}

export interface RealPrice {
  id: number;
  barcode: string;
  name: string;
  brand: string | null;
  location_id: number;
  store: string | null;
  city: string | null;
  country: string;
  currency: string;
  price: string;
  observed_at: string;
  available_at: string;
  price_basis: "package" | "kg" | "l" | "unit" | "unknown";
  base_unit: "g" | "ml" | "ct" | null;
  unit_price: string | null;
  discounted: boolean | null;
  snapshot_sha256: string;
}

export interface RealCatalog {
  schema_version: 1;
  is_sample: false;
  generated_at: string;
  source_observations: number;
  eligible_observations: number;
  total_limit: number;
  per_country_limit: number;
  license: "ODbL-1.0";
  countries: { code: string; eligible: number; published: number }[];
  observations: RealPrice[];
}

export function isRealCatalog(value: unknown): value is RealCatalog {
  if (!value || typeof value !== "object") return false;
  const v = value as RealCatalog;
  return v.schema_version === 1 && v.is_sample === false && v.license === "ODbL-1.0" &&
    Number.isFinite(Date.parse(v.generated_at)) &&
    [v.source_observations, v.eligible_observations, v.total_limit, v.per_country_limit]
      .every((n) => Number.isInteger(n) && n >= 0) &&
    Array.isArray(v.countries) && v.countries.every((country) => country &&
      /^[A-Z]{2}$/.test(country.code) && Number.isInteger(country.eligible) &&
      Number.isInteger(country.published) && country.published >= 0 &&
      country.eligible >= country.published && country.published <= v.per_country_limit) &&
    Array.isArray(v.observations) && v.observations.length <= v.total_limit &&
    v.observations.every((row) => row && typeof row.barcode === "string" &&
      typeof row.name === "string" && row.name.length > 0 && Number.isInteger(row.id) &&
      typeof row.price === "string" && Number.isFinite(Number(row.price)) && Number(row.price) > 0 &&
      /^[A-Z]{3}$/.test(row.currency) && /^[A-Z]{2}$/.test(row.country) &&
      Number.isFinite(Date.parse(row.observed_at)) &&
      ["package", "kg", "l", "unit", "unknown"].includes(row.price_basis));
}

export function observationQuantity(row: RealPrice): { quantity: string; unit: ShoppingUnit } {
  switch (row.price_basis) {
    case "kg": return { quantity: "1000", unit: "g" };
    case "l": return { quantity: "1000", unit: "ml" };
    case "unit": return { quantity: "1", unit: "ct" };
    default: return { quantity: "", unit: "g" };
  }
}

export function filterPrices(rows: RealPrice[], query: string, country: string, currency: string,
  days: number, asOf: number): RealPrice[] {
  const fold = (value: string) => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const needle = fold(query.trim());
  return rows.filter((row) => (!country || row.country === country) &&
    (!currency || row.currency === currency) &&
    (!days || Date.parse(row.observed_at) >= asOf - days * 86_400_000) &&
    (!needle || fold(`${row.name} ${row.brand ?? ""} ${row.barcode}`).includes(needle)));
}

export const PRICE_BOOK_KEY = "sd-price-book-v1";
export const PRICE_BOOK_LIMIT = 500;
export const PRICE_BOOK_FILE_LIMIT = 1_048_576;

export interface PriceBookEntry extends PackageOffer {
  id: string;
  source: "user";
  name: string;
  barcode: string;
  store: string;
  purchased_on: string;
}

export interface PriceBook {
  schema_version: 1;
  entries: PriceBookEntry[];
}

export type PriceBookErrorCode =
  | "file_too_large"
  | "invalid_json"
  | "invalid_schema"
  | "row_limit"
  | "invalid_entry"
  | "invalid_date"
  | "duplicate_id"
  | "conflict"
  | "book_full"
  | "not_found";

export class PriceBookError extends Error {
  readonly code: PriceBookErrorCode;

  constructor(code: PriceBookErrorCode, message: string) {
    super(message);
    this.name = "PriceBookError";
    this.code = code;
  }
}

export function localTodayIso(now = new Date()): string {
  const year = String(now.getFullYear()).padStart(4, "0");
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function isValidPurchaseDate(value: string, today: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || value > today) return false;
  const date = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(date.getTime()) &&
    date.getUTCFullYear() >= 1900 &&
    date.toISOString().slice(0, 10) === value;
}

function isSafeText(value: unknown, required = false): value is string {
  return typeof value === "string" &&
    value.length <= 120 &&
    (!required || value.trim().length > 0) &&
    !/[\u0000-\u001f\u007f]/.test(value);
}

function parseSingleEntry(rawRow: unknown, today: string, seenIds: Set<string>): PriceBookEntry {
  if (!rawRow || typeof rawRow !== "object" || Array.isArray(rawRow)) {
    throw new PriceBookError("invalid_entry", "Invalid purchase entry");
  }
  const row = rawRow as Record<string, unknown>;
  if (row.source !== "user" ||
    typeof row.id !== "string" || !/^[A-Za-z0-9_-]{1,80}$/.test(row.id) ||
    !isSafeText(row.name, true) || !isSafeText(row.store, false) ||
    typeof row.barcode !== "string" || !/^\d{0,32}$/.test(row.barcode) ||
    typeof row.purchased_on !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(row.purchased_on) ||
    typeof row.price !== "number" || typeof row.quantity !== "number" ||
    typeof row.packs !== "number" || typeof row.currency !== "string" ||
    typeof row.unit !== "string") {
    throw new PriceBookError("invalid_entry", "Invalid purchase entry");
  }
  if (seenIds.has(row.id)) {
    throw new PriceBookError("duplicate_id", "Duplicate purchase identifier");
  }
  if (!isValidPurchaseDate(row.purchased_on, today)) {
    throw new PriceBookError("invalid_date", "Invalid purchase date");
  }
  const candidate: PackageOffer = {
    price: row.price,
    quantity: row.quantity,
    packs: row.packs,
    unit: row.unit as ShoppingUnit,
    currency: row.currency,
  };
  if (compareOffers(candidate, candidate).status !== "ready") {
    throw new PriceBookError("invalid_entry", "Invalid purchase entry");
  }
  seenIds.add(row.id);
  // Only user-entered purchase facts cross the backup boundary.
  return {
    id: row.id,
    source: "user",
    name: row.name.trim(),
    barcode: row.barcode,
    store: row.store.trim(),
    purchased_on: row.purchased_on,
    price: candidate.price,
    quantity: candidate.quantity,
    unit: candidate.unit,
    packs: candidate.packs,
    currency: candidate.currency,
  };
}

export function parsePriceBook(raw: string, today: string): PriceBook {
  if (raw.length > PRICE_BOOK_FILE_LIMIT ||
    new TextEncoder().encode(raw).byteLength > PRICE_BOOK_FILE_LIMIT) {
    throw new PriceBookError("file_too_large", "Price book exceeds the 1 MiB limit");
  }
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    throw new PriceBookError("invalid_json", "Invalid price book JSON");
  }
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new PriceBookError("invalid_schema", "Invalid price book");
  }
  const book = value as Record<string, unknown>;
  if (book.schema_version !== 1 || !Array.isArray(book.entries)) {
    throw new PriceBookError("invalid_schema", "Invalid price book");
  }
  if (book.entries.length > PRICE_BOOK_LIMIT) {
    throw new PriceBookError("row_limit", "Price book exceeds entry limit");
  }
  const ids = new Set<string>();
  const entries = book.entries.map((row) => parseSingleEntry(row, today, ids));
  return { schema_version: 1, entries };
}

function entryFingerprint(row: PriceBookEntry): string {
  return JSON.stringify([
    row.name.trim().toLowerCase(),
    row.barcode,
    row.store.trim().toLowerCase(),
    row.purchased_on,
    row.price,
    row.quantity,
    row.unit,
    row.packs,
    row.currency,
  ]);
}

export interface MergePriceBooksResult {
  book: PriceBook;
  added: number;
  skippedDuplicates: number;
}

export function mergePriceBooks(current: PriceBook, incoming: PriceBook): PriceBook {
  const entries = new Map(current.entries.map((row) => [row.id, row]));
  for (const row of incoming.entries) {
    const saved = entries.get(row.id);
    if (saved && JSON.stringify(saved) !== JSON.stringify(row)) {
      throw new PriceBookError("conflict", "A saved purchase has conflicting values");
    }
    entries.set(row.id, row);
  }
  if (entries.size > PRICE_BOOK_LIMIT) {
    throw new PriceBookError("book_full", "Price book is full");
  }
  return { schema_version: 1, entries: [...entries.values()] };
}

export function mergeImportBook(current: PriceBook, incoming: PriceBook): MergePriceBooksResult {
  const entries = new Map(current.entries.map((row) => [row.id, row]));
  const fingerprints = new Set(current.entries.map(entryFingerprint));
  let added = 0;
  let skippedDuplicates = 0;

  for (const row of incoming.entries) {
    const saved = entries.get(row.id);
    if (saved) {
      if (JSON.stringify(saved) !== JSON.stringify(row)) {
        throw new PriceBookError("conflict", "A saved purchase has conflicting values");
      }
      skippedDuplicates += 1;
      continue;
    }
    const fingerprint = entryFingerprint(row);
    if (fingerprints.has(fingerprint)) {
      skippedDuplicates += 1;
      continue;
    }
    entries.set(row.id, row);
    fingerprints.add(fingerprint);
    added += 1;
  }

  if (entries.size > PRICE_BOOK_LIMIT) {
    throw new PriceBookError("book_full", "Price book is full");
  }
  return {
    book: { schema_version: 1, entries: [...entries.values()] },
    added,
    skippedDuplicates,
  };
}

export function editPriceBookEntry(book: PriceBook, updated: PriceBookEntry): PriceBook {
  const index = book.entries.findIndex((row) => row.id === updated.id);
  if (index < 0) {
    throw new PriceBookError("not_found", "Purchase entry not found");
  }
  const entries = [...book.entries];
  entries[index] = updated;
  return { schema_version: 1, entries };
}

export function deletePriceBookEntry(book: PriceBook, id: string): PriceBook {
  const entries = book.entries.filter((row) => row.id !== id);
  if (entries.length === book.entries.length) {
    throw new PriceBookError("not_found", "Purchase entry not found");
  }
  return { schema_version: 1, entries };
}

export function updatePriceBook(
  storage: Pick<Storage, "getItem" | "setItem">,
  today: string,
  change: (current: PriceBook) => PriceBook,
): PriceBook {
  // Read at the time of the action so a stale component does not discard another tab's entries.
  const current = parsePriceBook(storage.getItem(PRICE_BOOK_KEY) ??
    '{"schema_version":1,"entries":[]}', today);
  const next = parsePriceBook(JSON.stringify(change(current)), today);
  storage.setItem(PRICE_BOOK_KEY, JSON.stringify(next));
  return next;
}

export function replacePriceBook(
  storage: Pick<Storage, "setItem">,
  today: string,
  nextBook: PriceBook,
): PriceBook {
  const validated = parsePriceBook(JSON.stringify(nextBook), today);
  storage.setItem(PRICE_BOOK_KEY, JSON.stringify(validated));
  return validated;
}

export function recoverPriceBookEntries(raw: string, today: string): {
  entries: PriceBookEntry[];
  skippedCount: number;
} {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return { entries: [], skippedCount: 0 };
  }
  const rawList = Array.isArray(parsed)
    ? parsed
    : (parsed && typeof parsed === "object" && Array.isArray((parsed as Record<string, unknown>).entries))
      ? ((parsed as Record<string, unknown>).entries as unknown[])
      : null;
  if (!rawList) return { entries: [], skippedCount: 0 };

  const seenIds = new Set<string>();
  const entries: PriceBookEntry[] = [];
  let skippedCount = 0;
  for (const item of rawList) {
    if (entries.length >= PRICE_BOOK_LIMIT) {
      skippedCount += 1;
      continue;
    }
    try {
      entries.push(parseSingleEntry(item, today, seenIds));
    } catch {
      skippedCount += 1;
    }
  }
  return { entries, skippedCount };
}

export type PriceBookStorageState =
  | { status: "ready"; book: PriceBook }
  | { status: "unavailable" }
  | { status: "corrupted"; raw: string; recovered: PriceBookEntry[]; skippedCount: number };

export function readPriceBookState(
  storage: Pick<Storage, "getItem"> | null | undefined,
  today: string,
): PriceBookStorageState {
  if (!storage) return { status: "unavailable" };
  let raw: string | null = null;
  try {
    raw = storage.getItem(PRICE_BOOK_KEY);
  } catch {
    return { status: "unavailable" };
  }
  if (raw === null) {
    return { status: "ready", book: { schema_version: 1, entries: [] } };
  }
  try {
    return { status: "ready", book: parsePriceBook(raw, today) };
  } catch {
    const recovered = recoverPriceBookEntries(raw, today);
    return {
      status: "corrupted",
      raw,
      recovered: recovered.entries,
      skippedCount: recovered.skippedCount,
    };
  }
}

export function serializePriceBook(book: PriceBook): string {
  return JSON.stringify(book, null, 2);
}

export interface PriceBookDraft {
  name: string;
  barcode: string;
  store: string;
  purchased_on: string;
  price: string;
  quantity: string;
  unit: ShoppingUnit;
  packs: string;
  currency: string;
}

export type PriceBookDraftFieldError =
  | "required_name"
  | "invalid_text"
  | "invalid_barcode"
  | "invalid_date"
  | "invalid_price"
  | "invalid_quantity"
  | "invalid_unit"
  | "invalid_packs"
  | "invalid_currency";

export type PriceBookDraftValidation =
  | { ok: true; entry: PriceBookEntry }
  | { ok: false; errors: Partial<Record<keyof PriceBookDraft, PriceBookDraftFieldError>> };

export function validatePriceBookDraft(
  draft: PriceBookDraft,
  today: string,
  id: string,
): PriceBookDraftValidation {
  const errors: Partial<Record<keyof PriceBookDraft, PriceBookDraftFieldError>> = {};

  if (!isSafeText(draft.name, false)) {
    errors.name = "invalid_text";
  } else if (draft.name.trim().length === 0) {
    errors.name = "required_name";
  }

  if (!isSafeText(draft.store, false)) {
    errors.store = "invalid_text";
  }

  const barcode = draft.barcode.trim();
  if (!/^\d{0,32}$/.test(barcode)) {
    errors.barcode = "invalid_barcode";
  }

  if (!isValidPurchaseDate(draft.purchased_on, today)) {
    errors.purchased_on = "invalid_date";
  }

  const priceRaw = draft.price.trim();
  const price = priceRaw.length > 0 ? Number(priceRaw) : Number.NaN;
  if (!Number.isFinite(price) || price <= 0) {
    errors.price = "invalid_price";
  }

  const unitValid = Object.hasOwn(UNITS, draft.unit);
  if (!unitValid) {
    errors.unit = "invalid_unit";
  }

  const quantityRaw = draft.quantity.trim();
  const quantity = quantityRaw.length > 0 ? Number(quantityRaw) : Number.NaN;
  const requiresWhole = unitValid && ["ct", "sheet", "roll"].includes(draft.unit);
  if (!Number.isFinite(quantity) || quantity <= 0 || (requiresWhole && !Number.isInteger(quantity))) {
    errors.quantity = "invalid_quantity";
  }

  const packsRaw = draft.packs.trim();
  const packs = packsRaw.length > 0 ? Number(packsRaw) : Number.NaN;
  if (!Number.isFinite(packs) || packs <= 0 || !Number.isInteger(packs)) {
    errors.packs = "invalid_packs";
  }

  const currency = draft.currency.trim().toUpperCase();
  if (!/^[A-Z]{3}$/.test(currency)) {
    errors.currency = "invalid_currency";
  }

  if (Object.keys(errors).length > 0) {
    return { ok: false, errors };
  }

  const entry: PriceBookEntry = {
    id,
    source: "user",
    name: draft.name.trim(),
    barcode,
    store: draft.store.trim(),
    purchased_on: draft.purchased_on,
    price,
    quantity,
    unit: draft.unit,
    packs,
    currency,
  };

  if (compareOffers(entry, entry).status !== "ready") {
    return { ok: false, errors: { price: "invalid_price" } };
  }

  return { ok: true, entry };
}

export function entryUnitPrice(entry: PriceBookEntry): {
  dimension: Dimension;
  per: number;
  unitPrice: number;
} | null {
  const result = compareOffers(entry, entry);
  if (result.status !== "ready") return null;
  return {
    dimension: result.dimension,
    per: result.per,
    unitPrice: result.unitPrices[0],
  };
}

export function filterPriceBookEntries(entries: PriceBookEntry[], query: string): PriceBookEntry[] {
  const fold = (value: string) => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const needle = fold(query.trim());
  const sorted = [...entries].sort((a, b) => {
    if (a.purchased_on !== b.purchased_on) return b.purchased_on.localeCompare(a.purchased_on);
    return a.name.localeCompare(b.name);
  });
  if (!needle) return sorted;
  return sorted.filter((entry) =>
    fold(`${entry.name} ${entry.store} ${entry.barcode}`).includes(needle));
}

export function generatePriceBookId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `pb-${crypto.randomUUID()}`;
  }
  return `pb-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

export type PurchaseComparisonReason =
  | "invalid_input"
  | "missing_identity"
  | "different_identity"
  | "different_currency"
  | "different_dimension"
  | "same_day_conflict"
  | "chronological_reversal";

export type PurchaseComparisonResult =
  | {
      status: "ready";
      source: "user";
      before: PriceBookEntry;
      after: PriceBookEntry;
      currency: string;
      dimension: ShoppingDimension;
      per: number;
      beforeTotalNormalized: number;
      afterTotalNormalized: number;
      beforeUnitPrice: number;
      afterUnitPrice: number;
      shelfPriceChangePct: number;
      quantityChangePct: number;
      unitCostChangePct: number;
      gapDays: number;
    }
  | {
      status: "not_ready";
      reason: PurchaseComparisonReason;
    };

export type PersonalHistoryDatePoint =
  | {
      date: string;
      status: "unambiguous";
      entry: PriceBookEntry;
      entries: PriceBookEntry[];
      totalNormalized: number;
      unitPrice: number;
    }
  | {
      date: string;
      status: "conflict";
      entries: PriceBookEntry[];
    };

export interface PersonalHistoryGroup {
  key: string;
  source: "user";
  barcode: string;
  store: string;
  storeKey: string;
  currency: string;
  dimension: ShoppingDimension;
  per: number;
  name: string;
  entries: PriceBookEntry[];
  points: PersonalHistoryDatePoint[];
  unambiguousPoints: Extract<PersonalHistoryDatePoint, { status: "unambiguous" }>[];
  conflictingDates: Extract<PersonalHistoryDatePoint, { status: "conflict" }>[];
  status: "ready" | "insufficient_history" | "same_day_conflict";
  defaultBeforeId: string | null;
  defaultAfterId: string | null;
  defaultComparison: Extract<PurchaseComparisonResult, { status: "ready" }> | null;
  incompatibleDimensions: ShoppingDimension[];
}

export interface PersonalPurchaseHistorySummary {
  source: "user";
  groups: PersonalHistoryGroup[];
  readyGroups: PersonalHistoryGroup[];
  missingIdentityEntries: PriceBookEntry[];
  invalidEntries: PriceBookEntry[];
  conflictingDayCount: number;
  incompatibleDimensionBarcodes: string[];
}

function isValidCalendarDate(value: string): boolean {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(date.getTime()) &&
    date.getUTCFullYear() >= 1900 &&
    date.toISOString().slice(0, 10) === value;
}

export function normalizeStoreKey(store: string): string {
  return typeof store === "string" ? store.trim().replace(/\s+/g, " ").toLowerCase() : "";
}

export function entryNormalizedMetrics(offer: PackageOffer): {
  dimension: ShoppingDimension;
  factor: number;
  per: number;
  totalNormalized: number;
  unitPrice: number;
} | null {
  if (!offer || typeof offer !== "object") return null;
  if (!Object.hasOwn(UNITS, offer.unit)) return null;
  if (![offer.price, offer.quantity, offer.packs].every((value) => Number.isFinite(value) && value > 0)) {
    return null;
  }
  if (!Number.isInteger(offer.packs) || !/^[A-Z]{3}$/.test(offer.currency)) {
    return null;
  }
  if (["ct", "sheet", "roll"].includes(offer.unit) && !Number.isInteger(offer.quantity)) {
    return null;
  }
  const spec = UNITS[offer.unit];
  const totalNormalized = offer.quantity * offer.packs * spec.factor;
  const per = spec.dimension === "g" || spec.dimension === "ml" ? 100 : 1;
  const unitPrice = (offer.price / totalNormalized) * per;
  if (!Number.isFinite(totalNormalized) || totalNormalized <= 0 || !Number.isFinite(unitPrice) || unitPrice <= 0) {
    return null;
  }
  return {
    dimension: spec.dimension,
    factor: spec.factor,
    per,
    totalNormalized,
    unitPrice,
  };
}

export function comparePurchaseEntries(
  before: PriceBookEntry,
  after: PriceBookEntry,
  options: { requireIdentity?: boolean } = {},
): PurchaseComparisonResult {
  const requireIdentity = options.requireIdentity ?? true;
  if (!before || !after || before.source !== "user" || after.source !== "user") {
    return { status: "not_ready", reason: "invalid_input" };
  }
  if (!isValidCalendarDate(before.purchased_on) || !isValidCalendarDate(after.purchased_on)) {
    return { status: "not_ready", reason: "invalid_input" };
  }
  const beforeMetrics = entryNormalizedMetrics(before);
  const afterMetrics = entryNormalizedMetrics(after);
  if (!beforeMetrics || !afterMetrics) {
    return { status: "not_ready", reason: "invalid_input" };
  }
  if (before.currency !== after.currency) {
    return { status: "not_ready", reason: "different_currency" };
  }
  if (beforeMetrics.dimension !== afterMetrics.dimension) {
    return { status: "not_ready", reason: "different_dimension" };
  }
  if (requireIdentity) {
    const beforeBarcode = typeof before.barcode === "string" ? before.barcode.trim() : "";
    const afterBarcode = typeof after.barcode === "string" ? after.barcode.trim() : "";
    const beforeStore = normalizeStoreKey(before.store);
    const afterStore = normalizeStoreKey(after.store);
    if (!beforeBarcode || !afterBarcode || !beforeStore || !afterStore) {
      return { status: "not_ready", reason: "missing_identity" };
    }
    if (!/^\d{1,32}$/.test(beforeBarcode) || !/^\d{1,32}$/.test(afterBarcode)) {
      return { status: "not_ready", reason: "invalid_input" };
    }
    if (beforeBarcode !== afterBarcode || beforeStore !== afterStore) {
      return { status: "not_ready", reason: "different_identity" };
    }
  }
  if (before.purchased_on === after.purchased_on) {
    return { status: "not_ready", reason: "same_day_conflict" };
  }
  if (before.purchased_on > after.purchased_on) {
    return { status: "not_ready", reason: "chronological_reversal" };
  }

  // Unrounded arithmetic: display formatting rounds only at presentation time.
  const shelfPriceChangePct = (after.price / before.price - 1) * 100;
  const quantityChangePct = (afterMetrics.totalNormalized / beforeMetrics.totalNormalized - 1) * 100;
  const unitCostChangePct =
    ((after.price / afterMetrics.totalNormalized) / (before.price / beforeMetrics.totalNormalized) - 1) * 100;
  const gapDays = Math.round(
    (Date.parse(`${after.purchased_on}T00:00:00Z`) - Date.parse(`${before.purchased_on}T00:00:00Z`)) / 86_400_000,
  );
  if (![shelfPriceChangePct, quantityChangePct, unitCostChangePct, gapDays].every(Number.isFinite)) {
    return { status: "not_ready", reason: "invalid_input" };
  }

  return {
    status: "ready",
    source: "user",
    before,
    after,
    currency: before.currency,
    dimension: beforeMetrics.dimension,
    per: beforeMetrics.per,
    beforeTotalNormalized: beforeMetrics.totalNormalized,
    afterTotalNormalized: afterMetrics.totalNormalized,
    beforeUnitPrice: beforeMetrics.unitPrice,
    afterUnitPrice: afterMetrics.unitPrice,
    shelfPriceChangePct,
    quantityChangePct,
    unitCostChangePct,
    gapDays,
  };
}

function sameEconomicValues(
  aPrice: number,
  aTotal: number,
  bPrice: number,
  bTotal: number,
): boolean {
  const priceScale = Math.max(Math.abs(aPrice), Math.abs(bPrice), 1);
  const totalScale = Math.max(Math.abs(aTotal), Math.abs(bTotal), 1);
  return Math.abs(aPrice - bPrice) <= priceScale * 1e-12 &&
    Math.abs(aTotal - bTotal) <= totalScale * 1e-12;
}

export function buildPersonalPurchaseHistory(
  entries: readonly PriceBookEntry[],
): PersonalPurchaseHistorySummary {
  const missingIdentityEntries: PriceBookEntry[] = [];
  const invalidEntries: PriceBookEntry[] = [];
  const buckets = new Map<
    string,
    {
      barcode: string;
      storeKey: string;
      currency: string;
      dimension: ShoppingDimension;
      per: number;
      items: { entry: PriceBookEntry; totalNormalized: number; unitPrice: number }[];
    }
  >();
  const dimsByIdentity = new Map<string, Set<ShoppingDimension>>();

  for (const entry of entries) {
    const metrics = entry && entry.source === "user" && isValidCalendarDate(entry.purchased_on)
      ? entryNormalizedMetrics(entry)
      : null;
    if (!metrics) {
      invalidEntries.push(entry);
      continue;
    }
    const barcode = typeof entry.barcode === "string" ? entry.barcode.trim() : "";
    const storeKey = normalizeStoreKey(entry.store);
    if (!barcode || !storeKey) {
      missingIdentityEntries.push(entry);
      continue;
    }
    if (!/^\d{1,32}$/.test(barcode)) {
      invalidEntries.push(entry);
      continue;
    }

    const identityKey = JSON.stringify([barcode, storeKey, entry.currency]);
    let dimSet = dimsByIdentity.get(identityKey);
    if (!dimSet) {
      dimSet = new Set<ShoppingDimension>();
      dimsByIdentity.set(identityKey, dimSet);
    }
    dimSet.add(metrics.dimension);

    const groupKey = JSON.stringify([barcode, storeKey, entry.currency, metrics.dimension]);
    let bucket = buckets.get(groupKey);
    if (!bucket) {
      bucket = {
        barcode,
        storeKey,
        currency: entry.currency,
        dimension: metrics.dimension,
        per: metrics.per,
        items: [],
      };
      buckets.set(groupKey, bucket);
    }
    bucket.items.push({
      entry,
      totalNormalized: metrics.totalNormalized,
      unitPrice: metrics.unitPrice,
    });
  }

  const incompatibleBarcodes = new Set<string>();
  for (const [identityKey, dimSet] of dimsByIdentity.entries()) {
    if (dimSet.size > 1) {
      const [barcode] = JSON.parse(identityKey) as [string, string, string];
      incompatibleBarcodes.add(barcode);
    }
  }

  const groups: PersonalHistoryGroup[] = [];
  let conflictingDayCount = 0;

  for (const [key, bucket] of buckets.entries()) {
    const ordered = [...bucket.items].sort((a, b) => {
      if (a.entry.purchased_on !== b.entry.purchased_on) {
        return a.entry.purchased_on.localeCompare(b.entry.purchased_on);
      }
      return a.entry.id.localeCompare(b.entry.id);
    });
    const byDate = new Map<string, typeof ordered>();
    for (const item of ordered) {
      const list = byDate.get(item.entry.purchased_on);
      if (list) list.push(item);
      else byDate.set(item.entry.purchased_on, [item]);
    }

    const points: PersonalHistoryDatePoint[] = [];
    const unambiguousPoints: Extract<PersonalHistoryDatePoint, { status: "unambiguous" }>[] = [];
    const conflictingDates: Extract<PersonalHistoryDatePoint, { status: "conflict" }>[] = [];

    for (const [date, dateItems] of byDate.entries()) {
      const first = dateItems[0];
      const hasConflict = dateItems.some(
        (item) => !sameEconomicValues(first.entry.price, first.totalNormalized, item.entry.price, item.totalNormalized),
      );
      if (hasConflict) {
        const conflictPoint: Extract<PersonalHistoryDatePoint, { status: "conflict" }> = {
          date,
          status: "conflict",
          entries: dateItems.map((item) => item.entry),
        };
        points.push(conflictPoint);
        conflictingDates.push(conflictPoint);
        conflictingDayCount += 1;
      } else {
        const cleanPoint: Extract<PersonalHistoryDatePoint, { status: "unambiguous" }> = {
          date,
          status: "unambiguous",
          entry: first.entry,
          entries: dateItems.map((item) => item.entry),
          totalNormalized: first.totalNormalized,
          unitPrice: first.unitPrice,
        };
        points.push(cleanPoint);
        unambiguousPoints.push(cleanPoint);
      }
    }

    let status: PersonalHistoryGroup["status"] = "insufficient_history";
    let defaultBeforeId: string | null = null;
    let defaultAfterId: string | null = null;
    let defaultComparison: Extract<PurchaseComparisonResult, { status: "ready" }> | null = null;

    if (unambiguousPoints.length >= 2) {
      const beforePoint = unambiguousPoints[unambiguousPoints.length - 2];
      const afterPoint = unambiguousPoints[unambiguousPoints.length - 1];
      const comparison = comparePurchaseEntries(beforePoint.entry, afterPoint.entry);
      if (comparison.status === "ready") {
        status = "ready";
        defaultBeforeId = beforePoint.entry.id;
        defaultAfterId = afterPoint.entry.id;
        defaultComparison = comparison;
      }
    } else if (conflictingDates.length > 0) {
      status = "same_day_conflict";
    }

    const latest = ordered[ordered.length - 1].entry;
    const identityKey = JSON.stringify([bucket.barcode, bucket.storeKey, bucket.currency]);
    const allDims = [...(dimsByIdentity.get(identityKey) ?? [])].filter((d) => d !== bucket.dimension);

    groups.push({
      key,
      source: "user",
      barcode: bucket.barcode,
      store: latest.store,
      storeKey: bucket.storeKey,
      currency: bucket.currency,
      dimension: bucket.dimension,
      per: bucket.per,
      name: latest.name,
      entries: ordered.map((item) => item.entry),
      points,
      unambiguousPoints,
      conflictingDates,
      status,
      defaultBeforeId,
      defaultAfterId,
      defaultComparison,
      incompatibleDimensions: allDims,
    });
  }

  groups.sort((a, b) => {
    const aReady = a.status === "ready" ? 0 : 1;
    const bReady = b.status === "ready" ? 0 : 1;
    if (aReady !== bReady) return aReady - bReady;
    const aLatest = a.entries[a.entries.length - 1]?.purchased_on ?? "";
    const bLatest = b.entries[b.entries.length - 1]?.purchased_on ?? "";
    if (aLatest !== bLatest) return bLatest.localeCompare(aLatest);
    return a.name.localeCompare(b.name);
  });

  return {
    source: "user",
    groups,
    readyGroups: groups.filter((group) => group.status === "ready"),
    missingIdentityEntries,
    invalidEntries,
    conflictingDayCount,
    incompatibleDimensionBarcodes: [...incompatibleBarcodes].sort(),
  };
}
