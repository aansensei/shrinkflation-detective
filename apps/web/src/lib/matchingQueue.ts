export type MatchingDecisionState =
  | "priority_review"
  | "review_needed"
  | "abstain_unresolved"
  | "low_priority";

export interface MatchingQueueProduct {
  product_id: number;
  code: string;
  name: string;
  brand: string | null;
  quantity: string | null;
  source_url: string;
}

export interface MatchingQueueItem {
  pair_id: string;
  rank: number;
  decision_state: MatchingDecisionState;
  model_score: number;
  calibrated_probability: number | null;
  baseline_score: number;
  family_id: string;
  discovery_source: string;
  reasons: string[];
  unresolved_reason: string | null;
  reviewed_label: string | null;
  left: MatchingQueueProduct;
  right: MatchingQueueProduct;
}

export interface MatchingEvaluationSummary {
  labeled_pairs_total: number;
  resolved_binary_pairs: number;
  unknown_pairs: number;
  test_pairs: number;
  test_families: number;
  baseline_average_precision: number | null;
  model_average_precision: number | null;
  baseline_precision_at_k: number | null;
  model_precision_at_k: number | null;
  high_priority_precision: number | null;
  high_priority_lcb_95: number | null;
  high_priority_yield: number;
  brier_score: number | null;
  log_loss: number | null;
  blocking_recall: number | null;
}

export interface MatchingQueueArtifact {
  schema_version: 1;
  is_experimental: true;
  is_synthetic: false;
  generated_at: string;
  expires_at: string;
  cohort: string;
  source: string;
  license: "ODbL-1.0";
  source_state_sha256: string;
  data_version: string;
  label_version: string;
  model_version: string;
  baseline_name: string;
  frozen_threshold: number;
  gate_status: "shadow_only" | "blocked" | "ready_for_review";
  gate_reasons: string[];
  probability_calibrated: boolean;
  calibration_note: string;
  evaluation_summary: MatchingEvaluationSummary;
  items: MatchingQueueItem[];
}

function nonempty(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function fraction(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1;
}

function count(value: unknown): value is number {
  return Number.isSafeInteger(value) && (value as number) >= 0;
}

function nullableText(value: unknown): value is string | null {
  return value === null || nonempty(value);
}

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every(nonempty);
}

function isSummary(value: unknown): value is MatchingEvaluationSummary {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const s = value as MatchingEvaluationSummary;
  const counts = [s.labeled_pairs_total, s.resolved_binary_pairs, s.unknown_pairs,
    s.test_pairs, s.test_families, s.high_priority_yield];
  const fractions = [s.baseline_average_precision, s.model_average_precision,
    s.baseline_precision_at_k, s.model_precision_at_k, s.high_priority_precision,
    s.high_priority_lcb_95, s.brier_score, s.blocking_recall];
  return counts.every(count) && fractions.every((v) => v === null || fraction(v)) &&
    (s.log_loss === null || (typeof s.log_loss === "number" && Number.isFinite(s.log_loss) && s.log_loss >= 0)) &&
    s.resolved_binary_pairs + s.unknown_pairs === s.labeled_pairs_total &&
    s.test_pairs <= s.resolved_binary_pairs && s.test_families <= s.test_pairs &&
    s.high_priority_yield <= s.test_pairs &&
    (s.high_priority_lcb_95 === null || (s.high_priority_precision !== null && s.high_priority_lcb_95 <= s.high_priority_precision)) &&
    (s.high_priority_yield > 0 || (s.high_priority_precision === null && s.high_priority_lcb_95 === null));
}

function isProduct(value: unknown): value is MatchingQueueProduct {
  if (!value || typeof value !== "object") return false;
  const p = value as MatchingQueueProduct;
  return (
    Number.isSafeInteger(p.product_id) &&
    p.product_id > 0 &&
    typeof p.code === "string" &&
    /^\d+$/.test(p.code) &&
    nonempty(p.name) && nullableText(p.brand) && nullableText(p.quantity) &&
    p.source_url === `https://world.openfoodfacts.org/product/${p.code}`
  );
}

export function isMatchingQueueArtifact(value: unknown): value is MatchingQueueArtifact {
  if (!value || typeof value !== "object") return false;
  const v = value as MatchingQueueArtifact;
  if (
    v.schema_version !== 1 ||
    v.is_experimental !== true ||
    v.is_synthetic !== false ||
    v.license !== "ODbL-1.0" ||
    !nonempty(v.cohort) || !nonempty(v.source) ||
    typeof v.source_state_sha256 !== "string" || !/^[0-9a-f]{64}$/.test(v.source_state_sha256) ||
    ![v.data_version, v.label_version, v.model_version, v.baseline_name, v.calibration_note].every(nonempty) ||
    !fraction(v.frozen_threshold) ||
    typeof v.generated_at !== "string" || !/(Z|[+-]\d\d:\d\d)$/.test(v.generated_at) ||
    typeof v.expires_at !== "string" || !/(Z|[+-]\d\d:\d\d)$/.test(v.expires_at) ||
    !Number.isFinite(Date.parse(v.generated_at)) ||
    !Number.isFinite(Date.parse(v.expires_at)) ||
    !["shadow_only", "blocked", "ready_for_review"].includes(v.gate_status) ||
    Date.parse(v.expires_at) <= Date.parse(v.generated_at) ||
    !strings(v.gate_reasons) ||
    typeof v.probability_calibrated !== "boolean" ||
    !isSummary(v.evaluation_summary) ||
    !Array.isArray(v.items) || v.items.length > 48
  ) {
    return false;
  }
  if (v.gate_status === "ready_for_review") {
    const s = v.evaluation_summary;
    if (v.gate_reasons.length || !v.probability_calibrated || !s.high_priority_yield ||
      s.high_priority_precision === null || s.high_priority_precision < 0.95 ||
      s.high_priority_lcb_95 === null || s.high_priority_lcb_95 < 0.90) return false;
  } else if (!v.gate_reasons.length) return false;
  const pairs = new Set<string>();
  const ranks = new Set<number>();
  return v.items.every(
    (item) =>
      item &&
      nonempty(item.pair_id) &&
      !pairs.has(item.pair_id) && Boolean(pairs.add(item.pair_id)) &&
      !ranks.has(item.rank) && Boolean(ranks.add(item.rank)) &&
      Number.isSafeInteger(item.rank) &&
      item.rank >= 1 &&
      ["priority_review", "review_needed", "abstain_unresolved", "low_priority"].includes(
        item.decision_state,
      ) &&
      fraction(item.model_score) && fraction(item.baseline_score) &&
      (v.probability_calibrated ? fraction(item.calibrated_probability) : item.calibrated_probability === null) &&
      nonempty(item.family_id) && nonempty(item.discovery_source) &&
      strings(item.reasons) && nullableText(item.unresolved_reason) &&
      (item.reviewed_label === null || ["unknown", "different_variant", "comparable_variant", "coexisting_package_size", "confirmed_successor"].includes(item.reviewed_label)) &&
      (item.decision_state !== "abstain_unresolved" || nonempty(item.unresolved_reason)) &&
      isProduct(item.left) &&
      isProduct(item.right) && item.left.product_id < item.right.product_id &&
      item.pair_id === `${item.left.product_id}::${item.right.product_id}`,
  );
}

export function matchingQueueLoadState(artifact: MatchingQueueArtifact, now = Date.now()): "ready" | "expired" | "unavailable" {
  if (Date.parse(artifact.generated_at) > now + 300_000) return "unavailable";
  return now >= Date.parse(artifact.expires_at) ? "expired" : "ready";
}
