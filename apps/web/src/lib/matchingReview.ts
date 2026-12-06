import type { MatchingQueueItem } from "./matchingQueue.ts";

export const MATCHING_REVIEW_STORAGE_KEY = "sd-matching-review-v1";
export const MATCHING_REVIEW_FILE_LIMIT = 2_097_152;
export const MATCHING_REVIEW_EVENT_LIMIT = 5000;
export const IDLE_PAUSE_MS = 60_000;
export const MAX_ACTIVE_DURATION_MS = 1_800_000;

export const REVIEW_DECISIONS = [
  "comparable_variant",
  "coexisting_package_size",
  "different_variant",
  "confirmed_successor",
  "unknown",
  "skip",
  "disagreement",
] as const;

export type ReviewDecision = (typeof REVIEW_DECISIONS)[number];
export type ReviewerRole = "operator" | "adjudicator" | "agent_suggestion";
export type ReviewProvenance =
  | "local_operator_review"
  | "independent_adjudication"
  | "source_metadata_suggestion";
export type ReviewAuthority =
  | "local_operator"
  | "independent_adjudication"
  | "agent_suggestion";

export const UNRESOLVED_REVIEW_DECISIONS: ReadonlySet<ReviewDecision> = new Set([
  "unknown",
  "skip",
  "disagreement",
]);

const ROLE_TO_PROVENANCE: Record<ReviewerRole, ReviewProvenance> = {
  operator: "local_operator_review",
  adjudicator: "independent_adjudication",
  agent_suggestion: "source_metadata_suggestion",
};

const ALLOWED_EVENT_KEYS = new Set([
  "schema_version",
  "event_id",
  "pair_id",
  "left_product_id",
  "right_product_id",
  "source_artifact_id",
  "source_artifact_sha256",
  "source_state_sha256",
  "source_links",
  "decision",
  "reviewer_id",
  "reviewer_role",
  "rationale",
  "recorded_at",
  "supersedes_event_id",
  "provenance",
  "active_duration_ms",
  "evidence_case_id",
  "evidence_confirmed",
]);

const HEX64_RE = /^[0-9a-f]{64}$/;
const EVENT_ID_RE = /^[A-Za-z0-9][A-Za-z0-9_.:-]{1,119}$/;
const EVIDENCE_ID_RE = /^[a-z0-9][a-z0-9_-]{1,79}$/;
const OFF_URL_RE = /^https:\/\/world\.openfoodfacts\.org\/product\/([0-9]+)$/;
const CONTROL_RE = /[\u0000-\u001f\u007f]/;
const TZ_ISO_RE = /(Z|[+-]\d\d:\d\d)$/;

export interface ReviewEvent {
  schema_version: 1;
  event_id: string;
  pair_id: string;
  left_product_id: number;
  right_product_id: number;
  source_artifact_id: string;
  source_artifact_sha256: string;
  source_state_sha256: string;
  source_links: [string, string];
  decision: ReviewDecision;
  reviewer_id: string;
  reviewer_role: ReviewerRole;
  rationale: string;
  recorded_at: string;
  supersedes_event_id: string | null;
  provenance: ReviewProvenance;
  active_duration_ms: number | null;
  evidence_case_id: string | null;
  evidence_confirmed: boolean | null;
}

export interface ReviewEventBundle {
  schema_version: 1;
  kind: "matching_review_log";
  exported_at: string;
  events: ReviewEvent[];
}

export interface DatedEvidenceReference {
  case_id: string;
  confirmed: boolean;
  has_dated_evidence: boolean;
  is_synthetic?: boolean;
  source_links?: readonly [string, string];
}

export type ReviewEventErrorCode =
  | "file_too_large"
  | "invalid_json"
  | "invalid_schema"
  | "event_limit"
  | "invalid_event"
  | "duplicate_event_conflict"
  | "missing_supersedes_reference"
  | "supersedes_pair_mismatch"
  | "forked_supersedes_conflict"
  | "agent_cannot_supersede_human"
  | "conflicting_correction_without_supersedes"
  | "stale_source_hash"
  | "source_link_code_mismatch"
  | "missing_evidence_reference";

export class ReviewEventError extends Error {
  readonly code: ReviewEventErrorCode;

  constructor(code: ReviewEventErrorCode, message: string) {
    super(message);
    this.name = "ReviewEventError";
    this.code = code;
  }
}

export interface ReviewValidationOptions {
  expectedArtifactSha256?: string | null;
  expectedStateSha256?: string | null;
  expectedCodes?: readonly [string, string] | null;
  datedEvidenceLookup?: ReadonlyMap<string, DatedEvidenceReference> | null;
}

