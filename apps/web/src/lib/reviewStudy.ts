import type { MatchingQueueProduct } from "./matchingQueue.ts";
import {
  IDLE_PAUSE_MS,
  MAX_ACTIVE_DURATION_MS,
  REVIEW_DECISIONS,
  ReviewEventError,
  appendReviewEvent,
  createEmptyReviewLog,
  createLocalOperatorEvent,
  createReviewTimerState,
  getActiveDurationMs,
  pauseReviewTimer,
  recordReviewActivity,
  resolvePairDecision,
  resumeReviewTimer,
  switchReviewTimerPair,
  tickReviewTimer,
  type ReviewDecision,
  type ReviewEvent,
  type ReviewLogState,
  type ReviewTimerState,
  type StorageLike,
} from "./matchingReview.ts";

export {
  IDLE_PAUSE_MS,
  MAX_ACTIVE_DURATION_MS,
  REVIEW_DECISIONS,
  createEmptyReviewLog,
  createReviewTimerState,
  getActiveDurationMs,
  pauseReviewTimer,
  recordReviewActivity,
  resolvePairDecision,
  resumeReviewTimer,
  switchReviewTimerPair,
  tickReviewTimer,
  type ReviewDecision,
  type ReviewEvent,
  type ReviewLogState,
  type ReviewTimerState,
  type StorageLike,
};

export const BLIND_REVIEW_STUDY_STORAGE_KEY = "sd-matching-blind-study-v1";
export const BLIND_REVIEW_FILE_LIMIT = 4_194_304;

export type StudyMode = "practice" | "prospective";
export type BlindStudySessionStatus = "in_progress" | "completed" | "incomplete_export";

export const FORBIDDEN_BLIND_PACK_KEYS: ReadonlySet<string> = new Set([
  "arm",
  "arm_a",
  "arm_b",
  "arm_a_rules",
  "arm_b_frozen_model",
  "arm_rank",
  "model_score",
  "baseline_score",
  "calibrated_probability",
  "decision_state",
  "reasons",
  "unresolved_reason",
  "family_id",
  "pilot_pair_status",
  "reviewed_label",
  "score_kind",
  "frozen_threshold",
  "seed",
  "component_id",
]);

const ALLOWED_PACK_KEYS: ReadonlySet<string> = new Set([
  "schema_version",
  "kind",
  "study_id",
  "study_mode",
  "created_at",
  "cutoff_at",
  "cohort",
  "source",
  "license",
  "capture_id",
  "capture_sha256",
  "source_state_sha256",
  "candidate_generator",
  "min_candidate_score",
  "budget_per_arm",
  "total_assigned_items",
  "evaluator_manifest_sha256",
  "pack_content_sha256",
  "items",
]);

const ALLOWED_ITEM_KEYS: ReadonlySet<string> = new Set([
  "assignment_item_id",
  "presentation_order",
  "pair_id",
  "left",
  "right",
]);

const ALLOWED_PRODUCT_KEYS: ReadonlySet<string> = new Set([
  "product_id",
  "code",
  "name",
  "brand",
  "quantity",
  "source_url",
]);

const ALLOWED_SESSION_KEYS: ReadonlySet<string> = new Set([
  "schema_version",
  "kind",
  "study_id",
  "study_mode",
  "cohort",
  "source_state_sha256",
  "pack_content_sha256",
  "evaluator_manifest_sha256",
  "session_status",
  "assigned_total",
  "completed_unique_pairs",
  "started_at",
  "exported_at",
  "events",
]);

const ALLOWED_UI_STATE_KEYS: ReadonlySet<string> = new Set([
  "current_item_index",
  "current_pair_id",
  "is_manually_paused",
  "in_flight_pair_timers",
]);

const ALLOWED_STORAGE_V1_KEYS: ReadonlySet<string> = new Set([
  "schema_version",
  "kind",
  "pack",
  "session",
]);

const ALLOWED_STORAGE_V2_KEYS: ReadonlySet<string> = new Set([
  "schema_version",
  "kind",
  "pack",
  "session",
  "ui_state",
]);

const HEX64_RE = /^[0-9a-f]{64}$/;
const DIGITS_RE = /^\d+$/;
const CONTROL_RE = /[\u0000-\u001f\u007f]/;
const TZ_ISO_RE = /(Z|[+-]\d\d:\d\d)$/;

export interface BlindReviewItem {
  assignment_item_id: string;
  presentation_order: number;
  pair_id: string;
  left: MatchingQueueProduct;
  right: MatchingQueueProduct;
}

export interface BlindReviewPack {
  schema_version: 1;
  kind: "matching_blind_review_pack";
  study_id: string;
  study_mode: StudyMode;
  created_at: string;
  cutoff_at: string | null;
  cohort: string;
  source: string;
  license: "ODbL-1.0";
  capture_id: string;
  capture_sha256: string;
  source_state_sha256: string;
  candidate_generator: string;
  min_candidate_score: number;
  budget_per_arm: number;
  total_assigned_items: number;
  evaluator_manifest_sha256: string;
  pack_content_sha256: string;
  items: BlindReviewItem[];
}

export interface BlindReviewSessionExport {
  schema_version: 1;
  kind: "matching_blind_study_session";
  study_id: string;
  study_mode: StudyMode;
  cohort: string;
  source_state_sha256: string;
  pack_content_sha256: string;
  evaluator_manifest_sha256: string;
  session_status: BlindStudySessionStatus;
  assigned_total: number;
  completed_unique_pairs: number;
  started_at: string;
  exported_at: string;
  events: ReviewEvent[];
}

