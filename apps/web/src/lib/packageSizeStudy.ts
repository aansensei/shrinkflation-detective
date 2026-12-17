export type ChangeDirection = "reduction" | "enlargement";

export interface StudyProvenance {
  zip_filename: string;
  zip_sha256: string;
  release_date: string;
  us_rows: number;
  us_rows_with_barcode: number;
  unique_barcodes: number;
  barcodes_with_2plus_readable: number;
  empty_package_weight_rows: number;
  empty_package_weight_share_pct: number;
  readable_package_weight_rows: number;
  readable_package_weight_share_pct: number;
  unparseable_package_weight_rows: number;
  unparseable_package_weight_share_pct: number;
  updated_pairs_total: number;
  barcodes_with_2plus_revisions: number;
  republished_rows_collapsed: number;
  cross_source_events: number;
  incompatible_unit_pairs: number;
  undated_pairs: number;
  reversions_removed_primary: number;
  precision_status: string;
  verification_sample_size: number;
}

export interface BrandSizeDeduplicatedHeadline {
  total_events: number;
  reductions: number;
  enlargements: number;
  reduction_share_pct: number;
  ci_low: number;
  ci_high: number;
  share_2022_2023_pct: number;
  median_reduction_pct: number;
}

export interface StudyHeadline {
  total_reductions: number;
  total_enlargements: number;
  overall_reduction_share_pct: number;
  overall_ci_low: number;
  overall_ci_high: number;
  share_2022_2023_pct: number;
  ci_2022_2023_low: number;
  ci_2022_2023_high: number;
  median_reduction_pct: number;
  median_enlargement_pct: number;
  brand_size_deduplicated: BrandSizeDeduplicatedHeadline;
}

export interface YearlyStat {
  year: number;
  reductions: number;
  enlargements: number;
  updated_pairs: number;
  reductions_per_1000: number;
  reduction_share_pct: number | null;
  ci_low: number | null;
  ci_high: number | null;
  median_reduction_pct: number | null;
  median_enlargement_pct: number | null;
  is_suppressed: boolean;
  is_thin: boolean;
}

export interface PooledPeriodStat {
  label: string;
  years: number[];
  updated_pairs: number;
  reductions: number;
  enlargements: number;
  reduction_share_pct: number | null;
  ci_low: number | null;
  ci_high: number | null;
  median_reduction_pct: number | null;
}

export interface SourcePeriodStat {
  source: string;
  label: string;
  updated_pairs: number;
  reductions: number;
  enlargements: number;
  reductions_per_1000_pairs: number;
  reduction_share_pct: number | null;
  ci_low: number | null;
  ci_high: number | null;
  is_suppressed: boolean;
}

export interface SourceRise {
  source: string;
  from_label: string;
  to_label: string;
  points: number;
  ci_low: number;
  ci_high: number;
}

export interface CategorySuppression {
  min_total_changes: number;
  min_updated_pairs: number;
  eligible_count: number;
  suppressed_count: number;
}

export interface CategoryStat {
  category: string;
  reductions: number;
  enlargements: number;
  updated_pairs: number;
  reductions_per_1000: number;
  reduction_share_pct: number;
  ci_low: number | null;
  ci_high: number | null;
  median_reduction_pct: number | null;
}

export interface SensitivitySpec {
  name: string;
  total_events: number;
  reductions: number;
  enlargements: number;
  reduction_share_pct: number;
  ci_low: number | null;
  ci_high: number | null;
  median_reduction_pct: number | null;
  median_enlargement_pct: number | null;
  reversions_removed: number;
  share_2022_2023_pct: number;
}

export interface PackageSizeCase {
  id: string;
  description: string;
  brand_owner: string;
  category: string;
  gtin: string;
  modified_date_before: string;
  modified_date_after: string;
  raw_before: string;
  raw_after: string;
  parsed_before_display: string;
  parsed_after_display: string;
  change_pct: number;
  direction: ChangeDirection;
  fdc_id_before: number;
  fdc_id_after: number;
  fdc_url_after: string;
}

export interface UnconfirmedCandidatePair {
  status: string;
  brand_owner: string;
  category: string;
  gtin_older: string;
  gtin_newer: string;
  description_older: string;
  description_newer: string;
  modified_date_older: string;
  modified_date_newer: string;
  raw_older: string;
  raw_newer: string;
  parsed_older_display: string;
  parsed_newer_display: string;
  change_pct: number;
  title_jaccard: number;
  shared_shingles: string[];
  fdc_url_older: string;
  fdc_url_newer: string;
}

export interface UnconfirmedCandidateSection {
  status: string;
  note: string;
  target_categories: string[];
  scanned_products: number;
  scanned_brand_blocks: number;
  matching_runtime_seconds: number;
  total_filtered_candidates: number;
  candidates: UnconfirmedCandidatePair[];
}