export interface ResolvedPairDecision {
  pair_id: string;
  active_event: ReviewEvent | null;
  latest_agent_suggestion: ReviewEvent | null;
  decision: ReviewDecision | null;
  is_comparable: boolean | null;
  is_confirmed_successor: boolean;
  establishes_shrinkage: boolean;
  review_authority: ReviewAuthority | null;
  has_independent_adjudication: boolean;
  distinct_local_reviewer_ids: string[];
  is_stale: boolean;
  stale_reasons: string[];
  correction_count: number;
  history_event_ids: string[];
}

export interface ReviewLogState {
  events: readonly ReviewEvent[];
}

export interface ReviewLogSummary {
  total_events: number;
  unique_pairs: number;
  human_reviewed_pairs: number;
  stale_pairs: number;
  comparable_true_pairs: number;
  comparable_false_pairs: number;
  unknown_pairs: number;
  skip_pairs: number;
  disagreement_pairs: number;
  confirmed_successor_pairs: number;
  local_operator_pairs: number;
  independent_adjudicated_pairs: number;
  agent_suggestion_events: number;
  correction_events: number;
  timed_events: number;
  total_active_duration_ms: number;
  median_active_duration_ms: number | null;
}

export function decisionToComparable(decision: ReviewDecision): boolean | null {
  if (UNRESOLVED_REVIEW_DECISIONS.has(decision)) return null;
  if (decision === "different_variant") return false;
  return true;
}

export function establishesHistoricalShrinkage(
  decision: ReviewDecision,
  evidenceConfirmed: boolean | null,
  evidenceCaseId: string | null,
): boolean {
  return (
    decision === "confirmed_successor" &&
    evidenceConfirmed === true &&
    typeof evidenceCaseId === "string" &&
    EVIDENCE_ID_RE.test(evidenceCaseId)
  );
}

export function deriveReviewAuthority(
  role: ReviewerRole,
  provenance: ReviewProvenance,
): ReviewAuthority {
  if (role === "adjudicator" && provenance === "independent_adjudication") {
    return "independent_adjudication";
  }
  if (role === "agent_suggestion" && provenance === "source_metadata_suggestion") {
    return "agent_suggestion";
  }
  if (role === "operator" && provenance === "local_operator_review") {
    return "local_operator";
  }
  throw new ReviewEventError(
    "invalid_event",
    `Incompatible reviewer_role=${role} and provenance=${provenance}`,
  );
}

function cleanSafeText(
  value: unknown,
  fieldName: string,
  minLen: number,
  maxLen: number,
): string {
  if (typeof value !== "string" || CONTROL_RE.test(value)) {
    throw new ReviewEventError("invalid_event", `${fieldName} must be a safe string`);
  }
  const cleaned = value.trim();
  if (cleaned.length < minLen || cleaned.length > maxLen) {
    throw new ReviewEventError(
      "invalid_event",
      `${fieldName} must be between ${minLen} and ${maxLen} characters`,
    );
  }
  return cleaned;
}

function isTzIsoTimestamp(value: unknown): value is string {
  if (typeof value !== "string" || !TZ_ISO_RE.test(value)) return false;
  const ms = Date.parse(value);
  return Number.isFinite(ms);
}

function canonicalEventKey(event: ReviewEvent): string {
  const normalized: ReviewEvent = {
    ...event,
    recorded_at: new Date(Date.parse(event.recorded_at)).toISOString(),
  };
  return JSON.stringify(normalized);
}