export interface BlindStudyUiState {
  current_item_index: number;
  current_pair_id: string | null;
  is_manually_paused: boolean;
  in_flight_pair_timers: Record<string, number>;
}

export interface BlindStudyState {
  pack: BlindReviewPack;
  started_at: string;
  log: ReviewLogState;
  ui_state: BlindStudyUiState;
}

export interface BlindStudyProgress {
  assignedTotal: number;
  completedUniquePairs: number;
  remainingPairs: number;
  completionRate: number;
  sessionStatus: BlindStudySessionStatus;
  totalActiveDurationMs: number;
  correctionCount: number;
  completedPairIds: ReadonlySet<string>;
}

export type BlindStudyErrorCode =
  | "file_too_large"
  | "invalid_json"
  | "queue_artifact_rejected"
  | "evaluator_manifest_rejected"
  | "session_artifact_rejected"
  | "leakage_detected"
  | "tampered_pack_hash"
  | "invalid_pack_schema"
  | "invalid_session_schema"
  | "session_pack_mismatch"
  | "unknown_pack_pair"
  | "invalid_event";

export class BlindStudyError extends Error {
  readonly code: BlindStudyErrorCode;

  constructor(code: BlindStudyErrorCode, message: string) {
    super(message);
    this.name = "BlindStudyError";
    this.code = code;
  }
}

const SHA256_K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

const SHA256_INIT = new Uint32Array([
  0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
]);

function rotr(value: number, bits: number): number {
  return (value >>> bits) | (value << (32 - bits));
}

/** Computes lowercase hex SHA-256 over UTF-8 text without Node or WebCrypto dependencies. */
export function sha256HexUtf8(text: string): string {
  const input = new TextEncoder().encode(text);
  const bitLen = input.length * 8;
  const paddedLen = Math.ceil((input.length + 9) / 64) * 64;
  const padded = new Uint8Array(paddedLen);
  padded.set(input, 0);
  padded[input.length] = 0x80;

  const view = new DataView(padded.buffer);
  const highBits = Math.floor(bitLen / 0x1_0000_0000);
  const lowBits = bitLen >>> 0;
  view.setUint32(paddedLen - 8, highBits, false);
  view.setUint32(paddedLen - 4, lowBits, false);

  const hash = new Uint32Array(SHA256_INIT);
  const w = new Uint32Array(64);

  for (let offset = 0; offset < paddedLen; offset += 64) {
    for (let i = 0; i < 16; i += 1) {
      w[i] = view.getUint32(offset + i * 4, false);
    }
    for (let i = 16; i < 64; i += 1) {
      const s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >>> 3);
      const s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
    }

    let a = hash[0];
    let b = hash[1];
    let c = hash[2];
    let d = hash[3];
    let e = hash[4];
    let f = hash[5];
    let g = hash[6];
    let h = hash[7];

    for (let i = 0; i < 64; i += 1) {
      const s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const temp1 = (h + s1 + ch + SHA256_K[i] + w[i]) >>> 0;
      const s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const temp2 = (s0 + maj) >>> 0;

      h = g;
      g = f;
      f = e;
      e = (d + temp1) >>> 0;
      d = c;
      c = b;
      b = a;
      a = (temp1 + temp2) >>> 0;
    }

    hash[0] = (hash[0] + a) >>> 0;
    hash[1] = (hash[1] + b) >>> 0;
    hash[2] = (hash[2] + c) >>> 0;
    hash[3] = (hash[3] + d) >>> 0;
    hash[4] = (hash[4] + e) >>> 0;
    hash[5] = (hash[5] + f) >>> 0;
    hash[6] = (hash[6] + g) >>> 0;
    hash[7] = (hash[7] + h) >>> 0;
  }

  let out = "";
  for (let i = 0; i < 8; i += 1) {
    out += hash[i].toString(16).padStart(8, "0");
  }
  return out;
}

function compareCodePoints(a: string, b: string): number {
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    const cpA = a.codePointAt(i) ?? 0;
    const cpB = b.codePointAt(j) ?? 0;
    if (cpA !== cpB) return cpA < cpB ? -1 : 1;
    i += cpA > 0xffff ? 2 : 1;
    j += cpB > 0xffff ? 2 : 1;
  }
  if (a.length === b.length) return 0;
  return a.length < b.length ? -1 : 1;
}

/**
 * Serializes JSON deterministically matching Python's `json.dumps(..., sort_keys=True,
 * separators=(",", ":"), ensure_ascii=False)` with whole-number floats normalized to integers.
 */
export function canonicalJsonStringify(value: unknown): string {
  if (value === null || typeof value !== "object") {
    if (typeof value === "number") {
      if (!Number.isFinite(value)) {
        throw new BlindStudyError("invalid_pack_schema", "Non-finite numbers are invalid in canonical JSON");
      }
      return JSON.stringify(Object.is(value, -0) ? 0 : value);
    }
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    const parts = value.map((item) => (item === undefined ? "null" : canonicalJsonStringify(item)));
    return `[${parts.join(",")}]`;
  }
  const obj = value as Record<string, unknown>;
  const keys = Object.keys(obj)
    .filter((key) => obj[key] !== undefined)
    .sort(compareCodePoints);
  const entries = keys.map((key) => `${JSON.stringify(key)}:${canonicalJsonStringify(obj[key])}`);
  return `{${entries.join(",")}}`;
}

/**
 * Computes `pack_content_sha256` by omitting the top-level `pack_content_sha256` key,
 * recursively sorting keys by Unicode code point, and hashing compact UTF-8 JSON.
 */
