export interface HistoryPoint {
  id: number;
  observed_at: string;
  available_at: string;
  price: string;
  unit_price: string | null;
  discounted: boolean | null;
  snapshot_sha256: string;
}

export interface PriceSeries {
  id: string;
  barcode: string;
  name: string;
  image_url?: string | null;
  catalog_quantity?: string | null;
  brand: string | null;
  location_id: number;
  store: string | null;
  city: string | null;
  country: string;
  currency: string;
  price_basis: "package" | "kg" | "l" | "unit";
  base_unit: "g" | "ml" | "ct" | null;
  observed_days: number;
  conflicting_days: number;
  previous_price: string;
  latest_price: string;
  price_change_pct: string;
  unit_price_change_pct: string | null;
  gap_days: number;
  shrinkflation_status: "not_ready";
  forecast_status: "not_ready";
  points: HistoryPoint[];
}

export interface HistoryCatalog {
  schema_version: 1;
  is_sample: false;
  license: "ODbL-1.0";
  generated_at: string;
  source_observations: number;
  eligible_observations: number;
  history: {
    schema_version: 1;
    eligible_series: number;
    conflicting_days: number;
    total_limit: number;
    per_country_limit: number;
    per_series_limit: number;
    series: PriceSeries[];
  };
  readiness: {
    status: "not_ready";
    decision: "NO GO";
    reasons: ("no_complete_normalized_45_day_window" | "no_130_day_screening_streak" |
      "historical_revision_availability_unverified")[];
    series: number;
    unambiguous_series_dates: number;
    conflicting_series_dates: number;
    complete_normalized_windows: number;
    series_with_130_day_run: number;
    snapshot_availability_days: number;
  };
}