export function validateReviewEvent(
  raw: unknown,
  options: ReviewValidationOptions = {},
): ReviewEvent {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    throw new ReviewEventError("invalid_event", "Review event must be an object");
  }
  const obj = raw as Record<string, unknown>;
  for (const key of Object.keys(obj)) {
    if (!ALLOWED_EVENT_KEYS.has(key)) {
      throw new ReviewEventError("invalid_event", `Unexpected field in review event: ${key}`);
    }
  }

  if (obj.schema_version !== 1) {
    throw new ReviewEventError("invalid_event", "schema_version must equal 1");
  }
  if (typeof obj.event_id !== "string" || !EVENT_ID_RE.test(obj.event_id)) {
    throw new ReviewEventError("invalid_event", "Invalid event_id");
  }
  const leftId = obj.left_product_id;
  const rightId = obj.right_product_id;
  if (
    !Number.isSafeInteger(leftId) ||
    !Number.isSafeInteger(rightId) ||
    (leftId as number) < 1 ||
    (rightId as number) < 1 ||
    (leftId as number) >= (rightId as number)
  ) {
    throw new ReviewEventError("invalid_event", "Product IDs must satisfy 1 <= left < right");
  }
  const expectedPairId = `${leftId}::${rightId}`;
  if (obj.pair_id !== expectedPairId) {
    throw new ReviewEventError("invalid_event", `pair_id must equal ${expectedPairId}`);
  }

  const sourceArtifactId = cleanSafeText(obj.source_artifact_id, "source_artifact_id", 1, 160);
  if (
    typeof obj.source_artifact_sha256 !== "string" ||
    !HEX64_RE.test(obj.source_artifact_sha256)
  ) {
    throw new ReviewEventError("invalid_event", "source_artifact_sha256 must be 64 hex chars");
  }
  if (typeof obj.source_state_sha256 !== "string" || !HEX64_RE.test(obj.source_state_sha256)) {
    throw new ReviewEventError("invalid_event", "source_state_sha256 must be 64 hex chars");
  }

  if (!Array.isArray(obj.source_links) || obj.source_links.length !== 2) {
    throw new ReviewEventError("invalid_event", "source_links must contain 2 Open Food Facts URLs");
  }
  const link0 = obj.source_links[0];
  const link1 = obj.source_links[1];
  if (
    typeof link0 !== "string" ||
    typeof link1 !== "string" ||
    !OFF_URL_RE.test(link0) ||
    !OFF_URL_RE.test(link1)
  ) {
    throw new ReviewEventError(
      "invalid_event",
      "Each source_link must match https://world.openfoodfacts.org/product/<code>",
    );
  }
  if (options.expectedCodes) {
    const expectedLinks = [
      `https://world.openfoodfacts.org/product/${options.expectedCodes[0]}`,
      `https://world.openfoodfacts.org/product/${options.expectedCodes[1]}`,
    ];
    if (link0 !== expectedLinks[0] || link1 !== expectedLinks[1]) {
      throw new ReviewEventError(
        "source_link_code_mismatch",
        "Event source_links do not match product codes",
      );
    }
  }

  if (
    typeof obj.decision !== "string" ||
    !(REVIEW_DECISIONS as readonly string[]).includes(obj.decision)
  ) {
    throw new ReviewEventError("invalid_event", "Unsupported review decision");
  }
  const decision = obj.decision as ReviewDecision;
  const reviewerId = cleanSafeText(obj.reviewer_id, "reviewer_id", 1, 120);
  if (
    obj.reviewer_role !== "operator" &&
    obj.reviewer_role !== "adjudicator" &&
    obj.reviewer_role !== "agent_suggestion"
  ) {
    throw new ReviewEventError("invalid_event", "Invalid reviewer_role");
  }
  const reviewerRole = obj.reviewer_role as ReviewerRole;
  const rationale = cleanSafeText(obj.rationale, "rationale", 5, 1000);
  if (!isTzIsoTimestamp(obj.recorded_at)) {
    throw new ReviewEventError("invalid_event", "recorded_at must be timezone-aware ISO-8601");
  }

  const supersedesRaw = obj.supersedes_event_id ?? null;
  if (supersedesRaw !== null && (typeof supersedesRaw !== "string" || !EVENT_ID_RE.test(supersedesRaw))) {
    throw new ReviewEventError("invalid_event", "supersedes_event_id must be null or valid event_id");
  }
  if (supersedesRaw === obj.event_id) {
    throw new ReviewEventError("invalid_event", "Event cannot supersede itself");
  }

  if (
    obj.provenance !== "local_operator_review" &&
    obj.provenance !== "independent_adjudication" &&
    obj.provenance !== "source_metadata_suggestion"
  ) {
    throw new ReviewEventError("invalid_event", "Invalid provenance");
  }
  const provenance = obj.provenance as ReviewProvenance;
  if (ROLE_TO_PROVENANCE[reviewerRole] !== provenance) {
    throw new ReviewEventError(
      "invalid_event",
      `reviewer_role ${reviewerRole} requires provenance ${ROLE_TO_PROVENANCE[reviewerRole]}`,
    );
  }
  deriveReviewAuthority(reviewerRole, provenance);

  const durationRaw = obj.active_duration_ms ?? null;
  if (
    durationRaw !== null &&
    (!Number.isSafeInteger(durationRaw) ||
      (durationRaw as number) < 0 ||
      (durationRaw as number) > 86_400_000)
  ) {
    throw new ReviewEventError("invalid_event", "active_duration_ms must be null or 0..86400000");
  }

  const evidenceCaseIdRaw = obj.evidence_case_id ?? null;
  if (
    evidenceCaseIdRaw !== null &&
    (typeof evidenceCaseIdRaw !== "string" || !EVIDENCE_ID_RE.test(evidenceCaseIdRaw))
  ) {
    throw new ReviewEventError("invalid_event", "evidence_case_id must be null or valid ID");
  }
  const evidenceConfirmedRaw = obj.evidence_confirmed ?? null;
  if (evidenceConfirmedRaw !== null && typeof evidenceConfirmedRaw !== "boolean") {
    throw new ReviewEventError("invalid_event", "evidence_confirmed must be boolean or null");
  }

  if (decision === "confirmed_successor") {
    if (!evidenceCaseIdRaw || evidenceConfirmedRaw !== true) {
      throw new ReviewEventError(
        "missing_evidence_reference",
        "confirmed_successor requires evidence_case_id and evidence_confirmed=true",
      );
    }
    {
      const ref = options.datedEvidenceLookup?.get(evidenceCaseIdRaw);
      if (!ref || ref.is_synthetic !== false || !ref.confirmed || !ref.has_dated_evidence ||
        ref.case_id !== evidenceCaseIdRaw || ref.source_links?.[0] !== link0 ||
        ref.source_links?.[1] !== link1) {
        throw new ReviewEventError(
          "missing_evidence_reference",
          "confirmed_successor requires validated dated evidence bound to both product codes",
        );
      }
    }
  } else if (evidenceConfirmedRaw === true) {
    throw new ReviewEventError(
      "invalid_event",
      "evidence_confirmed=true is valid only for confirmed_successor",
    );
  }

  if (
    options.expectedArtifactSha256 &&
    obj.source_artifact_sha256 !== options.expectedArtifactSha256
  ) {
    throw new ReviewEventError(
      "stale_source_hash",
      "Decision rejected because source_artifact_sha256 does not match active artifact",
    );
  }
  if (options.expectedStateSha256 && obj.source_state_sha256 !== options.expectedStateSha256) {
    throw new ReviewEventError(
      "stale_source_hash",
      "Decision rejected because source_state_sha256 does not match active state",
    );
  }

  return {
    schema_version: 1,
    event_id: obj.event_id,
    pair_id: expectedPairId,
    left_product_id: leftId as number,
    right_product_id: rightId as number,
    source_artifact_id: sourceArtifactId,
    source_artifact_sha256: obj.source_artifact_sha256,
    source_state_sha256: obj.source_state_sha256,
    source_links: [link0, link1],
    decision,
    reviewer_id: reviewerId,
    reviewer_role: reviewerRole,
    rationale,
    recorded_at: obj.recorded_at,
    supersedes_event_id: supersedesRaw,
    provenance,
    active_duration_ms: durationRaw as number | null,
    evidence_case_id: evidenceCaseIdRaw,
    evidence_confirmed: evidenceConfirmedRaw,
  };
}