export function computeBlindPackContentSha256(pack: Record<string, unknown>): string {
  const withoutDigest: Record<string, unknown> = {};
  for (const [key, val] of Object.entries(pack)) {
    if (key !== "pack_content_sha256") {
      withoutDigest[key] = val;
    }
  }
  return sha256HexUtf8(canonicalJsonStringify(withoutDigest));
}

function findForbiddenKeysRecursive(value: unknown, path = "$"): string[] {
  const hits: string[] = [];
  if (!value || typeof value !== "object") return hits;
  if (Array.isArray(value)) {
    for (let i = 0; i < value.length; i += 1) {
      hits.push(...findForbiddenKeysRecursive(value[i], `${path}[${i}]`));
    }
    return hits;
  }
  for (const [key, child] of Object.entries(value as Record<string, unknown>)) {
    if (FORBIDDEN_BLIND_PACK_KEYS.has(key)) {
      hits.push(`${path}.${key}`);
    }
    hits.push(...findForbiddenKeysRecursive(child, `${path}.${key}`));
  }
  return hits;
}

function isNonEmptySafeString(value: unknown): value is string {
  return typeof value === "string" && !CONTROL_RE.test(value) && value.trim().length > 0;
}

function isNullableSafeText(value: unknown): value is string | null {
  return value === null || isNonEmptySafeString(value);
}

function isTzIsoTimestamp(value: unknown): value is string {
  if (typeof value !== "string" || !TZ_ISO_RE.test(value)) return false;
  return Number.isFinite(Date.parse(value));
}

function isHex64(value: unknown): value is string {
  return typeof value === "string" && HEX64_RE.test(value);
}

function assertAllowedKeys(
  obj: Record<string, unknown>,
  allowed: ReadonlySet<string>,
  label: string,
  errorCode: BlindStudyErrorCode,
): void {
  for (const key of Object.keys(obj)) {
    if (!allowed.has(key)) {
      throw new BlindStudyError(errorCode, `Unexpected field in ${label}: ${key}`);
    }
  }
}

function parseBlindProduct(raw: unknown, label: string): MatchingQueueProduct {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new BlindStudyError("invalid_pack_schema", `${label} product must be an object`);
  }
  const p = raw as Record<string, unknown>;
  assertAllowedKeys(p, ALLOWED_PRODUCT_KEYS, label, "invalid_pack_schema");
  if (
    !Number.isSafeInteger(p.product_id) ||
    (p.product_id as number) <= 0 ||
    typeof p.code !== "string" ||
    !DIGITS_RE.test(p.code) ||
    !isNonEmptySafeString(p.name) ||
    !isNullableSafeText(p.brand) ||
    !isNullableSafeText(p.quantity) ||
    p.source_url !== `https://world.openfoodfacts.org/product/${p.code}`
  ) {
    throw new BlindStudyError("invalid_pack_schema", `Invalid product metadata in ${label}`);
  }
  return {
    product_id: p.product_id as number,
    code: p.code,
    name: p.name.trim(),
    brand: p.brand === null ? null : p.brand.trim(),
    quantity: p.quantity === null ? null : p.quantity.trim(),
    source_url: p.source_url as string,
  };
}

function parseJsonObjectWithLimit(
  raw: string,
  invalidCode: BlindStudyErrorCode,
): Record<string, unknown> {
  if (
    raw.length > BLIND_REVIEW_FILE_LIMIT ||
    new TextEncoder().encode(raw).byteLength > BLIND_REVIEW_FILE_LIMIT
  ) {
    throw new BlindStudyError("file_too_large", "JSON input exceeds the 4 MiB safety limit");
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    throw new BlindStudyError("invalid_json", "Input is not valid JSON");
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new BlindStudyError(invalidCode, "JSON root must be an object");
  }
  return parsed as Record<string, unknown>;
}

/**
 * Validates and parses a BlindReviewPack JSON string. Rejects queue artifacts,
 * evaluator manifests, session files, forbidden arm/score/family leakage, and hash tampering.
 */