export function isHistoryCatalog(value: unknown): value is HistoryCatalog {
  if (!value || typeof value !== "object") return false;
  const v = value as HistoryCatalog;
  const count = (n: number) => Number.isInteger(n) && n >= 0;
  const amount = (n: string) => typeof n === "string" && Number.isFinite(Number(n)) && Number(n) > 0;
  const calendarDate = (s: string) => typeof s === "string" && /^\d{4}-\d{2}-\d{2}$/.test(s) &&
    Number.isFinite(Date.parse(s)) && new Date(s).toISOString().slice(0, 10) === s;
  const r = v.readiness, h = v.history;
  if (v.schema_version !== 1 || v.is_sample !== false || v.license !== "ODbL-1.0" ||
      !Number.isFinite(Date.parse(v.generated_at)) || !count(v.source_observations) ||
      !count(v.eligible_observations) || !h || h.schema_version !== 1 || !r ||
      r.status !== "not_ready" || r.decision !== "NO GO" ||
      !Array.isArray(r.reasons) || !r.reasons.every((reason) =>
        ["no_complete_normalized_45_day_window", "no_130_day_screening_streak",
          "historical_revision_availability_unverified"].includes(reason)) ||
      ![r.series, r.unambiguous_series_dates, r.conflicting_series_dates, r.complete_normalized_windows,
        r.series_with_130_day_run, r.snapshot_availability_days, h.eligible_series, h.conflicting_days,
        h.total_limit, h.per_country_limit, h.per_series_limit].every(count) ||
      !Array.isArray(h.series) || h.series.length > h.total_limit ||
      h.series.length > h.eligible_series) return false;
  const ids = new Set<string>();
  const countries = new Map<string, number>();
  return h.series.every((series) => {
    if (!series || typeof series.id !== "string" || !series.id || ids.has(series.id) ||
        typeof series.name !== "string" || !series.name || typeof series.barcode !== "string" ||
        !/^[A-Z]{3}$/.test(series.currency) || !/^[A-Z]{2}$/.test(series.country) ||
        !Number.isInteger(series.location_id) || series.location_id < 1 ||
        !["package", "kg", "l", "unit"].includes(series.price_basis) ||
        (series.image_url != null && (typeof series.image_url !== "string" ||
          !/^https:\/\/images\.open(?:food|beauty|petfood|products)facts\.org\/images\/products\/[^?#]+$/.test(series.image_url))) ||
        (series.catalog_quantity != null && typeof series.catalog_quantity !== "string") ||
        !amount(series.previous_price) || !amount(series.latest_price) ||
        typeof series.price_change_pct !== "string" || !Number.isFinite(Number(series.price_change_pct)) ||
        series.shrinkflation_status !== "not_ready" || series.forecast_status !== "not_ready" ||
        !count(series.observed_days) || !count(series.conflicting_days) ||
        !Array.isArray(series.points) || series.points.length < 2 ||
        series.points.length > h.per_series_limit || series.points.length > series.observed_days) return false;
    const basisUnit = { package: null, kg: "g", l: "ml", unit: "ct" }[series.price_basis];
    if (series.base_unit !== basisUnit) return false;
    const previous = series.points[series.points.length - 2];
    const latest = series.points[series.points.length - 1];
    if (!previous || !latest || Number(previous.price) !== Number(series.previous_price) ||
        Number(latest.price) !== Number(series.latest_price) ||
        Math.abs((Number(latest.price) / Number(previous.price) - 1) * 100 -
          Number(series.price_change_pct)) > 1e-8) return false;
    ids.add(series.id);
    countries.set(series.country, (countries.get(series.country) ?? 0) + 1);
    if (countries.get(series.country)! > h.per_country_limit) return false;
    const pointIds = new Set<number>();
    return series.points.every((point, i) => {
      if (!point || pointIds.has(point.id)) return false;
      pointIds.add(point.id);
      return Number.isInteger(point.id) && point.id > 0 &&
      amount(point.price) && calendarDate(point.observed_at) &&
      point.observed_at <= v.generated_at.slice(0, 10) &&
      Number.isFinite(Date.parse(point.available_at)) &&
      Date.parse(point.available_at) <= Date.parse(v.generated_at) &&
      (point.discounted === null || typeof point.discounted === "boolean") &&
      typeof point.snapshot_sha256 === "string" && /^[a-f0-9]{64}$/.test(point.snapshot_sha256) &&
      (series.price_basis === "package" ? point.unit_price === null : amount(point.unit_price!)) &&
      (i === 0 || point.observed_at > series.points[i - 1].observed_at);
    });
  });
}

export function compareHistoryPoints(series: PriceSeries, oldId: number, newId: number):
  { status: "not_ready" } | { status: "ready"; old: HistoryPoint; new: HistoryPoint;
    priceChangePct: number; unitPriceChangePct: number | null; gapDays: number } {
  const old = series.points.find((point) => point.id === oldId);
  const next = series.points.find((point) => point.id === newId);
  if (!old || !next || old.observed_at >= next.observed_at) return { status: "not_ready" };
  const priceChangePct = (Number(next.price) / Number(old.price) - 1) * 100;
  if (!Number.isFinite(priceChangePct)) return { status: "not_ready" };
  return { status: "ready", old, new: next, priceChangePct,
    unitPriceChangePct: old.unit_price !== null && next.unit_price !== null
      ? (Number(next.unit_price) / Number(old.unit_price) - 1) * 100 : null,
    gapDays: Math.round((Date.parse(next.observed_at) - Date.parse(old.observed_at)) / 86_400_000) };
}

export function annualSpendingChange(oldPrice: number, newPrice: number, perWeek: number): number | null {
  if (![oldPrice, newPrice, perWeek].every(Number.isFinite) ||
      oldPrice <= 0 || newPrice <= 0 || perWeek < 0) return null;
  const change = (newPrice - oldPrice) * perWeek * 52;
  return Number.isFinite(change) ? change : null;
}

export interface DetectiveCase {
  series: PriceSeries;
  comparison: Extract<ReturnType<typeof compareHistoryPoints>, { status: "ready" }>;
}

export function detectiveCases(series: readonly PriceSeries[]): DetectiveCase[] {
  const seen = new Set<string>();
  const cases: DetectiveCase[] = [];
  // Prefer available catalog photos without replacing missing data with invented products.
  for (const row of [...series].sort((a, b) => Number(Boolean(b.image_url)) - Number(Boolean(a.image_url)))) {
    if (seen.has(row.barcode) || row.points.length < 2) continue;
    const comparison = compareHistoryPoints(row, row.points[row.points.length - 2].id,
      row.points[row.points.length - 1].id);
    if (comparison.status !== "ready") continue;
    seen.add(row.barcode);
    cases.push({ series: row, comparison });
    if (cases.length === 6) break;
  }
  return cases;
}

export function clampDetectiveLoupe(x: number, y: number, width: number, height: number,
  diameter: number): { x: number; y: number } {
  const padX = Math.min(diameter / 2, width / 2), padY = Math.min(diameter / 2, height / 2);
  return { x: Math.max(padX, Math.min(width - padX, x)),
    y: Math.max(padY, Math.min(height - padY, y)) };
}