export function createEmptyReviewLog(): ReviewLogState {
  return { events: [] };
}

function buildIndices(events: readonly ReviewEvent[]) {
  const byId = new Map<string, ReviewEvent>();
  const supersededBy = new Map<string, string>();
  for (const ev of events) {
    byId.set(ev.event_id, ev);
    if (ev.supersedes_event_id !== null) {
      supersededBy.set(ev.supersedes_event_id, ev.event_id);
    }
  }
  return { byId, supersededBy };
}

export function appendReviewEvent(
  log: ReviewLogState,
  rawEvent: unknown,
  options: ReviewValidationOptions = {},
): { log: ReviewLogState; outcome: "appended" | "idempotent_replay"; event: ReviewEvent } {
  const { byId, supersededBy } = buildIndices(log.events);

  // Check duplicate event_id before hash/staleness rejection so identical replay stays idempotent.
  const preObj = rawEvent && typeof rawEvent === "object" ? (rawEvent as Record<string, unknown>) : null;
  const preEventId = preObj && typeof preObj.event_id === "string" ? preObj.event_id : null;
  const existing = preEventId ? byId.get(preEventId) : undefined;
  if (existing) {
    const validatedReplay = validateReviewEvent(rawEvent, {
      expectedCodes: options.expectedCodes,
      datedEvidenceLookup: options.datedEvidenceLookup,
    });
    if (canonicalEventKey(existing) === canonicalEventKey(validatedReplay)) {
      return { log, outcome: "idempotent_replay", event: existing };
    }
    throw new ReviewEventError(
      "duplicate_event_conflict",
      `Conflicting payload for existing event_id ${existing.event_id}`,
    );
  }

  const event = validateReviewEvent(rawEvent, options);

  if (event.supersedes_event_id !== null) {
    const target = byId.get(event.supersedes_event_id);
    if (!target) {
      throw new ReviewEventError(
        "missing_supersedes_reference",
        `Missing supersedes_event_id reference: ${event.supersedes_event_id}`,
      );
    }
    if (target.pair_id !== event.pair_id) {
      throw new ReviewEventError(
        "supersedes_pair_mismatch",
        `supersedes_event_id ${event.supersedes_event_id} belongs to ${target.pair_id}`,
      );
    }
    const existingChild = supersededBy.get(event.supersedes_event_id);
    if (existingChild) {
      throw new ReviewEventError(
        "forked_supersedes_conflict",
        `Event ${event.supersedes_event_id} is already superseded by ${existingChild}`,
      );
    }
    if (event.reviewer_role === "agent_suggestion" && target.reviewer_role !== "agent_suggestion") {
      throw new ReviewEventError(
        "agent_cannot_supersede_human",
        "An agent_suggestion event cannot supersede a human review event",
      );
    }
  } else {
    const sameRoleActive = log.events.filter(
      (ev) =>
        ev.pair_id === event.pair_id &&
        ev.reviewer_role === event.reviewer_role &&
        !supersededBy.has(ev.event_id),
    );
    if (sameRoleActive.length > 0) {
      throw new ReviewEventError(
        "conflicting_correction_without_supersedes",
        `Active ${event.reviewer_role} event exists for ${event.pair_id}; set supersedes_event_id`,
      );
    }
    if (event.reviewer_role !== "agent_suggestion") {
      const otherHumanActive = log.events.filter(
        (ev) =>
          ev.pair_id === event.pair_id &&
          ev.reviewer_role !== "agent_suggestion" &&
          !supersededBy.has(ev.event_id),
      );
      if (otherHumanActive.some((other) => other.decision !== event.decision)) {
        throw new ReviewEventError(
          "conflicting_correction_without_supersedes",
          `Active human decision differs for ${event.pair_id}; set supersedes_event_id`,
        );
      }
    }
  }

  return {
    log: { events: [...log.events, event] },
    outcome: "appended",
    event,
  };
}