export function parseBlindReviewPackJson(raw: string): BlindReviewPack {
  const obj = parseJsonObjectWithLimit(raw, "invalid_pack_schema");

  if (
    obj.kind === "matching_study_evaluator_manifest" ||
    "component_assignments" in obj ||
    "item_mappings" in obj
  ) {
    throw new BlindStudyError(
      "evaluator_manifest_rejected",
      "Private evaluator manifests cannot be loaded in the blinded reviewer UI",
    );
  }

  if (
    obj.kind === "matching_queue" ||
    ("is_experimental" in obj && "evaluation_summary" in obj) ||
    "gate_status" in obj
  ) {
    throw new BlindStudyError(
      "queue_artifact_rejected",
      "Matching queue artifacts contain unblinded model scores and cannot be loaded here",
    );
  }

  if (obj.kind === "matching_blind_study_session" || obj.kind === "matching_review_log") {
    throw new BlindStudyError(
      "session_artifact_rejected",
      "Load a blind review pack first; this file is a review session or log export",
    );
  }

  const leakageHits = findForbiddenKeysRecursive(obj);
  if (leakageHits.length > 0) {
    throw new BlindStudyError(
      "leakage_detected",
      `Pack rejected due to forbidden unblinded fields: ${leakageHits.slice(0, 5).join(", ")}`,
    );
  }

  assertAllowedKeys(obj, ALLOWED_PACK_KEYS, "BlindReviewPack", "invalid_pack_schema");

  if (obj.schema_version !== 1 || obj.kind !== "matching_blind_review_pack") {
    throw new BlindStudyError("invalid_pack_schema", "Expected schema_version=1 and matching_blind_review_pack");
  }
  if (obj.study_mode !== "practice" && obj.study_mode !== "prospective") {
    throw new BlindStudyError("invalid_pack_schema", "study_mode must be practice or prospective");
  }
  if (
    !isNonEmptySafeString(obj.study_id) ||
    !isTzIsoTimestamp(obj.created_at) ||
    !(obj.cutoff_at === null || isTzIsoTimestamp(obj.cutoff_at)) ||
    !isNonEmptySafeString(obj.cohort) ||
    !isNonEmptySafeString(obj.source) ||
    obj.license !== "ODbL-1.0" ||
    !isNonEmptySafeString(obj.capture_id) ||
    !isHex64(obj.capture_sha256) ||
    !isHex64(obj.source_state_sha256) ||
    !isNonEmptySafeString(obj.candidate_generator) ||
    typeof obj.min_candidate_score !== "number" ||
    !Number.isFinite(obj.min_candidate_score) ||
    obj.min_candidate_score < 0 ||
    obj.min_candidate_score > 1 ||
    !Number.isSafeInteger(obj.budget_per_arm) ||
    (obj.budget_per_arm as number) < 1 ||
    !Number.isSafeInteger(obj.total_assigned_items) ||
    (obj.total_assigned_items as number) !== (obj.budget_per_arm as number) * 2 ||
    !isHex64(obj.evaluator_manifest_sha256) ||
    !isHex64(obj.pack_content_sha256) ||
    !Array.isArray(obj.items)
  ) {
    throw new BlindStudyError("invalid_pack_schema", "BlindReviewPack metadata failed validation");
  }

  if (obj.items.length !== obj.total_assigned_items) {
    throw new BlindStudyError(
      "invalid_pack_schema",
      "total_assigned_items must equal items.length",
    );
  }

  const seenItemIds = new Set<string>();
  const seenOrders = new Set<number>();
  const seenPairs = new Set<string>();
  const parsedItems: BlindReviewItem[] = [];

  for (let i = 0; i < obj.items.length; i += 1) {
    const rawItem = obj.items[i];
    if (!rawItem || typeof rawItem !== "object" || Array.isArray(rawItem)) {
      throw new BlindStudyError("invalid_pack_schema", `Item at index ${i} must be an object`);
    }
    const itemObj = rawItem as Record<string, unknown>;
    assertAllowedKeys(itemObj, ALLOWED_ITEM_KEYS, `items[${i}]`, "invalid_pack_schema");

    if (
      !isNonEmptySafeString(itemObj.assignment_item_id) ||
      !Number.isSafeInteger(itemObj.presentation_order) ||
      (itemObj.presentation_order as number) < 1 ||
      (itemObj.presentation_order as number) > (obj.total_assigned_items as number) ||
      !isNonEmptySafeString(itemObj.pair_id)
    ) {
      throw new BlindStudyError("invalid_pack_schema", `Invalid assignment item fields at index ${i}`);
    }

    const left = parseBlindProduct(itemObj.left, `items[${i}].left`);
    const right = parseBlindProduct(itemObj.right, `items[${i}].right`);
    if (left.product_id >= right.product_id) {
      throw new BlindStudyError("invalid_pack_schema", `Product IDs must satisfy left < right at index ${i}`);
    }
    const expectedPairId = `${left.product_id}::${right.product_id}`;
    if (itemObj.pair_id !== expectedPairId) {
      throw new BlindStudyError("invalid_pack_schema", `pair_id mismatch at index ${i}`);
    }

    const itemId = itemObj.assignment_item_id.trim();
    const order = itemObj.presentation_order as number;
    if (seenItemIds.has(itemId) || seenOrders.has(order) || seenPairs.has(expectedPairId)) {
      throw new BlindStudyError("invalid_pack_schema", `Duplicate item ID, order, or pair_id at index ${i}`);
    }
    seenItemIds.add(itemId);
    seenOrders.add(order);
    seenPairs.add(expectedPairId);

    parsedItems.push({
      assignment_item_id: itemId,
      presentation_order: order,
      pair_id: expectedPairId,
      left,
      right,
    });
  }

  const computedHash = computeBlindPackContentSha256(obj);
  if (computedHash !== obj.pack_content_sha256) {
    throw new BlindStudyError(
      "tampered_pack_hash",
      "Pack canonical SHA-256 verification failed; the pack may be modified or corrupted",
    );
  }

  parsedItems.sort((a, b) => a.presentation_order - b.presentation_order);

  return {
    schema_version: 1,
    kind: "matching_blind_review_pack",
    study_id: obj.study_id.trim(),
    study_mode: obj.study_mode,
    created_at: obj.created_at,
    cutoff_at: obj.cutoff_at,
    cohort: obj.cohort.trim(),
    source: obj.source.trim(),
    license: "ODbL-1.0",
    capture_id: obj.capture_id.trim(),
    capture_sha256: obj.capture_sha256,
    source_state_sha256: obj.source_state_sha256,
    candidate_generator: obj.candidate_generator.trim(),
    min_candidate_score: obj.min_candidate_score,
    budget_per_arm: obj.budget_per_arm as number,
    total_assigned_items: obj.total_assigned_items as number,
    evaluator_manifest_sha256: obj.evaluator_manifest_sha256,
    pack_content_sha256: obj.pack_content_sha256,
    items: parsedItems,
  };
}

