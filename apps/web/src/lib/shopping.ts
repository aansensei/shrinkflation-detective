export const SHOPPING_UNITS = ["g", "kg", "oz", "lb", "ml", "l", "fl_oz", "ct", "sheet", "roll"] as const;
export type ShoppingUnit = (typeof SHOPPING_UNITS)[number];
type Dimension = "g" | "ml" | "ct" | "sheet" | "roll";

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
  if (offers.some((offer) => !UNITS[offer.unit] ||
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