export function importReviewBundleJson(
  rawJson: string,
  existingLog: ReviewLogState = createEmptyReviewLog(),
  options: ReviewValidationOptions = {},
): { log: ReviewLogState; appendedCount: number; replayedCount: number } {
  if (
    rawJson.length > MATCHING_REVIEW_FILE_LIMIT ||
    new TextEncoder().encode(rawJson).byteLength > MATCHING_REVIEW_FILE_LIMIT
  ) {
    throw new ReviewEventError("file_too_large", "Review bundle exceeds the 2 MiB limit");
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(rawJson);
  } catch {
    throw new ReviewEventError("invalid_json", "Review import is not valid JSON");
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new ReviewEventError("invalid_schema", "Review bundle must be a JSON object");
  }
  const bundle = parsed as Record<string, unknown>;
  if (
    bundle.schema_version !== 1 ||
    bundle.kind !== "matching_review_log" ||
    !isTzIsoTimestamp(bundle.exported_at) ||
    !Array.isArray(bundle.events)
  ) {
    throw new ReviewEventError("invalid_schema", "Invalid review bundle schema");
  }
  if (existingLog.events.length + bundle.events.length > MATCHING_REVIEW_EVENT_LIMIT) {
    throw new ReviewEventError("event_limit", "Review log exceeds event limit");
  }

  let staged = existingLog;
  let appendedCount = 0;
  let replayedCount = 0;
  for (const rawEv of bundle.events) {
    const res = appendReviewEvent(staged, rawEv, options);
    staged = res.log;
    if (res.outcome === "appended") appendedCount += 1;
    else replayedCount += 1;
  }
  return { log: staged, appendedCount, replayedCount };
}

export function exportReviewBundleJson(
  log: ReviewLogState,
  exportedAt = new Date().toISOString(),
): string {
  const bundle: ReviewEventBundle = {
    schema_version: 1,
    kind: "matching_review_log",
    exported_at: exportedAt,
    events: [...log.events],
  };
  return `${JSON.stringify(bundle, null, 2)}\n`;
}

export function checkEventStaleness(
  event: ReviewEvent,
  currentArtifactSha256: string | null = null,
  currentStateSha256: string | null = null,
): { isStale: boolean; staleReasons: string[] } {
  const reasons: string[] = [];
  if (currentArtifactSha256 !== null && event.source_artifact_sha256 !== currentArtifactSha256) {
    reasons.push("artifact_sha256_mismatch");
  }
  if (currentStateSha256 !== null && event.source_state_sha256 !== currentStateSha256) {
    reasons.push("state_sha256_mismatch");
  }
  return { isStale: reasons.length > 0, staleReasons: reasons };
}