export function getNextUnreviewedStudyIndex(
  pack: BlindReviewPack,
  log: ReviewLogState,
): number {
  if (pack.items.length === 0) return 0;
  for (let idx = 0; idx < pack.items.length; idx += 1) {
    const item = pack.items[idx];
    const resolved = resolvePairDecision(
      log,
      item.pair_id,
      pack.pack_content_sha256,
      pack.source_state_sha256,
    );
    if (resolved.active_event === null || resolved.is_stale) {
      return idx;
    }
  }
  return pack.items.length - 1;
}

export function getMaxNavigableStudyIndex(
  pack: BlindReviewPack,
  log: ReviewLogState,
): number {
  return getNextUnreviewedStudyIndex(pack, log);
}

export function createDefaultBlindStudyUiState(
  pack: BlindReviewPack,
  log: ReviewLogState,
): BlindStudyUiState {
  const nextIdx = getNextUnreviewedStudyIndex(pack, log);
  return {
    current_item_index: nextIdx,
    current_pair_id: pack.items[nextIdx]?.pair_id ?? null,
    is_manually_paused: false,
    in_flight_pair_timers: {},
  };
}

function normalizeInFlightTimers(
  rawTimers: unknown,
  pack: BlindReviewPack,
  strict: boolean,
): Record<string, number> {
  if (!rawTimers || typeof rawTimers !== "object" || Array.isArray(rawTimers)) {
    if (strict) {
      throw new BlindStudyError("invalid_session_schema", "Invalid stored in_flight_pair_timers");
    }
    return {};
  }
  const validPairs = new Set(pack.items.map((item) => item.pair_id));
  const out: Record<string, number> = {};
  for (const [pairId, ms] of Object.entries(rawTimers as Record<string, unknown>)) {
    if (!validPairs.has(pairId)) {
      if (strict) {
        throw new BlindStudyError(
          "invalid_session_schema",
          `Unknown pair_id in stored in_flight_pair_timers: ${pairId}`,
        );
      }
      continue;
    }
    if (
      typeof ms !== "number" ||
      !Number.isFinite(ms) ||
      !Number.isInteger(ms) ||
      ms < 0 ||
      ms > MAX_ACTIVE_DURATION_MS
    ) {
      if (strict) {
        throw new BlindStudyError(
          "invalid_session_schema",
          `Out-of-bounds timer ms for pair ${pairId}`,
        );
      }
      continue;
    }
    if (ms > 0) {
      out[pairId] = ms;
    }
  }
  return out;
}

function validateBlindStudyUiState(
  pack: BlindReviewPack,
  log: ReviewLogState,
  rawUi: unknown,
): BlindStudyUiState {
  if (!rawUi || typeof rawUi !== "object" || Array.isArray(rawUi)) {
    throw new BlindStudyError("invalid_session_schema", "Stored ui_state must be an object");
  }
  const uiObj = rawUi as Record<string, unknown>;
  assertAllowedKeys(uiObj, ALLOWED_UI_STATE_KEYS, "ui_state", "invalid_session_schema");

  const maxIdx = getMaxNavigableStudyIndex(pack, log);
  const idx = uiObj.current_item_index;
  if (
    !Number.isSafeInteger(idx) ||
    (idx as number) < 0 ||
    (idx as number) >= pack.items.length ||
    (idx as number) > maxIdx
  ) {
    throw new BlindStudyError("invalid_session_schema", "Stored current_item_index is out of bounds");
  }
  const expectedPairId = pack.items[idx as number].pair_id;
  if (uiObj.current_pair_id !== expectedPairId) {
    throw new BlindStudyError(
      "invalid_session_schema",
      "Stored current_pair_id does not match current_item_index",
    );
  }
  if (typeof uiObj.is_manually_paused !== "boolean") {
    throw new BlindStudyError("invalid_session_schema", "Stored is_manually_paused must be boolean");
  }
  return {
    current_item_index: idx as number,
    current_pair_id: expectedPairId,
    is_manually_paused: uiObj.is_manually_paused,
    in_flight_pair_timers: normalizeInFlightTimers(uiObj.in_flight_pair_timers, pack, true),
  };
}

export function updateBlindStudyUiState(
  state: BlindStudyState,
  updates: {
    currentItemIndex?: number;
    isManuallyPaused?: boolean;
    inFlightPairTimers?: Record<string, number>;
  },
): BlindStudyState {
  const maxIdx = getMaxNavigableStudyIndex(state.pack, state.log);
  const rawIdx = updates.currentItemIndex ?? state.ui_state.current_item_index;
  const clampedIdx =
    state.pack.items.length === 0 ? 0 : Math.max(0, Math.min(maxIdx, Math.trunc(rawIdx)));
  const pairId = state.pack.items[clampedIdx]?.pair_id ?? null;
  const nextTimers = normalizeInFlightTimers(
    updates.inFlightPairTimers ?? state.ui_state.in_flight_pair_timers,
    state.pack,
    false,
  );
  return {
    ...state,
    ui_state: {
      current_item_index: clampedIdx,
      current_pair_id: pairId,
      is_manually_paused: updates.isManuallyPaused ?? state.ui_state.is_manually_paused,
      in_flight_pair_timers: nextTimers,
    },
  };
}

export function createBlindStudySession(
  pack: BlindReviewPack,
  startedAt = new Date().toISOString(),
): BlindStudyState {
  const emptyLog = createEmptyReviewLog();
  return {
    pack,
    started_at: startedAt,
    log: emptyLog,
    ui_state: createDefaultBlindStudyUiState(pack, emptyLog),
  };
}

