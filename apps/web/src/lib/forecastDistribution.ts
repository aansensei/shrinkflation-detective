import type { HistoryCatalog } from "./priceHistory.ts";
import { withBasePath } from "./basePath.ts";
import { fetchText } from "./fetchText.ts";

export interface DistributionBin {
  min_days: number;
  max_days: number | null;
  count: number;
}
export interface ForecastDistribution {
  schema_version: 1;
  as_of: string;
  computed_at: string;
  state_sha256: string;
  required_run_days: 45;
  series: number;
  unambiguous_series_dates: number;
  conflicting_series_dates: number;
  snapshot_availability_days: number;
  gap_pairs: number;
  observed_max_run_days: number | null;
  median_gap_days: number | null;
  longest_run_bins: DistributionBin[];
  gap_bins: DistributionBin[];
}
const runBounds = [[0, 0], [1, 1], [2, 2], [3, 3], [4, 4], [5, 5], [6, null]] as const;
const gapBounds = [[1, 1], [2, 7], [8, 14], [15, 30], [31, 60], [61, 90], [91, 365], [366, null]] as const;
const isObject = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === "object";
const isCount = (value: unknown): value is number => typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
const isDate = (value: unknown): value is string => typeof value === "string" && Number.isFinite(Date.parse(value));
const inBin = (value: number, bin: DistributionBin) => value >= bin.min_days && (bin.max_days === null || value <= bin.max_days);
function validateBins(value: unknown, bounds: readonly (readonly [number, number | null])[]): value is DistributionBin[] {
  return Array.isArray(value) && value.length === bounds.length && value.every((bin, index) =>
    isObject(bin) && Object.keys(bin).length === 3 && bin.min_days === bounds[index][0] &&
    bin.max_days === bounds[index][1] && isCount(bin.count));
}

export function isForecastDistribution(value: unknown, catalog: Pick<HistoryCatalog, "generated_at" | "readiness">): value is ForecastDistribution {
  if (!isObject(value) || Object.keys(value).length !== 14 || value.schema_version !== 1 ||
      !isDate(value.as_of) || Date.parse(value.as_of) !== Date.parse(catalog.generated_at) ||
      !isDate(value.computed_at) || Date.parse(value.computed_at) < Date.parse(value.as_of) ||
      typeof value.state_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(value.state_sha256) ||
      value.required_run_days !== 45 || !isCount(value.series) || !isCount(value.gap_pairs) ||
      !isCount(value.unambiguous_series_dates) || !isCount(value.conflicting_series_dates) ||
      !isCount(value.snapshot_availability_days) ||
      !validateBins(value.longest_run_bins, runBounds) || !validateBins(value.gap_bins, gapBounds)) return false;
  const readiness = catalog.readiness;
  if (value.series !== readiness.series || value.unambiguous_series_dates !== readiness.unambiguous_series_dates ||
      value.conflicting_series_dates !== readiness.conflicting_series_dates ||
      value.snapshot_availability_days !== readiness.snapshot_availability_days) return false;
  const runBins = value.longest_run_bins, gapBins = value.gap_bins;
  if (runBins.reduce((total, bin) => total + bin.count, 0) !== value.series ||
      gapBins.reduce((total, bin) => total + bin.count, 0) !== value.gap_pairs ||
      value.unambiguous_series_dates - (value.series - runBins[0].count) !== value.gap_pairs) return false;
  const lastRun = [...runBins].reverse().find(bin => bin.count > 0);
  if (lastRun ? !isCount(value.observed_max_run_days) || !inBin(value.observed_max_run_days, lastRun)
    : value.observed_max_run_days !== null) return false;
  if (value.gap_pairs === 0) return value.median_gap_days === null;
  if (typeof value.median_gap_days !== "number" || !Number.isFinite(value.median_gap_days)) return false;
  const median = value.median_gap_days;
  const gapCount = value.gap_pairs;
  let cumulative = 0;
  const middleBins = gapBins.filter(bin => {
    const previous = cumulative;
    cumulative += bin.count;
    return bin.count > 0 && previous < Math.floor(gapCount / 2) + 1 &&
      cumulative >= Math.ceil(gapCount / 2);
  });
  return middleBins.length > 0 && median >= middleBins[0].min_days &&
    (middleBins.at(-1)!.max_days === null || median <= middleBins.at(-1)!.max_days!);
}

export async function loadForecastDistribution(catalog: HistoryCatalog): Promise<ForecastDistribution> {
  const raw = await fetchText(withBasePath("/data/forecast-feasibility-distribution.json"));
  const value: unknown = JSON.parse(raw);
  if (!isForecastDistribution(value, catalog)) throw new Error("Invalid forecast feasibility distribution");
  return value;
}
