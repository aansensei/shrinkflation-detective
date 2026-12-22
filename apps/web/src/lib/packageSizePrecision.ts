export const FROZEN_PRECISION_MANIFEST_SHA256 =
  "f7905fbd51f4ec8471c428799e7c1b48d1942ac493ec0d433a422865259012dd";
export const FROZEN_WAVE2_MANIFEST_SHA256 =
  "c0a7ae6d35d5c328c6bc8a8075e13d92f192aa5ffd5967678d868d69c1af9309";
export const FROZEN_COMBINED_MANIFEST_SHA256 =
  "f5a4345b20e673ac7aa79ec4dfc39734b4d5fed6418f3b4aefe0d3813d80660f";
const WAVE2_SAMPLE_SIZE = 120;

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

type Scenarios = PublicPrecision["scenarios"];

interface PrecisionWave {
  sample_size: number;
  unsure: number;
}

export interface CombinedPrecision {
  schema_version: 1;
  wave1_manifest_sha256: string;
  wave2_manifest_sha256: string;
  manifest_sha256: string;
  zip_sha256: string;
  sample_size: number;
  population_size: number;
  waves: {
    first: PrecisionWave;
    second: PrecisionWave & { records_opened: number; regraded: number; regrade_changed: number };
  };
  scenarios: Scenarios;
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

function scenarios(value: unknown): value is Scenarios {
  if (!object(value)) return false;
  const { unsure_wrong: wrong, unsure_correct: correct } = value;
  return scenario(wrong) && scenario(correct) && wrong.precision_pct <= correct.precision_pct &&
    wrong.ci_low <= correct.ci_low && wrong.ci_high <= correct.ci_high;
}

export function isPublicPrecision(
  value: unknown, zipSha256: string, sampleSize: number, populationSize: number,
): value is PublicPrecision {
  return object(value) && value.schema_version === 1 &&
    value.manifest_sha256 === FROZEN_PRECISION_MANIFEST_SHA256 &&
    value.zip_sha256 === zipSha256 && value.sample_size === sampleSize &&
    value.population_size === populationSize && scenarios(value.scenarios);
}

function count(value: unknown, limit: number): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= 0 && value <= limit;
}

/** The two wave aggregate: the first wave is the study's frozen sample, the second is fixed here. */
export function isCombinedPrecision(
  value: unknown, zipSha256: string, firstWaveSize: number, populationSize: number,
): value is CombinedPrecision {
  if (!object(value) || value.schema_version !== 1 ||
      value.wave1_manifest_sha256 !== FROZEN_PRECISION_MANIFEST_SHA256 ||
      value.wave2_manifest_sha256 !== FROZEN_WAVE2_MANIFEST_SHA256 ||
      value.manifest_sha256 !== FROZEN_COMBINED_MANIFEST_SHA256 ||
      value.zip_sha256 !== zipSha256 || value.population_size !== populationSize ||
      value.sample_size !== firstWaveSize + WAVE2_SAMPLE_SIZE || !object(value.waves)) return false;
  const { first, second } = value.waves;
  return object(first) && object(second) &&
    first.sample_size === firstWaveSize && second.sample_size === WAVE2_SAMPLE_SIZE &&
    count(first.unsure, firstWaveSize) && count(second.unsure, WAVE2_SAMPLE_SIZE) &&
    count(second.records_opened, WAVE2_SAMPLE_SIZE) && count(second.regraded, WAVE2_SAMPLE_SIZE) &&
    count(second.regrade_changed, second.regraded) && scenarios(value.scenarios);
}