export function resolvePairDecision(
  log: ReviewLogState,
  pairId: string,
  currentArtifactSha256: string | null = null,
  currentStateSha256: string | null = null,
): ResolvedPairDecision {
  const { supersededBy } = buildIndices(log.events);
  const pairEvents = log.events.filter((ev) => ev.pair_id === pairId);
  const activeHuman = pairEvents.filter(
    (ev) => ev.reviewer_role !== "agent_suggestion" && !supersededBy.has(ev.event_id),
  );
  const adjudicators = activeHuman.filter(
    (ev) => deriveReviewAuthority(ev.reviewer_role, ev.provenance) === "independent_adjudication",
  );
  const activeEvent =
    adjudicators.length > 0
      ? adjudicators[adjudicators.length - 1]
      : activeHuman.length > 0
        ? activeHuman[activeHuman.length - 1]
        : null;

  const activeAgents = pairEvents.filter(
    (ev) => ev.reviewer_role === "agent_suggestion" && !supersededBy.has(ev.event_id),
  );
  const latestAgent = activeAgents.length > 0 ? activeAgents[activeAgents.length - 1] : null;

  const localReviewers = Array.from(
    new Set(
      pairEvents
        .filter((ev) => deriveReviewAuthority(ev.reviewer_role, ev.provenance) === "local_operator")
        .map((ev) => ev.reviewer_id),
    ),
  ).sort();

  const correctionCount = pairEvents.filter((ev) => ev.supersedes_event_id !== null).length;

  if (!activeEvent) {
    return {
      pair_id: pairId,
      active_event: null,
      latest_agent_suggestion: latestAgent,
      decision: null,
      is_comparable: null,
      is_confirmed_successor: false,
      establishes_shrinkage: false,
      review_authority: null,
      has_independent_adjudication: false,
      distinct_local_reviewer_ids: localReviewers,
      is_stale: false,
      stale_reasons: [],
      correction_count: correctionCount,
      history_event_ids: pairEvents.map((ev) => ev.event_id),
    };
  }

  const authority = deriveReviewAuthority(activeEvent.reviewer_role, activeEvent.provenance);
  const { isStale, staleReasons } = checkEventStaleness(
    activeEvent,
    currentArtifactSha256,
    currentStateSha256,
  );
  const confirmed = establishesHistoricalShrinkage(
    activeEvent.decision,
    activeEvent.evidence_confirmed,
    activeEvent.evidence_case_id,
  );

  return {
    pair_id: pairId,
    active_event: activeEvent,
    latest_agent_suggestion: latestAgent,
    decision: activeEvent.decision,
    is_comparable: decisionToComparable(activeEvent.decision),
    is_confirmed_successor: confirmed,
    establishes_shrinkage: confirmed,
    review_authority: authority,
    has_independent_adjudication: authority === "independent_adjudication",
    distinct_local_reviewer_ids: localReviewers,
    is_stale: isStale,
    stale_reasons: staleReasons,
    correction_count: correctionCount,
    history_event_ids: pairEvents.map((ev) => ev.event_id),
  };
}

export function summarizeReviewLog(
  log: ReviewLogState,
  currentArtifactSha256: string | null = null,
  currentStateSha256: string | null = null,
): ReviewLogSummary {
  const pairIds = Array.from(new Set(log.events.map((ev) => ev.pair_id))).sort();
  const resolved = pairIds.map((pid) =>
    resolvePairDecision(log, pid, currentArtifactSha256, currentStateSha256),
  );
  const activeHuman = resolved.filter((r) => r.active_event !== null);
  const durations = log.events
    .map((ev) => ev.active_duration_ms)
    .filter((ms): ms is number => ms !== null)
    .sort((a, b) => a - b);

  let medianDuration: number | null = null;
  if (durations.length > 0) {
    const mid = Math.floor(durations.length / 2);
    medianDuration =
      durations.length % 2 === 1
        ? durations[mid]
        : Math.round((durations[mid - 1] + durations[mid]) / 2);
  }

  return {
    total_events: log.events.length,
    unique_pairs: pairIds.length,
    human_reviewed_pairs: activeHuman.length,
    stale_pairs: activeHuman.filter((r) => r.is_stale).length,
    comparable_true_pairs: activeHuman.filter((r) => !r.is_stale && r.is_comparable === true).length,
    comparable_false_pairs: activeHuman.filter((r) => !r.is_stale && r.is_comparable === false).length,
    unknown_pairs: activeHuman.filter((r) => r.decision === "unknown").length,
    skip_pairs: activeHuman.filter((r) => r.decision === "skip").length,
    disagreement_pairs: activeHuman.filter((r) => r.decision === "disagreement").length,
    confirmed_successor_pairs: activeHuman.filter(
      (r) => !r.is_stale && r.is_confirmed_successor,
    ).length,
    local_operator_pairs: activeHuman.filter(
      (r) => r.review_authority === "local_operator",
    ).length,
    independent_adjudicated_pairs: activeHuman.filter(
      (r) => r.review_authority === "independent_adjudication",
    ).length,
    agent_suggestion_events: log.events.filter((ev) => ev.reviewer_role === "agent_suggestion").length,
    correction_events: log.events.filter((ev) => ev.supersedes_event_id !== null).length,
    timed_events: durations.length,
    total_active_duration_ms: durations.reduce((acc, ms) => acc + ms, 0),
    median_active_duration_ms: medianDuration,
  };
}