/** Computes unique completion progress over assigned pack pairs without double-counting revisions. */
export function computeBlindStudyProgress(state: BlindStudyState): BlindStudyProgress {
  const { pack, log } = state;
  const completedPairIds = new Set<string>();
  let correctionCount = 0;

  for (const item of pack.items) {
    const resolved = resolvePairDecision(
      log,
      item.pair_id,
      pack.pack_content_sha256,
      pack.source_state_sha256,
    );
    if (resolved.active_event !== null && !resolved.is_stale) {
      completedPairIds.add(item.pair_id);
    }
    correctionCount += resolved.correction_count;
  }

  let totalActiveDurationMs = 0;
  const packPairSet = new Set(pack.items.map((item) => item.pair_id));
  for (const ev of log.events) {
    if (
      packPairSet.has(ev.pair_id) &&
      ev.source_artifact_sha256 === pack.pack_content_sha256 &&
      ev.source_state_sha256 === pack.source_state_sha256 &&
      ev.active_duration_ms !== null
    ) {
      totalActiveDurationMs += ev.active_duration_ms;
    }
  }

  const assignedTotal = pack.total_assigned_items;
  const completedUniquePairs = completedPairIds.size;
  const remainingPairs = Math.max(0, assignedTotal - completedUniquePairs);
  const completionRate = assignedTotal > 0 ? completedUniquePairs / assignedTotal : 0;
  const sessionStatus: BlindStudySessionStatus =
    completedUniquePairs >= assignedTotal ? "completed" : "in_progress";

  return {
    assignedTotal,
    completedUniquePairs,
    remainingPairs,
    completionRate,
    sessionStatus,
    totalActiveDurationMs,
    correctionCount,
    completedPairIds,
  };
}

export interface RecordBlindDecisionParams {
  eventId: string;
  item: BlindReviewItem;
  decision: ReviewDecision;
  reviewerId: string;
  rationale: string;
  recordedAt?: string;
  activeDurationMs?: number | null;
  evidenceCaseId?: string | null;
  evidenceConfirmed?: boolean | null;
}

/**
 * Records an append-only local operator decision bound to the active blind pack hashes,
 * automatically chaining `supersedes_event_id` when revising an existing operator decision.
 */
export function recordBlindStudyDecision(
  state: BlindStudyState,
  params: RecordBlindDecisionParams,
): { state: BlindStudyState; event: ReviewEvent } {
  const { pack, log } = state;
  const packMatch = pack.items.find((entry) => entry.pair_id === params.item.pair_id);
  if (!packMatch) {
    throw new BlindStudyError(
      "unknown_pack_pair",
      `Pair ${params.item.pair_id} is not assigned in the active blind review pack`,
    );
  }

  const resolved = resolvePairDecision(
    log,
    params.item.pair_id,
    pack.pack_content_sha256,
    pack.source_state_sha256,
  );
  const activeOperator =
    resolved.active_event && resolved.active_event.reviewer_role === "operator"
      ? resolved.active_event
      : null;

  // Reuse matchingReview's local operator factory with only blinded pair/product fields.
  const blindedItemAdapter = {
    pair_id: params.item.pair_id,
    left: params.item.left,
    right: params.item.right,
  } as unknown as Parameters<typeof createLocalOperatorEvent>[0]["item"];

  try {
    const event = createLocalOperatorEvent({
      eventId: params.eventId,
      item: blindedItemAdapter,
      cohort: pack.cohort,
      artifactSha256: pack.pack_content_sha256,
      sourceStateSha256: pack.source_state_sha256,
      decision: params.decision,
      reviewerId: params.reviewerId,
      rationale: params.rationale,
      recordedAt: params.recordedAt,
      supersedesEventId: activeOperator ? activeOperator.event_id : null,
      activeDurationMs: params.activeDurationMs ?? null,
      evidenceCaseId: params.evidenceCaseId,
      evidenceConfirmed: params.evidenceConfirmed,
    });

    const appended = appendReviewEvent(log, event, {
      expectedArtifactSha256: pack.pack_content_sha256,
      expectedStateSha256: pack.source_state_sha256,
      expectedCodes: [params.item.left.code, params.item.right.code],
    });

    const nextTimers = { ...(state.ui_state?.in_flight_pair_timers ?? {}) };
    delete nextTimers[params.item.pair_id];
    const maxIdx = getMaxNavigableStudyIndex(pack, appended.log);
    const currentIdx = Math.max(0, Math.min(maxIdx, state.ui_state?.current_item_index ?? 0));

    return {
      state: {
        ...state,
        log: appended.log,
        ui_state: {
          current_item_index: currentIdx,
          current_pair_id: pack.items[currentIdx]?.pair_id ?? null,
          is_manually_paused: state.ui_state?.is_manually_paused ?? false,
          in_flight_pair_timers: nextTimers,
        },
      },
      event: appended.event,
    };
  } catch (err) {
    if (err instanceof ReviewEventError) {
      throw new BlindStudyError("invalid_event", err.message);
    }
    throw err;
  }
}

