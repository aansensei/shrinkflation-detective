import { withBasePath } from "./basePath.ts";
import { fetchText } from "./fetchText.ts";

export interface SampleStratum {
  label: string;
  population: number;
  sample: number;
}

export interface PackageSizeSampleDesign {
  schema_version: 1;
  manifest_sha256: string;
  population_size: number;
  sample_size: number;
  strata: SampleStratum[];
}

const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);
const positiveInt = (value: unknown): value is number =>
  typeof value === "number" && Number.isSafeInteger(value) && value > 0;
const stratumPattern = /^(2021_or_earlier|2022_2023|2024_plus)\|(top5_cat|other_cat)\|(reduction|enlargement)$/;

export function isSampleDesign(value: unknown): value is PackageSizeSampleDesign {
  if (!object(value) || Object.keys(value).length !== 5 || value.schema_version !== 1 ||
      typeof value.manifest_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(value.manifest_sha256) ||
      value.population_size !== 719 || value.sample_size !== 60 ||
      !Array.isArray(value.strata) || !value.strata.length) return false;
  const labels = new Set<string>();
  let population = 0, sample = 0;
  for (const row of value.strata) {
    if (!object(row) || Object.keys(row).length !== 3 || typeof row.label !== "string" ||
        !stratumPattern.test(row.label) || labels.has(row.label) ||
        !positiveInt(row.population) || !positiveInt(row.sample) || row.sample > row.population) return false;
    labels.add(row.label);
    population += row.population;
    sample += row.sample;
  }
  return population === value.population_size && sample === value.sample_size;
}

export async function loadSampleDesign(signal: AbortSignal): Promise<PackageSizeSampleDesign> {
  const raw = await fetchText(withBasePath("/data/package-size-sample-design.json"), { signal });
  const value: unknown = JSON.parse(raw);
  if (!isSampleDesign(value)) throw new Error("Invalid package size sample design");
  return value;
}