export interface CreateLocalOperatorEventParams {
  eventId: string;
  item: MatchingQueueItem;
  cohort: string;
  artifactSha256: string;
  sourceStateSha256: string;
  decision: ReviewDecision;
  reviewerId: string;
  rationale: string;
  recordedAt?: string;
  supersedesEventId?: string | null;
  activeDurationMs?: number | null;
  evidenceCaseId?: string | null;
  evidenceConfirmed?: boolean | null;
}

export function createLocalOperatorEvent(params: CreateLocalOperatorEventParams): ReviewEvent {
  // Browser actions always emit local_operator_review and never independent_adjudication.
  const artifactId = `${params.cohort}:${params.artifactSha256.slice(0, 12)}`;
  const raw: ReviewEvent = {
    schema_version: 1,
    event_id: params.eventId,
    pair_id: params.item.pair_id,
    left_product_id: params.item.left.product_id,
    right_product_id: params.item.right.product_id,
    source_artifact_id: artifactId,
    source_artifact_sha256: params.artifactSha256,
    source_state_sha256: params.sourceStateSha256,
    source_links: [params.item.left.source_url, params.item.right.source_url],
    decision: params.decision,
    reviewer_id: params.reviewerId,
    reviewer_role: "operator",
    rationale: params.rationale,
    recorded_at: params.recordedAt ?? new Date().toISOString(),
    supersedes_event_id: params.supersedesEventId ?? null,
    provenance: "local_operator_review",
    active_duration_ms: params.activeDurationMs ?? null,
    evidence_case_id: params.decision === "confirmed_successor" ? (params.evidenceCaseId ?? null) : null,
    evidence_confirmed:
      params.decision === "confirmed_successor" ? (params.evidenceConfirmed ?? null) : null,
  };
  return validateReviewEvent(raw, {
    expectedArtifactSha256: params.artifactSha256,
    expectedStateSha256: params.sourceStateSha256,
    expectedCodes: [params.item.left.code, params.item.right.code],
  });
}

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

function defaultBrowserStorage(): StorageLike | null {
  try {
    if (typeof window === "undefined" || !window.localStorage) return null;
    return window.localStorage;
  } catch {
    return null;
  }
}

export function loadReviewLogFromStorage(
  storage: StorageLike | null = defaultBrowserStorage(),
): { log: ReviewLogState; storageStatus: "ready" | "unavailable" | "corrupt"; errorMessage: string | null } {
  if (!storage) {
    return { log: createEmptyReviewLog(), storageStatus: "unavailable", errorMessage: null };
  }
  let raw: string | null;
  try {
    raw = storage.getItem(MATCHING_REVIEW_STORAGE_KEY);
  } catch {
    return {
      log: createEmptyReviewLog(),
      storageStatus: "unavailable",
      errorMessage: "Browser storage access denied",
    };
  }
  if (!raw) {
    return { log: createEmptyReviewLog(), storageStatus: "ready", errorMessage: null };
  }
  try {
    const imported = importReviewBundleJson(raw, createEmptyReviewLog());
    return { log: imported.log, storageStatus: "ready", errorMessage: null };
  } catch (err) {
    return {
      log: createEmptyReviewLog(),
      storageStatus: "corrupt",
      errorMessage: err instanceof Error ? err.message : "Stored review log is invalid",
    };
  }
}