export interface ChangeDistribution {
  bin_edges: number[];
  counts: number[];
}

export interface PackageSizeStudy {
  schema_version: 1;
  provenance: StudyProvenance;
  headline: StudyHeadline;
  yearly: YearlyStat[];
  pooled_periods: PooledPeriodStat[];
  by_source: SourcePeriodStat[];
  source_rise: SourceRise | null;
  category_suppression: CategorySuppression;
  categories: CategoryStat[];
  sensitivities: SensitivitySpec[];
  cases: PackageSizeCase[];
  change_distribution?: ChangeDistribution;
  unconfirmed_new_barcode_candidates?: UnconfirmedCandidateSection;
  robustness?: StudyRobustness;
}

export function coverageGroups(study: Pick<PackageSizeStudy, "provenance" | "headline">) {
  const p = study.provenance;
  const h = study.headline;
  const retained = h.total_reductions + h.total_enlargements;
  const share = (denominator: number) => denominator > 0
    ? h.total_reductions / denominator * 100 : null;
  return {
    groups: [
      { unit: "records", total: p.us_rows, rows: [
        { label: "us", count: p.us_rows },
        { label: "readable", count: p.readable_package_weight_rows },
        { label: "empty", count: p.empty_package_weight_rows },
        { label: "unparseable", count: p.unparseable_package_weight_rows },
      ] },
      { unit: "pairs", total: p.updated_pairs_total, rows: [
        { label: "comparable", count: p.updated_pairs_total },
      ] },
      { unit: "events", total: retained, rows: [
        { label: "retained", count: retained },
        { label: "reductions", count: h.total_reductions },
        { label: "enlargements", count: h.total_enlargements },
      ] },
    ] as const,
    reductions: h.total_reductions,
    retained,
    comparable: p.updated_pairs_total,
    retainedShare: share(retained),
    comparableShare: share(p.updated_pairs_total),
  };
}

interface TrendInterval {
  ci_low: number;
  ci_high: number;
  conclusion: string;
}

interface RobustnessEstimate {
  reduction_share_pct: number;
  ci_low: number;
  ci_high: number;
  label_insight: TrendInterval & { difference_points: number };
}

interface TrendRobustnessVariant extends RobustnessEstimate {
  name: string;
  removed_brands?: string[];
  second_seed: {
    seed: number;
    bootstrap_replicates: number;
    label_insight_ci_low: number;
    label_insight_ci_high: number;
  };
}

interface StudyRobustness {
  status: "post_hoc";
  bootstrap_replicates: number;
  baseline: RobustnessEstimate;
  variants: TrendRobustnessVariant[];
  leave_one_out_min: RobustnessEstimate & { removed_brand: string };
  leave_one_out_max: RobustnessEstimate & { removed_brand: string };
}

const robustnessVariants = [
  "without_largest_1", "without_largest_5", "without_largest_10",
  "equal_brand_owner", "without_unit_relabels", "without_cross_provider",
] as const;

type RobustnessVariantName = typeof robustnessVariants[number];
export type RobustnessSpecName = "baseline" | RobustnessVariantName |
  "leave_one_out_min" | "leave_one_out_max";

export interface ForestRow {
  name: RobustnessSpecName;
  share: { value: number; low: number; high: number };
  rise: { value: number; low: number; high: number };
  excludedCount?: number;
  removedBrand?: string;
}

function validTrendInterval(low: unknown, high: unknown): boolean {
  return isFiniteNum(low) && isFiniteNum(high) && low >= -100 && high <= 100 && low <= high;
}

function validRobustnessEstimate(value: unknown): value is RobustnessEstimate {
  if (!isObject(value) || !isObject(value.label_insight)) return false;
  const trend = value.label_insight;
  return isFiniteNum(value.reduction_share_pct) && value.reduction_share_pct >= 0 &&
    value.reduction_share_pct <= 100 && isFiniteNum(value.ci_low) && value.ci_low >= 0 &&
    isFiniteNum(value.ci_high) && value.ci_high <= 100 && value.ci_low <= value.ci_high &&
    isFiniteNum(trend.difference_points) && Math.abs(trend.difference_points) <= 100 &&
    validTrendInterval(trend.ci_low, trend.ci_high) && isNonEmptyStr(trend.conclusion);
}