export function buildBlindStudySessionExport(
  state: BlindStudyState,
  options: {
    mode?: "auto" | "in_progress" | "incomplete_export";
    exportedAt?: string;
  } = {},
): BlindReviewSessionExport {
  const progress = computeBlindStudyProgress(state);
  const mode = options.mode ?? "auto";
  let sessionStatus: BlindStudySessionStatus;
  if (progress.completedUniquePairs >= progress.assignedTotal) {
    sessionStatus = "completed";
  } else if (mode === "in_progress") {
    sessionStatus = "in_progress";
  } else {
    sessionStatus = "incomplete_export";
  }

  return {
    schema_version: 1,
    kind: "matching_blind_study_session",
    study_id: state.pack.study_id,
    study_mode: state.pack.study_mode,
    cohort: state.pack.cohort,
    source_state_sha256: state.pack.source_state_sha256,
    pack_content_sha256: state.pack.pack_content_sha256,
    evaluator_manifest_sha256: state.pack.evaluator_manifest_sha256,
    session_status: sessionStatus,
    assigned_total: progress.assignedTotal,
    completed_unique_pairs: progress.completedUniquePairs,
    started_at: state.started_at,
    exported_at: options.exportedAt ?? new Date().toISOString(),
    events: [...state.log.events],
  };
}

export function exportBlindStudySessionJson(
  state: BlindStudyState,
  options: {
    mode?: "auto" | "in_progress" | "incomplete_export";
    exportedAt?: string;
  } = {},
): string {
  const payload = buildBlindStudySessionExport(state, options);
  return `${JSON.stringify(payload, null, 2)}\n`;
}

/**
 * Imports and validates a BlindReviewSessionExport JSON against the active BlindReviewPack,
 * rejecting cross-pack/cross-study sessions, unblinded leakage, or corrupted event logs.
 */
export function importBlindStudySessionJson(
  raw: string,
  pack: BlindReviewPack,
  existingState?: BlindStudyState,
): { state: BlindStudyState; appendedCount: number; replayedCount: number } {
  const obj = parseJsonObjectWithLimit(raw, "invalid_session_schema");

  const leakageHits = findForbiddenKeysRecursive(obj);
  if (leakageHits.length > 0) {
    throw new BlindStudyError(
      "leakage_detected",
      `Session rejected due to forbidden unblinded fields: ${leakageHits.slice(0, 5).join(", ")}`,
    );
  }

  assertAllowedKeys(obj, ALLOWED_SESSION_KEYS, "BlindReviewSessionExport", "invalid_session_schema");

  if (obj.schema_version !== 1 || obj.kind !== "matching_blind_study_session") {
    throw new BlindStudyError(
      "invalid_session_schema",
      "Expected schema_version=1 and kind=matching_blind_study_session",
    );
  }
  if (
    obj.session_status !== "in_progress" &&
    obj.session_status !== "completed" &&
    obj.session_status !== "incomplete_export"
  ) {
    throw new BlindStudyError("invalid_session_schema", "Invalid session_status");
  }
  if (
    !isTzIsoTimestamp(obj.started_at) ||
    !isTzIsoTimestamp(obj.exported_at) ||
    !Number.isSafeInteger(obj.assigned_total) ||
    !Number.isSafeInteger(obj.completed_unique_pairs) ||
    (obj.completed_unique_pairs as number) < 0 ||
    (obj.completed_unique_pairs as number) > (obj.assigned_total as number) ||
    !Array.isArray(obj.events)
  ) {
    throw new BlindStudyError("invalid_session_schema", "Invalid blind study session metadata");
  }

  if (
    obj.study_id !== pack.study_id ||
    obj.study_mode !== pack.study_mode ||
    obj.cohort !== pack.cohort ||
    obj.source_state_sha256 !== pack.source_state_sha256 ||
    obj.pack_content_sha256 !== pack.pack_content_sha256 ||
    obj.evaluator_manifest_sha256 !== pack.evaluator_manifest_sha256 ||
    obj.assigned_total !== pack.total_assigned_items
  ) {
    throw new BlindStudyError(
      "session_pack_mismatch",
      "Imported session does not match the active blind review pack hashes or study metadata",
    );
  }

  const itemByPair = new Map(pack.items.map((item) => [item.pair_id, item]));
  let importedOnlyLog = createEmptyReviewLog();
  let stagedLog =
    existingState && existingState.pack.pack_content_sha256 === pack.pack_content_sha256
      ? existingState.log
      : createEmptyReviewLog();
  let appendedCount = 0;
  let replayedCount = 0;

  for (const rawEv of obj.events) {
    if (!rawEv || typeof rawEv !== "object" || Array.isArray(rawEv)) {
      throw new BlindStudyError("invalid_event", "Session event entry must be an object");
    }
    const pairId = (rawEv as Record<string, unknown>).pair_id;
    if (typeof pairId !== "string" || !itemByPair.has(pairId)) {
      throw new BlindStudyError(
        "unknown_pack_pair",
        `Session event references pair ${String(pairId)} outside the active pack`,
      );
    }
    const item = itemByPair.get(pairId)!;
    const role = (rawEv as Record<string, unknown>).reviewer_role;
    const prov = (rawEv as Record<string, unknown>).provenance;
    if (role !== "operator" || prov !== "local_operator_review") {
      throw new BlindStudyError(
        "invalid_event",
        "Browser study sessions accept local_operator_review operator events only",
      );
    }

    try {
      const validationOpts = {
        expectedArtifactSha256: pack.pack_content_sha256,
        expectedStateSha256: pack.source_state_sha256,
        expectedCodes: [item.left.code, item.right.code] as readonly [string, string],
      };
      importedOnlyLog = appendReviewEvent(importedOnlyLog, rawEv, validationOpts).log;
      const merged = appendReviewEvent(stagedLog, rawEv, validationOpts);
      stagedLog = merged.log;
      if (merged.outcome === "appended") appendedCount += 1;
      else replayedCount += 1;
    } catch (err) {
      if (err instanceof ReviewEventError) {
        throw new BlindStudyError("invalid_event", err.message);
      }
      throw err;
    }
  }

  const uiState = createDefaultBlindStudyUiState(pack, importedOnlyLog);
  const importedProgress = computeBlindStudyProgress({
    pack,
    started_at: obj.started_at,
    log: importedOnlyLog,
    ui_state: uiState,
  });
  if (importedProgress.completedUniquePairs !== obj.completed_unique_pairs) {
    throw new BlindStudyError(
      "invalid_session_schema",
      "Session completed_unique_pairs does not match resolved unique pairs in events",
    );
  }

  const nextLog = stagedLog;
  const maxIdx = getMaxNavigableStudyIndex(pack, nextLog);
  const preservedUi =
    existingState && existingState.pack.pack_content_sha256 === pack.pack_content_sha256
      ? updateBlindStudyUiState(
          {
            pack,
            started_at: existingState.started_at,
            log: nextLog,
            ui_state: existingState.ui_state,
          },
          {
            currentItemIndex: Math.min(existingState.ui_state.current_item_index, maxIdx),
          },
        ).ui_state
      : createDefaultBlindStudyUiState(pack, nextLog);

  return {
    state: {
      pack,
      started_at: existingState?.started_at ?? obj.started_at,
      log: nextLog,
      ui_state: preservedUi,
    },
    appendedCount,
    replayedCount,
  };
}

