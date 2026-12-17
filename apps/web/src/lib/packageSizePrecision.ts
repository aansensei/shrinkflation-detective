export const FROZEN_PRECISION_MANIFEST_SHA256 =
  "f7905fbd51f4ec8471c428799e7c1b48d1942ac493ec0d433a422865259012dd";

interface PrecisionScenario {
  precision_pct: number;
  ci_low: number;
  ci_high: number;
}

export interface PublicPrecision {
  schema_version: 1;
  manifest_sha256: string;
  zip_sha256: string;
  sample_size: number;
  population_size: number;
  scenarios: { unsure_wrong: PrecisionScenario; unsure_correct: PrecisionScenario };
}

function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function percent(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 100;
}

function scenario(value: unknown): value is PrecisionScenario {
  return object(value) && percent(value.ci_low) && percent(value.precision_pct) &&
    percent(value.ci_high) && value.ci_low <= value.precision_pct &&
    value.precision_pct <= value.ci_high;
}

export function isPublicPrecision(
  value: unknown, zipSha256: string, sampleSize: number, populationSize: number,
): value is PublicPrecision {
  if (!object(value) || value.schema_version !== 1 ||
      value.manifest_sha256 !== FROZEN_PRECISION_MANIFEST_SHA256 ||
      value.zip_sha256 !== zipSha256 || value.sample_size !== sampleSize ||
      value.population_size !== populationSize || !object(value.scenarios)) return false;
  const { unsure_wrong: wrong, unsure_correct: correct } = value.scenarios;
  return scenario(wrong) && scenario(correct) && wrong.precision_pct <= correct.precision_pct &&
    wrong.ci_low <= correct.ci_low && wrong.ci_high <= correct.ci_high;
}