function isValidRobustness(value: unknown): value is StudyRobustness {
  if (!isObject(value) || value.status !== "post_hoc" ||
      !isNonNegativeInt(value.bootstrap_replicates) || value.bootstrap_replicates === 0 ||
      !validRobustnessEstimate(value.baseline) || !Array.isArray(value.variants) ||
      !isObject(value.leave_one_out_min) || !isNonEmptyStr(value.leave_one_out_min.removed_brand) ||
      !validRobustnessEstimate(value.leave_one_out_min) ||
      !isObject(value.leave_one_out_max) || !isNonEmptyStr(value.leave_one_out_max.removed_brand) ||
      !validRobustnessEstimate(value.leave_one_out_max)) return false;
  const names = new Set<string>();
  for (const row of value.variants) {
    if (!isObject(row) || !isNonEmptyStr(row.name) || names.has(row.name) ||
        !robustnessVariants.some((name) => name === row.name) ||
        !isObject(row.second_seed) || !validRobustnessEstimate(row)) return false;
    names.add(row.name);
    if (!validTrendInterval(row.second_seed.label_insight_ci_low,
                            row.second_seed.label_insight_ci_high) ||
        !isNonNegativeInt(row.second_seed.seed) ||
        !isNonNegativeInt(row.second_seed.bootstrap_replicates) ||
        row.second_seed.bootstrap_replicates === 0) return false;
    if (row.removed_brands !== undefined &&
        (!Array.isArray(row.removed_brands) || !row.removed_brands.every(isNonEmptyStr))) return false;
    if (row.name.startsWith("without_largest_") &&
        (!Array.isArray(row.removed_brands) || row.removed_brands.length === 0)) return false;
  }
  return robustnessVariants.every((name) => names.has(name));
}

export function robustnessForestRows(study: PackageSizeStudy): ForestRow[] {
  const robustness = study.robustness;
  if (!robustness) return [];
  const make = (name: RobustnessSpecName, row: RobustnessEstimate): ForestRow => ({
    name,
    share: { value: row.reduction_share_pct, low: row.ci_low, high: row.ci_high },
    rise: { value: row.label_insight.difference_points, low: row.label_insight.ci_low,
      high: row.label_insight.ci_high },
  });
  return [
    make("baseline", robustness.baseline),
    ...robustnessVariants.flatMap((name) => {
      const row = robustness.variants.find((item) => item.name === name);
      return row ? [{ ...make(name, row), excludedCount: row.removed_brands?.length }] : [];
    }),
    { ...make("leave_one_out_min", robustness.leave_one_out_min),
      removedBrand: robustness.leave_one_out_min.removed_brand },
    { ...make("leave_one_out_max", robustness.leave_one_out_max),
      removedBrand: robustness.leave_one_out_max.removed_brand },
  ];
}

export function trendRobustnessLimits(study: PackageSizeStudy): {
  ownerCount: number;
  largest: TrendInterval;
  equal: TrendInterval;
} | null {
  if (!study.robustness) return null;
  const largest = study.robustness.variants.find((row) => row.name === "without_largest_10");
  const equal = study.robustness.variants.find((row) => row.name === "equal_brand_owner");
  if (!largest?.removed_brands?.length || !equal) return null;
  const includesZero = (row: TrendRobustnessVariant) =>
    row.label_insight.conclusion === "includes_threshold" &&
    row.label_insight.ci_low <= 0 && row.label_insight.ci_high >= 0 &&
    row.second_seed.label_insight_ci_low <= 0 && row.second_seed.label_insight_ci_high >= 0;
  if (!includesZero(largest) || !includesZero(equal)) return null;
  return { ownerCount: largest.removed_brands.length,
    largest: largest.label_insight, equal: equal.label_insight };
}

function isObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function isNonNegativeInt(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value) && value >= 0;
}

