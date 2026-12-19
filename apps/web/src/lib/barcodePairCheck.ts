import { withBasePath } from "./basePath.ts";
import { fetchText } from "./fetchText.ts";

export const PAIR_METHODS = ["jaccard", "tfidf_cosine", "svd_cosine"] as const;

export interface AgreementRow {
  k: number;
  identical_pct: number;
  near_pct: number;
  owners: number;
}

export interface BarcodePairCheck {
  schema_version: 1;
  eligible_pairs: number;
  comparable_pairs: number;
  baseline: AgreementRow;
  methods: Record<(typeof PAIR_METHODS)[number], AgreementRow[]>;
  implementation_check: { tfidf_max_abs_diff: number; svd_top100_shared: number };
  human_labelled_pairs: number;
}

const object = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);
const percent = (value: unknown): value is number =>
  typeof value === "number" && value >= 0 && value <= 100;
const count = (value: unknown): value is number =>
  typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
const row = (value: unknown): value is AgreementRow =>
  object(value) && count(value.k) && value.k > 0 && count(value.owners) &&
  percent(value.identical_pct) && percent(value.near_pct) && value.identical_pct <= value.near_pct;

export function isBarcodePairCheck(value: unknown): value is BarcodePairCheck {
  if (!object(value) || value.schema_version !== 1 || !count(value.eligible_pairs) ||
      !count(value.comparable_pairs) || value.comparable_pairs > value.eligible_pairs ||
      !count(value.human_labelled_pairs) || !row(value.baseline) || !object(value.methods)) return false;
  const methods = value.methods;
  const check = value.implementation_check;
  return object(check) && typeof check.tfidf_max_abs_diff === "number" && count(check.svd_top100_shared) &&
    PAIR_METHODS.every(method => {
      const rows = methods[method];
      return Array.isArray(rows) && rows.length > 0 && rows.every(row);
    });
}

export async function loadBarcodePairCheck(signal: AbortSignal): Promise<BarcodePairCheck> {
  const raw = await fetchText(withBasePath("/data/barcode-pair-check.json"), { signal });
  const value: unknown = JSON.parse(raw);
  if (!isBarcodePairCheck(value)) throw new Error("Invalid barcode pair check");
  return value;
}