function defaultBrowserStorage(): StorageLike | null {
  try {
    if (typeof window === "undefined" || !window.localStorage) return null;
    return window.localStorage;
  } catch {
    return null;
  }
}

export function loadBlindStudyFromStorage(
  storage: StorageLike | null = defaultBrowserStorage(),
): {
  state: BlindStudyState | null;
  storageStatus: "ready" | "unavailable" | "corrupt";
  errorMessage: string | null;
} {
  if (!storage) {
    return { state: null, storageStatus: "unavailable", errorMessage: null };
  }
  let raw: string | null;
  try {
    raw = storage.getItem(BLIND_REVIEW_STUDY_STORAGE_KEY);
  } catch {
    return {
      state: null,
      storageStatus: "unavailable",
      errorMessage: "Browser storage access denied",
    };
  }
  if (!raw) {
    return { state: null, storageStatus: "ready", errorMessage: null };
  }
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new BlindStudyError("invalid_session_schema", "Stored blind study state must be an object");
    }
    const envelope = parsed as Record<string, unknown>;
    if (envelope.kind !== "matching_blind_study_storage") {
      throw new BlindStudyError("invalid_session_schema", "Invalid stored blind study envelope");
    }
    const schemaVersion = envelope.schema_version;
    if (schemaVersion === 1) {
      assertAllowedKeys(
        envelope,
        ALLOWED_STORAGE_V1_KEYS,
        "BlindStudyStorageV1",
        "invalid_session_schema",
      );
      const pack = parseBlindReviewPackJson(JSON.stringify(envelope.pack));
      const imported = importBlindStudySessionJson(JSON.stringify(envelope.session), pack);
      return { state: imported.state, storageStatus: "ready", errorMessage: null };
    }
    if (schemaVersion === 2) {
      assertAllowedKeys(
        envelope,
        ALLOWED_STORAGE_V2_KEYS,
        "BlindStudyStorageV2",
        "invalid_session_schema",
      );
      const pack = parseBlindReviewPackJson(JSON.stringify(envelope.pack));
      const imported = importBlindStudySessionJson(JSON.stringify(envelope.session), pack);
      const uiState = validateBlindStudyUiState(pack, imported.state.log, envelope.ui_state);
      return {
        state: {
          ...imported.state,
          ui_state: uiState,
        },
        storageStatus: "ready",
        errorMessage: null,
      };
    }
    throw new BlindStudyError("invalid_session_schema", "Unsupported blind study storage schema_version");
  } catch (err) {
    return {
      state: null,
      storageStatus: "corrupt",
      errorMessage: err instanceof Error ? err.message : "Stored blind study session is invalid",
    };
  }
}

export function saveBlindStudyToStorage(
  state: BlindStudyState,
  storage: StorageLike | null = defaultBrowserStorage(),
): { ok: boolean; storageStatus: "ready" | "unavailable"; errorMessage: string | null } {
  if (!storage) {
    return { ok: false, storageStatus: "unavailable", errorMessage: "Browser storage unavailable" };
  }
  try {
    const payload = {
      schema_version: 2,
      kind: "matching_blind_study_storage",
      pack: state.pack,
      session: buildBlindStudySessionExport(state, { mode: "in_progress" }),
      ui_state: state.ui_state,
    };
    storage.setItem(BLIND_REVIEW_STUDY_STORAGE_KEY, JSON.stringify(payload));
    return { ok: true, storageStatus: "ready", errorMessage: null };
  } catch (err) {
    return {
      ok: false,
      storageStatus: "unavailable",
      errorMessage: err instanceof Error ? err.message : "Failed to persist blind study session",
    };
  }
}

export function clearBlindStudyStorage(
  storage: StorageLike | null = defaultBrowserStorage(),
): { ok: boolean; storageStatus: "ready" | "unavailable" } {
  if (!storage) {
    return { ok: false, storageStatus: "unavailable" };
  }
  try {
    storage.removeItem(BLIND_REVIEW_STUDY_STORAGE_KEY);
    return { ok: true, storageStatus: "ready" };
  } catch {
    return { ok: false, storageStatus: "unavailable" };
  }
}