function isFiniteNum(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function isNullableFiniteNum(value: unknown): value is number | null {
  return value === null || isFiniteNum(value);
}

function isNonEmptyStr(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function isStr(value: unknown): value is string {
  return typeof value === "string";
}

function isHttpsUrl(value: unknown): value is string {
  return typeof value === "string" && value.startsWith("https://");
}

function isValidProvenance(value: unknown): value is StudyProvenance {
  if (!isObject(value)) return false;
  return (
    isNonEmptyStr(value.zip_filename) &&
    isNonEmptyStr(value.zip_sha256) &&
    isNonEmptyStr(value.release_date) &&
    isNonNegativeInt(value.us_rows) &&
    isNonNegativeInt(value.us_rows_with_barcode) &&
    isNonNegativeInt(value.unique_barcodes) &&
    isNonNegativeInt(value.barcodes_with_2plus_readable) &&
    isNonNegativeInt(value.empty_package_weight_rows) &&
    isFiniteNum(value.empty_package_weight_share_pct) &&
    isNonNegativeInt(value.readable_package_weight_rows) &&
    isFiniteNum(value.readable_package_weight_share_pct) &&
    isNonNegativeInt(value.unparseable_package_weight_rows) &&
    isFiniteNum(value.unparseable_package_weight_share_pct) &&
    isNonNegativeInt(value.updated_pairs_total) &&
    isNonNegativeInt(value.barcodes_with_2plus_revisions) &&
    isNonNegativeInt(value.republished_rows_collapsed) &&
    isNonNegativeInt(value.cross_source_events) &&
    isNonNegativeInt(value.incompatible_unit_pairs) &&
    isNonNegativeInt(value.undated_pairs) &&
    isNonNegativeInt(value.reversions_removed_primary) &&
    isNonEmptyStr(value.precision_status) &&
    isNonNegativeInt(value.verification_sample_size)
  );
}

function isValidHeadline(value: unknown): value is StudyHeadline {
  if (!isObject(value) || !isObject(value.brand_size_deduplicated)) return false;
  const d = value.brand_size_deduplicated;
  return (
    isNonNegativeInt(value.total_reductions) &&
    isNonNegativeInt(value.total_enlargements) &&
    isFiniteNum(value.overall_reduction_share_pct) &&
    isFiniteNum(value.overall_ci_low) &&
    isFiniteNum(value.overall_ci_high) &&
    isFiniteNum(value.share_2022_2023_pct) &&
    isFiniteNum(value.ci_2022_2023_low) &&
    isFiniteNum(value.ci_2022_2023_high) &&
    isFiniteNum(value.median_reduction_pct) &&
    isFiniteNum(value.median_enlargement_pct) &&
    isNonNegativeInt(d.total_events) &&
    isNonNegativeInt(d.reductions) &&
    isNonNegativeInt(d.enlargements) &&
    isFiniteNum(d.reduction_share_pct) &&
    isFiniteNum(d.ci_low) &&
    isFiniteNum(d.ci_high) &&
    isFiniteNum(d.share_2022_2023_pct) &&
    isFiniteNum(d.median_reduction_pct)
  );
}

function isValidYearly(value: unknown): value is YearlyStat {
  if (!isObject(value)) return false;
  return (
    Number.isInteger(value.year) &&
    (value.year as number) >= 2000 &&
    isNonNegativeInt(value.reductions) &&
    isNonNegativeInt(value.enlargements) &&
    isNonNegativeInt(value.updated_pairs) &&
    isFiniteNum(value.reductions_per_1000) &&
    isNullableFiniteNum(value.reduction_share_pct) &&
    isNullableFiniteNum(value.ci_low) &&
    isNullableFiniteNum(value.ci_high) &&
    isNullableFiniteNum(value.median_reduction_pct) &&
    isNullableFiniteNum(value.median_enlargement_pct) &&
    typeof value.is_suppressed === "boolean" &&
    typeof value.is_thin === "boolean"
  );
}

function isValidPooledPeriod(value: unknown): value is PooledPeriodStat {
  if (!isObject(value)) return false;
  return (
    isNonEmptyStr(value.label) &&
    Array.isArray(value.years) &&
    value.years.length > 0 &&
    value.years.every((yr) => Number.isInteger(yr)) &&
    isNonNegativeInt(value.updated_pairs) &&
    isNonNegativeInt(value.reductions) &&
    isNonNegativeInt(value.enlargements) &&
    isNullableFiniteNum(value.reduction_share_pct) &&
    isNullableFiniteNum(value.ci_low) &&
    isNullableFiniteNum(value.ci_high) &&
    isNullableFiniteNum(value.median_reduction_pct)
  );
}

function isValidSourcePeriod(value: unknown): value is SourcePeriodStat {
  if (!isObject(value)) return false;
  return (
    isNonEmptyStr(value.source) &&
    isNonEmptyStr(value.label) &&
    isNonNegativeInt(value.updated_pairs) &&
    isNonNegativeInt(value.reductions) &&
    isNonNegativeInt(value.enlargements) &&
    isFiniteNum(value.reductions_per_1000_pairs) &&
    isNullableFiniteNum(value.reduction_share_pct) &&
    isNullableFiniteNum(value.ci_low) &&
    isNullableFiniteNum(value.ci_high) &&
    typeof value.is_suppressed === "boolean"
  );
}

function isValidSourceRise(value: unknown): value is SourceRise {
  if (!isObject(value)) return false;
  return (
    isNonEmptyStr(value.source) &&
    isNonEmptyStr(value.from_label) &&
    isNonEmptyStr(value.to_label) &&
    isFiniteNum(value.points) &&
    isFiniteNum(value.ci_low) &&
    isFiniteNum(value.ci_high)
  );
}

function isValidSuppression(value: unknown): value is CategorySuppression {
  if (!isObject(value)) return false;
  return (
    isNonNegativeInt(value.min_total_changes) &&
    isNonNegativeInt(value.min_updated_pairs) &&
    isNonNegativeInt(value.eligible_count) &&
    isNonNegativeInt(value.suppressed_count)
  );
}

function isValidCategory(value: unknown): value is CategoryStat {
  if (!isObject(value)) return false;
  return (
    isNonEmptyStr(value.category) &&
    isNonNegativeInt(value.reductions) &&
    isNonNegativeInt(value.enlargements) &&
    isNonNegativeInt(value.updated_pairs) &&
    isFiniteNum(value.reductions_per_1000) &&
    isFiniteNum(value.reduction_share_pct) &&
    isNullableFiniteNum(value.ci_low) &&
    isNullableFiniteNum(value.ci_high) &&
    isNullableFiniteNum(value.median_reduction_pct)
  );
}

function isValidSensitivity(value: unknown): value is SensitivitySpec {
  if (!isObject(value)) return false;
  return (
    isNonEmptyStr(value.name) &&
    isNonNegativeInt(value.total_events) &&
    isNonNegativeInt(value.reductions) &&
    isNonNegativeInt(value.enlargements) &&
    isFiniteNum(value.reduction_share_pct) &&
    isNullableFiniteNum(value.ci_low) &&
    isNullableFiniteNum(value.ci_high) &&
    isNullableFiniteNum(value.median_reduction_pct) &&
    isNullableFiniteNum(value.median_enlargement_pct) &&
    isNonNegativeInt(value.reversions_removed) &&
    isFiniteNum(value.share_2022_2023_pct)
  );
}

function isValidCase(value: unknown): value is PackageSizeCase {
  if (!isObject(value)) return false;
  return (
    isNonEmptyStr(value.id) &&
    isNonEmptyStr(value.description) &&
    isStr(value.brand_owner) &&
    isStr(value.category) &&
    isNonEmptyStr(value.gtin) &&
    isStr(value.modified_date_before) &&
    isNonEmptyStr(value.modified_date_after) &&
    isNonEmptyStr(value.raw_before) &&
    isNonEmptyStr(value.raw_after) &&
    isNonEmptyStr(value.parsed_before_display) &&
    isNonEmptyStr(value.parsed_after_display) &&
    isFiniteNum(value.change_pct) &&
    (value.direction === "reduction" || value.direction === "enlargement") &&
    isNonNegativeInt(value.fdc_id_before) &&
    isNonNegativeInt(value.fdc_id_after) &&
    isHttpsUrl(value.fdc_url_after)
  );
}

function isValidUnconfirmedCandidate(value: unknown): value is UnconfirmedCandidatePair {
  if (!isObject(value)) return false;
  return (
    isNonEmptyStr(value.status) &&
    isStr(value.brand_owner) &&
    isNonEmptyStr(value.category) &&
    isNonEmptyStr(value.gtin_older) &&
    isNonEmptyStr(value.gtin_newer) &&
    isNonEmptyStr(value.description_older) &&
    isNonEmptyStr(value.description_newer) &&
    isStr(value.modified_date_older) &&
    isStr(value.modified_date_newer) &&
    isNonEmptyStr(value.raw_older) &&
    isNonEmptyStr(value.raw_newer) &&
    isNonEmptyStr(value.parsed_older_display) &&
    isNonEmptyStr(value.parsed_newer_display) &&
    isFiniteNum(value.change_pct) &&
    isFiniteNum(value.title_jaccard) &&
    Array.isArray(value.shared_shingles) &&
    value.shared_shingles.every(isStr) &&
    isHttpsUrl(value.fdc_url_older) &&
    isHttpsUrl(value.fdc_url_newer)
  );
}

function isValidUnconfirmedSection(value: unknown): value is UnconfirmedCandidateSection {
  if (!isObject(value)) return false;
  return (
    isNonEmptyStr(value.status) &&
    isNonEmptyStr(value.note) &&
    Array.isArray(value.target_categories) &&
    value.target_categories.every(isNonEmptyStr) &&
    isNonNegativeInt(value.scanned_products) &&
    isNonNegativeInt(value.scanned_brand_blocks) &&
    isFiniteNum(value.matching_runtime_seconds) &&
    isNonNegativeInt(value.total_filtered_candidates) &&
    Array.isArray(value.candidates) &&
    value.candidates.every(isValidUnconfirmedCandidate)
  );
}

export function isChangeDistribution(value: unknown, headline: Pick<StudyHeadline, "total_reductions" | "total_enlargements">): value is ChangeDistribution {
  if (!isObject(value) || Object.keys(value).length !== 2 ||
      !Array.isArray(value.bin_edges) || !value.bin_edges.every(isFiniteNum) ||
      !Array.isArray(value.counts) || !value.counts.every(isNonNegativeInt)) return false;
  const edges = value.bin_edges, counts = value.counts;
  if (edges.length !== counts.length + 1 || edges[0] !== -25 || edges.at(-1) !== 25 ||
      edges.some((edge, i) => i > 0 && edge - edges[i - 1] !== 5) || !edges.includes(0)) return false;
  const zero = edges.indexOf(0);
  const sum = (values: number[]) => values.reduce((total, count) => total + count, 0);
  return sum(counts.slice(0, zero)) === headline.total_reductions &&
    sum(counts.slice(zero)) === headline.total_enlargements;
}

/**
 * Validates the generated Phase A US FDC package size study artifact.
 */
export function isPackageSizeStudy(value: unknown): value is PackageSizeStudy {
  if (!isObject(value)) return false;
  if (value.schema_version !== 1) return false;
  if (!isValidProvenance(value.provenance)) return false;
  if (!isValidHeadline(value.headline)) return false;
  if (value.change_distribution !== undefined && !isChangeDistribution(value.change_distribution, value.headline)) return false;
  if (value.robustness !== undefined && !isValidRobustness(value.robustness)) return false;
  if (!Array.isArray(value.yearly) || value.yearly.length === 0 || !value.yearly.every(isValidYearly)) {
    return false;
  }
  if (!Array.isArray(value.pooled_periods) || !value.pooled_periods.every(isValidPooledPeriod)) {
    return false;
  }
  if (!Array.isArray(value.by_source) || !value.by_source.every(isValidSourcePeriod)) {
    return false;
  }
  if (value.source_rise !== null && !isValidSourceRise(value.source_rise)) return false;
  if (!isValidSuppression(value.category_suppression)) return false;
  if (!Array.isArray(value.categories) || !value.categories.every(isValidCategory)) {
    return false;
  }
  if (!Array.isArray(value.sensitivities) || !value.sensitivities.every(isValidSensitivity)) {
    return false;
  }
  if (!Array.isArray(value.cases) || !value.cases.every(isValidCase)) {
    return false;
  }
  if (
    value.unconfirmed_new_barcode_candidates !== undefined &&
    !isValidUnconfirmedSection(value.unconfirmed_new_barcode_candidates)
  ) {
    return false;
  }
  return true;
}

export interface PartitionedYears {
  eligible: YearlyStat[];
  thinOrSuppressed: YearlyStat[];
  thin: YearlyStat[];
  suppressed: YearlyStat[];
}

/**
 * Separates years with adequate coverage from thin or suppressed years.
 */
export function partitionStudyYears(yearly: readonly YearlyStat[]): PartitionedYears {
  const eligible: YearlyStat[] = [];
  const thinOrSuppressed: YearlyStat[] = [];
  const thin: YearlyStat[] = [];
  const suppressed: YearlyStat[] = [];
  for (const row of yearly) {
    if (row.is_thin) thin.push(row);
    if (row.is_suppressed) suppressed.push(row);
    if (row.is_thin || row.is_suppressed) {
      thinOrSuppressed.push(row);
    } else {
      eligible.push(row);
    }
  }
  return { eligible, thinOrSuppressed, thin, suppressed };
}

export interface CaseFilterOptions {
  query?: string;
  direction?: "all" | ChangeDirection;
  category?: string;
}

function foldSearchText(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

/**
 * Extracts sorted unique non-empty categories present in the case list.
 */
export function extractCaseCategories(cases: readonly PackageSizeCase[]): string[] {
  const seen = new Set<string>();
  for (const item of cases) {
    const trimmed = item.category.trim();
    if (trimmed) seen.add(trimmed);
  }
  return Array.from(seen).sort((a, b) => a.localeCompare(b));
}

/**
 * Filters package size change cases by query string, direction, and category.
 */
export function filterStudyCases(
  cases: readonly PackageSizeCase[],
  options: CaseFilterOptions = {},
): PackageSizeCase[] {
  const direction = options.direction ?? "all";
  const category = (options.category ?? "").trim();
  const needle = foldSearchText((options.query ?? "").trim());

  return cases.filter((item) => {
    if (direction !== "all" && item.direction !== direction) return false;
    if (category && item.category !== category) return false;
    if (!needle) return true;
    const haystack = foldSearchText(
      `${item.description} ${item.brand_owner} ${item.category} ${formatStudyCategory(item.category, "vi")} ${item.gtin} ${item.raw_before} ${item.raw_after}`,
    );
    return haystack.includes(needle);
  });
}

/**
 * Looks up the counts for one data provider in one period.
 */
export function findSourcePeriod(
  study: PackageSizeStudy,
  source: string,
  label: string,
): SourcePeriodStat | undefined {
  return study.by_source.find((row) => row.source === source && row.label === label);
}

/**
 * Looks up a named sensitivity run from the study artifact.
 */
export function findSensitivity(
  study: PackageSizeStudy,
  name: string,
): SensitivitySpec | undefined {
  return study.sensitivities.find((item) => item.name === name);
}

/**
 * Vietnamese display names for USDA FoodData Central categories appearing in the study.
 * Keys remain exact raw USDA category strings so filter values stay stable.
 */
export const USDA_CATEGORY_VI: Readonly<Record<string, string>> = {
  Alcohol: "Đồ uống có cồn",
  "All Noodles": "Các loại mì và bún khô",
  "Baking Decorations & Dessert Toppings": "Đồ trang trí bánh và phủ món tráng miệng",
  "Breads & Buns": "Bánh mì và bánh tròn",
  "Butter & Spread": "Bơ và phết bánh",
  "Cake, Cookie & Cupcake Mixes": "Bột làm bánh ngọt, bánh quy và bánh cốc",
  "Cakes, Cupcakes, Snack Cakes": "Bánh ngọt, bánh cốc và bánh ăn nhẹ",
  Candy: "Kẹo",
  "Canned & Bottled Beans": "Đậu đóng hộp và đóng chai",
  "Canned Soup": "Súp đóng hộp",
  "Canned Vegetables": "Rau củ đóng hộp",
  Cereal: "Ngũ cốc ăn sáng",
  Cheese: "Phô mai",
  "Chewing Gum & Mints": "Kẹo cao su và kẹo bạc hà",
  "Children's Nutritional Supplements": "Thực phẩm bổ sung dinh dưỡng trẻ em",
  "Chili & Stew": "Món hầm và ớt hầm",
  "Chips, Pretzels & Snacks": "Khoai tây chiên, bánh quy xoắn và đồ ăn vặt",
  Chocolate: "Sô cô la",
  "Confectionery Products": "Sản phẩm bánh kẹo",
  "Cooked & Prepared": "Món nấu chín và chế biến sẵn",
  "Cookies & Biscuits": "Bánh quy",
  "Crackers & Biscotti": "Bánh quy giòn và bánh biscotti",
  "Crusts & Dough": "Đế bánh và bột nhào",
  "Desserts/Dessert Sauces/Toppings": "Món tráng miệng, xốt và lớp phủ",
  "Dips & Salsa": "Xốt chấm và salsa",
  "Dough Based Products / Meals": "Sản phẩm và bữa ăn từ bột nhào",
  "Energy, Protein & Muscle Recovery Drinks": "Nước tăng lực, đạm và phục hồi cơ",
  "Entrees, Sides & Small Meals": "Món chính, món phụ và bữa nhỏ",
  "Fish & Seafood": "Cá và hải sản",
  "Frozen Appetizers & Hors D'oeuvres": "Món khai vị đông lạnh",
  "Frozen Breakfast Sandwiches, Biscuits & Meals": "Bữa sáng bánh kẹp đông lạnh",
  "Frozen Dinners & Entrees": "Bữa tối và món chính đông lạnh",
  "Frozen Fruit & Fruit Juice Concentrates": "Trái cây và nước ép cô đặc đông lạnh",
  "Frozen Patties and Burgers": "Thịt viên và nhân burger đông lạnh",
  "Frozen Vegetables": "Rau củ đông lạnh",
  "Fruit & Vegetable Juice, Nectars & Fruit Drinks": "Nước ép trái cây, rau củ và nước trái cây",
  "Fruit/Nuts/Seeds Combination": "Hỗn hợp trái cây, hạt và quả hạch",
  "Gelatin, Gels, Pectins & Desserts": "Thạch, gelatin và món tráng miệng",
  "Granulated, Brown & Powdered Sugar": "Đường cát, đường nâu và đường bột",
  "Ice Cream & Frozen Yogurt": "Kem và sữa chua đông lạnh",
  "Jam, Jelly & Fruit Spreads": "Mứt và bơ trái cây phết bánh",
  "Ketchup, Mustard, BBQ & Cheese Sauce": "Tương cà, mù tạt, xốt BBQ và xốt phô mai",
  "Meal Replacement Supplements": "Thực phẩm thay thế bữa ăn",
  "Meat/Poultry/Other Animals  Prepared/Processed": "Thịt và gia cầm chế biến sẵn",
  "Mexican Dinner Mixes": "Bộ gia vị và món ăn kiểu Mexico",
  "Non Alcoholic Beverages  Ready to Drink": "Đồ uống không cồn pha sẵn",
  "Nut & Seed Butters": "Bơ hạt và bơ quả hạch",
  "Oriental, Mexican & Ethnic Sauces": "Xốt Á Đông, Mexico và gia vị ẩm thực",
  "Other Deli": "Đồ nguội khác",
  "Other Drinks": "Đồ uống khác",
  "Other Frozen Desserts": "Món tráng miệng đông lạnh khác",
  "Other Snacks": "Đồ ăn vặt khác",
  "Pasta by Shape & Type": "Mì ống và nui các loại",
  "Pepperoni, Salami & Cold Cuts": "Xúc xích pepperoni, salami và thịt nguội",
  "Pickles, Olives, Peppers & Relishes": "Dưa muối, ô liu, ớt và đồ chua",
  Pizza: "Bánh pizza",
  "Plant Based Milk": "Sữa thực vật",
  "Popcorn, Peanuts, Seeds & Related Snacks": "Bỏng ngô, đậu phộng, hạt và đồ ăn vặt",
  "Poultry, Chicken & Turkey": "Gia cầm, thịt gà và gà tây",
  "Powdered Drinks": "Đồ uống dạng bột",
  "Pre-Packaged Fruit & Vegetables": "Trái cây và rau củ đóng gói sẵn",
  "Prepared Pasta & Pizza Sauces": "Xốt mì ống và pizza chế biến sẵn",
  "Prepared Subs & Sandwiches": "Bánh mì kẹp chế biến sẵn",
  "Processed Cereal Products": "Sản phẩm ngũ cốc chế biến",
  "Puddings & Custards": "Bánh pudding và kem trứng",
  Rice: "Gạo",
  "Sandwiches/Filled Rolls/Wraps": "Bánh mì kẹp, bánh cuộn và bánh gói",
  "Seasoning Mixes, Salts, Marinades & Tenderizers": "Gia vị trộn, muối và nước ướp",
  "Snack, Energy & Granola Bars": "Thanh ăn nhẹ, năng lượng và granola",
  Snacks: "Đồ ăn vặt",
  "Tea Bags": "Trà túi lọc",
  Tomatoes: "Cà chua",
  "Vegetarian Frozen Meats": "Thịt chay đông lạnh",
  "Wholesome Snacks": "Đồ ăn vặt ngũ cốc và trái cây",
  Yogurt: "Sữa chua",
};

/**
 * Returns the localized display name for a USDA category, falling back to the raw value.
 */
export function formatStudyCategory(rawCategory: string, locale: "en" | "vi"): string {
  if (locale !== "vi") return rawCategory;
  return USDA_CATEGORY_VI[rawCategory] ?? USDA_CATEGORY_VI[rawCategory.trim()] ?? rawCategory;
}

export interface ChartLayout {
  width: number;
  height: number;
  padLeft: number;
  padRight: number;
  padTop: number;
  padBottom: number;
  plotWidth: number;
  plotHeight: number;
  slotWidth: number;
  barWidth: number;
  barGap: number;
  fontSize: number;
}

/**
 * Computes responsive 1:1 SVG coordinates so axis and year labels render at >= 11 px on phones
 * without growing out of proportion on desktop viewports.
 */
export function computeChartLayout(containerWidth: number, barGroupCount: number): ChartLayout {
  const width = Math.max(240, Math.min(1200, Math.round(containerWidth)));
  const height = width < 480 ? 196 : width < 760 ? 212 : 228;
  const padLeft = 38;
  const padRight = 12;
  const padTop = 14;
  const padBottom = 28;
  const plotWidth = Math.max(100, width - padLeft - padRight);
  const plotHeight = height - padTop - padBottom;
  const slotWidth = plotWidth / Math.max(1, barGroupCount);
  const barWidth = Math.min(34, Math.max(8, Math.floor(slotWidth * 0.28)));
  const barGap = width < 420 ? 2 : 4;
  const fontSize = width < 760 ? 12 : 13;

  return {
    width,
    height,
    padLeft,
    padRight,
    padTop,
    padBottom,
    plotWidth,
    plotHeight,
    slotWidth,
    barWidth,
    barGap,
    fontSize,
  };
}

export function providerPeriodGroups(study: Pick<PackageSizeStudy, "by_source">) {
  const periods = [...new Set(study.by_source.map(row => row.label))].sort();
  return [...new Set(study.by_source.map(row => row.source))].map(source => ({
    source,
    rows: periods.map(period => {
      const row = study.by_source.find(item => item.source === source && item.label === period);
      const value = row?.reduction_share_pct, low = row?.ci_low, high = row?.ci_high;
      const estimate = !row?.is_suppressed && value != null && low != null && high != null &&
        0 <= low && low <= value && value <= high && high <= 100 ? { value, low, high } : null;
      return { period, estimate, suppressed: row?.is_suppressed ?? false };
    }),
  }));
}


export function pooledPeriodEstimates(study: Pick<PackageSizeStudy, "pooled_periods">) {
  return study.pooled_periods.map(row => {
    const value = row.reduction_share_pct, low = row.ci_low, high = row.ci_high;
    const estimate = value != null && low != null && high != null &&
      0 <= low && low <= value && value <= high && high <= 100 ? { value, low, high } : null;
    return { period: row.label, estimate };
  });
}