export function saveReviewLogToStorage(
  log: ReviewLogState,
  storage: StorageLike | null = defaultBrowserStorage(),
): { ok: boolean; storageStatus: "ready" | "unavailable"; errorMessage: string | null } {
  if (!storage) {
    return { ok: false, storageStatus: "unavailable", errorMessage: "Browser storage unavailable" };
  }
  try {
    storage.setItem(MATCHING_REVIEW_STORAGE_KEY, exportReviewBundleJson(log));
    return { ok: true, storageStatus: "ready", errorMessage: null };
  } catch (err) {
    return {
      ok: false,
      storageStatus: "unavailable",
      errorMessage: err instanceof Error ? err.message : "Failed to persist review log",
    };
  }
}

export interface ModelRuleDisagreement {
  hasDisagreement: boolean;
  scoreDelta: number;
  summaryCode:
    | "aligned_high"
    | "aligned_low"
    | "model_higher_than_rule"
    | "rule_higher_than_model"
    | "moderate_gap";
}

export function assessModelRuleDisagreement(item: MatchingQueueItem): ModelRuleDisagreement {
  const delta = Number((item.model_score - item.baseline_score).toFixed(4));
  const absDelta = Math.abs(delta);
  const modelHigh = item.model_score >= 0.7;
  const ruleHigh = item.baseline_score >= 0.7;

  if (absDelta >= 0.2 || modelHigh !== ruleHigh) {
    return {
      hasDisagreement: true,
      scoreDelta: delta,
      summaryCode: delta >= 0 ? "model_higher_than_rule" : "rule_higher_than_model",
    };
  }
  if (absDelta >= 0.1) {
    return {
      hasDisagreement: false,
      scoreDelta: delta,
      summaryCode: "moderate_gap",
    };
  }
  return {
    hasDisagreement: false,
    scoreDelta: delta,
    summaryCode: modelHigh ? "aligned_high" : "aligned_low",
  };
}

export interface ReviewTimerState {
  pairId: string;
  accumulatedMs: number;
  lastTickMs: number;
  lastActivityMs: number;
  isManuallyPaused: boolean;
  isIdlePaused: boolean;
  isVisible: boolean;
}

export function createReviewTimerState(
  nowMs: number,
  pairId: string,
  isVisible = true,
): ReviewTimerState {
  return {
    pairId,
    accumulatedMs: 0,
    lastTickMs: nowMs,
    lastActivityMs: nowMs,
    isManuallyPaused: false,
    isIdlePaused: false,
    isVisible,
  };
}

export function tickReviewTimer(
  state: ReviewTimerState,
  nowMs: number,
  isVisible = state.isVisible,
): ReviewTimerState {
  if (nowMs <= state.lastTickMs) {
    return isVisible === state.isVisible ? state : { ...state, isVisible };
  }
  if (state.isManuallyPaused || state.isIdlePaused || !state.isVisible || !isVisible) {
    return {
      ...state,
      lastTickMs: nowMs,
      isVisible,
    };
  }
  const idleDeadline = state.lastActivityMs + IDLE_PAUSE_MS;
  const activeEnd = Math.min(nowMs, idleDeadline);
  const added = Math.max(0, activeEnd - state.lastTickMs);
  const nextAccumulated = Math.min(MAX_ACTIVE_DURATION_MS, state.accumulatedMs + added);
  const becameIdle = nowMs >= idleDeadline;

  return {
    ...state,
    accumulatedMs: nextAccumulated,
    lastTickMs: nowMs,
    isIdlePaused: becameIdle,
    isVisible,
  };
}

export function recordReviewActivity(state: ReviewTimerState, nowMs: number): ReviewTimerState {
  const ticked = tickReviewTimer(state, nowMs, state.isVisible);
  return {
    ...ticked,
    lastActivityMs: nowMs,
    lastTickMs: nowMs,
    isIdlePaused: false,
  };
}

export function pauseReviewTimer(state: ReviewTimerState, nowMs: number): ReviewTimerState {
  const ticked = tickReviewTimer(state, nowMs, state.isVisible);
  return {
    ...ticked,
    isManuallyPaused: true,
    lastTickMs: nowMs,
  };
}

export function resumeReviewTimer(state: ReviewTimerState, nowMs: number): ReviewTimerState {
  return {
    ...state,
    isManuallyPaused: false,
    isIdlePaused: false,
    lastTickMs: nowMs,
    lastActivityMs: nowMs,
  };
}

export function switchReviewTimerPair(
  _state: ReviewTimerState,
  nowMs: number,
  nextPairId: string,
  isVisible = true,
): ReviewTimerState {
  return createReviewTimerState(nowMs, nextPairId, isVisible);
}

export function getActiveDurationMs(
  state: ReviewTimerState,
  nowMs: number,
  isVisible = state.isVisible,
): number {
  return Math.round(tickReviewTimer(state, nowMs, isVisible).accumulatedMs);
}
