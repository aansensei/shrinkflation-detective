import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  IDLE_PAUSE_MS,
  MATCHING_REVIEW_STORAGE_KEY,
  MAX_ACTIVE_DURATION_MS,
  ReviewEventError,
  appendReviewEvent,
  assessModelRuleDisagreement,
  createEmptyReviewLog,
  createLocalOperatorEvent,
  createReviewTimerState,
  decisionToComparable,
  establishesHistoricalShrinkage,
  exportReviewBundleJson,
  getActiveDurationMs,
  importReviewBundleJson,
  loadReviewLogFromStorage,
  pauseReviewTimer,
  recordReviewActivity,
  resolvePairDecision,
  resumeReviewTimer,
  saveReviewLogToStorage,
  summarizeReviewLog,
  tickReviewTimer,
  validateReviewEvent,
} from "../apps/web/src/lib/matchingReview.ts";

const ART_SHA = "a".repeat(64);
const STATE_SHA = "b".repeat(64);
const OTHER_SHA = "c".repeat(64);

const sampleArtifact = JSON.parse(
  readFileSync("services/ml/matching/sample_queue_preview.v1.json", "utf8"),
);

function makeEvent(overrides = {}) {
  return {
    schema_version: 1,
    event_id: "ev-1",
    pair_id: "10::20",
    left_product_id: 10,
    right_product_id: 20,
    source_artifact_id: "US:en:beverages@hist-gbdt-shallow-v1",
    source_artifact_sha256: ART_SHA,
    source_state_sha256: STATE_SHA,
    source_links: [
      "https://world.openfoodfacts.org/product/0012000001010",
      "https://world.openfoodfacts.org/product/0012000002020",
    ],
    decision: "comparable_variant",
    reviewer_id: "op-alice",
    reviewer_role: "operator",
    rationale: "Same brand and flavor; missing size on right.",
    recorded_at: "2026-12-06T10:00:00Z",
    supersedes_event_id: null,
    provenance: "local_operator_review",
    active_duration_ms: 14000,
    evidence_case_id: null,
    evidence_confirmed: null,
    ...overrides,
  };
}

test("storage key is isolated and denied storage fails safely without throwing", () => {
  assert.equal(MATCHING_REVIEW_STORAGE_KEY, "sd-matching-review-v1");
  const deniedStorage = {
    getItem() {
      throw new Error("SecurityError: storage denied");
    },
    setItem() {
      throw new Error("SecurityError: storage denied");
    },
    removeItem() {
      throw new Error("SecurityError: storage denied");
    },
  };
  const loaded = loadReviewLogFromStorage(deniedStorage);
  assert.equal(loaded.storageStatus, "unavailable");
  assert.equal(loaded.log.events.length, 0);

  const saved = saveReviewLogToStorage(createEmptyReviewLog(), deniedStorage);
  assert.equal(saved.ok, false);
  assert.equal(saved.storageStatus, "unavailable");
});

test("idempotent replay, conflicting duplicate rejection, and explicit supersession", () => {
  let log = createEmptyReviewLog();
  const first = appendReviewEvent(log, makeEvent());
  assert.equal(first.outcome, "appended");
  log = first.log;

  const replay = appendReviewEvent(log, makeEvent());
  assert.equal(replay.outcome, "idempotent_replay");
  assert.equal(replay.log.events.length, 1);

  assert.throws(
    () => appendReviewEvent(log, makeEvent({ decision: "different_variant" })),
    (err) => err instanceof ReviewEventError && err.code === "duplicate_event_conflict",
  );

  assert.throws(
    () => appendReviewEvent(log, makeEvent({ event_id: "ev-2", supersedes_event_id: "missing" })),
    (err) => err instanceof ReviewEventError && err.code === "missing_supersedes_reference",
  );

  assert.throws(
    () =>
      appendReviewEvent(
        log,
        makeEvent({ event_id: "ev-2", decision: "different_variant", supersedes_event_id: null }),
      ),
    (err) => err instanceof ReviewEventError && err.code === "conflicting_correction_without_supersedes",
  );

  const corrected = appendReviewEvent(
    log,
    makeEvent({
      event_id: "ev-2",
      decision: "different_variant",
      rationale: "Corrected after noticing distinct sweetener.",
      supersedes_event_id: "ev-1",
    }),
  );
  assert.equal(corrected.outcome, "appended");
  const resolved = resolvePairDecision(corrected.log, "10::20", ART_SHA, STATE_SHA);
  assert.equal(resolved.decision, "different_variant");
  assert.equal(resolved.is_comparable, false);
  assert.equal(resolved.correction_count, 1);
  assert.equal(corrected.log.events[0].decision, "comparable_variant");
});

test("changed source hashes reject strict append and mark prior decisions stale", () => {
  const { log } = appendReviewEvent(createEmptyReviewLog(), makeEvent());

  assert.throws(
    () =>
      appendReviewEvent(log, makeEvent({ event_id: "ev-2", left_product_id: 30, right_product_id: 40, pair_id: "30::40" }), {
        expectedArtifactSha256: OTHER_SHA,
      }),
    (err) => err instanceof ReviewEventError && err.code === "stale_source_hash",
  );

  const staleResolved = resolvePairDecision(log, "10::20", OTHER_SHA, STATE_SHA);
  assert.equal(staleResolved.is_stale, true);
  assert.deepEqual(staleResolved.stale_reasons, ["artifact_sha256_mismatch"]);
});

test("unknown, skip, and disagreement never coerce to binary truth", () => {
  for (const decision of ["unknown", "skip", "disagreement"]) {
    assert.equal(decisionToComparable(decision), null);
  }
  let log = createEmptyReviewLog();
  log = appendReviewEvent(log, makeEvent({ event_id: "ev-u", decision: "unknown" })).log;
  log = appendReviewEvent(
    log,
    makeEvent({ event_id: "ev-s", left_product_id: 30, right_product_id: 40, pair_id: "30::40", decision: "skip" }),
  ).log;
  log = appendReviewEvent(
    log,
    makeEvent({ event_id: "ev-d", left_product_id: 50, right_product_id: 60, pair_id: "50::60", decision: "disagreement" }),
  ).log;
  const summary = summarizeReviewLog(log, ART_SHA, STATE_SHA);
  assert.equal(summary.comparable_true_pairs, 0);
  assert.equal(summary.comparable_false_pairs, 0);
  assert.equal(summary.unknown_pairs, 1);
  assert.equal(summary.skip_pairs, 1);
  assert.equal(summary.disagreement_pairs, 1);
});

test("operator review vs independent adjudication and confirmed_successor evidence guard", () => {
  let log = createEmptyReviewLog();
  log = appendReviewEvent(log, makeEvent({ event_id: "ev-a", reviewer_id: "alice" })).log;
  log = appendReviewEvent(
    log,
    makeEvent({ event_id: "ev-b", reviewer_id: "bob", supersedes_event_id: "ev-a" }),
  ).log;
  const resolvedOps = resolvePairDecision(log, "10::20", ART_SHA, STATE_SHA);
  assert.equal(resolvedOps.review_authority, "local_operator");
  assert.equal(resolvedOps.has_independent_adjudication, false);
  assert.deepEqual(resolvedOps.distinct_local_reviewer_ids, ["alice", "bob"]);

  assert.equal(establishesHistoricalShrinkage("comparable_variant", null, null), false);
  assert.equal(establishesHistoricalShrinkage("coexisting_package_size", null, null), false);

  assert.throws(
    () => validateReviewEvent(makeEvent({ decision: "confirmed_successor" })),
    (err) => err instanceof ReviewEventError && err.code === "missing_evidence_reference",
  );

  const evidenceLookup = new Map([
    ["sunpat-2024", { case_id: "sunpat-2024", confirmed: true, has_dated_evidence: true, is_synthetic: false }],
    ["undated-1", { case_id: "undated-1", confirmed: true, has_dated_evidence: false, is_synthetic: false }],
  ]);

  assert.throws(
    () =>
      validateReviewEvent(
        makeEvent({
          decision: "confirmed_successor",
          evidence_case_id: "undated-1",
          evidence_confirmed: true,
        }),
        { datedEvidenceLookup: evidenceLookup },
      ),
    (err) => err instanceof ReviewEventError && err.code === "missing_evidence_reference",
  );

  const successor = makeEvent({
      decision: "confirmed_successor",
      evidence_case_id: "sunpat-2024",
      evidence_confirmed: true,
    });
  for (const options of [{}, { datedEvidenceLookup: evidenceLookup }]) {
    assert.throws(() => validateReviewEvent(successor, options),
      (err) => err instanceof ReviewEventError && err.code === "missing_evidence_reference");
  }
  const boundFixture = {
    case_id: "fixture-bound-transition", confirmed: true, has_dated_evidence: true,
    is_synthetic: false, source_links: successor.source_links,
  };
  const boundLookup = new Map([[boundFixture.case_id, boundFixture]]);
  const validSucc = validateReviewEvent(
    { ...successor, evidence_case_id: boundFixture.case_id },
    { datedEvidenceLookup: boundLookup },
  );
  assert.throws(() => validateReviewEvent(
    { ...successor, evidence_case_id: boundFixture.case_id,
      source_links: [successor.source_links[1], successor.source_links[0]] },
    { datedEvidenceLookup: boundLookup }),
    (err) => err instanceof ReviewEventError && err.code === "missing_evidence_reference");
  assert.equal(
    establishesHistoricalShrinkage(
      validSucc.decision,
      validSucc.evidence_confirmed,
      validSucc.evidence_case_id,
    ),
    true,
  );
});

test("rejects malformed bundle imports, bad source links, and local factory enforces operator authority", () => {
  assert.throws(
    () =>
      validateReviewEvent(
        makeEvent({
          source_links: [
            "https://world.openfoodfacts.org.attacker.test/product/1",
            "https://world.openfoodfacts.org/product/2",
          ],
        }),
      ),
    (err) => err instanceof ReviewEventError && err.code === "invalid_event",
  );

  assert.throws(
    () => importReviewBundleJson("{bad json"),
    (err) => err instanceof ReviewEventError && err.code === "invalid_json",
  );

  const queueItem = sampleArtifact.items[0];
  const localEv = createLocalOperatorEvent({
    eventId: "ev-local-item",
    item: queueItem,
    cohort: sampleArtifact.cohort,
    artifactSha256: ART_SHA,
    sourceStateSha256: sampleArtifact.source_state_sha256,
    decision: "unknown",
    reviewerId: "op-1",
    rationale: "Generic Pepsi cola label without flavor or sweetener detail.",
    activeDurationMs: 8500,
  });
  assert.equal(localEv.reviewer_role, "operator");
  assert.equal(localEv.provenance, "local_operator_review");

  const bundle = exportReviewBundleJson({ events: [localEv] });
  const imported = importReviewBundleJson(bundle);
  assert.equal(imported.appendedCount, 1);
});

test("active review timer enforces idle pause, visibility pause, manual pause, and cap", () => {
  let state = createReviewTimerState(1_000, "10::20", true);
  state = tickReviewTimer(state, 31_000, true);
  assert.equal(getActiveDurationMs(state, 31_000, true), 30_000);
  assert.equal(state.isIdlePaused, false);

  // Crossing IDLE_PAUSE_MS without activity stops accumulation at the idle deadline.
  state = tickReviewTimer(state, 121_000, true);
  assert.equal(state.isIdlePaused, true);
  assert.equal(state.accumulatedMs, IDLE_PAUSE_MS);

  // Activity resumes counting from zero idle gap.
  state = recordReviewActivity(state, 122_000);
  state = tickReviewTimer(state, 132_000, true);
  assert.equal(state.accumulatedMs, IDLE_PAUSE_MS + 10_000);

  // Hidden tab and manual pause prevent accumulation.
  state = tickReviewTimer(state, 142_000, false);
  assert.equal(state.accumulatedMs, IDLE_PAUSE_MS + 10_000);
  state = pauseReviewTimer(state, 145_000);
  state = tickReviewTimer(state, 165_000, true);
  assert.equal(state.accumulatedMs, IDLE_PAUSE_MS + 10_000);
  state = resumeReviewTimer(state, 170_000);
  state = tickReviewTimer(state, 175_000, true);
  assert.equal(state.accumulatedMs, IDLE_PAUSE_MS + 15_000);

  // Per-event cap clamps total accumulated ms at MAX_ACTIVE_DURATION_MS.
  let capped = createReviewTimerState(0, "10::20", true);
  for (let t = 30_000; t <= MAX_ACTIVE_DURATION_MS + 120_000; t += 30_000) {
    capped = recordReviewActivity(capped, t);
  }
  assert.equal(capped.accumulatedMs, MAX_ACTIVE_DURATION_MS);
});

test("assessModelRuleDisagreement identifies model-vs-rule divergence on queue items", () => {
  const highRuleLowModel = {
    ...sampleArtifact.items[0],
    model_score: 0.35,
    baseline_score: 0.9,
  };
  const assessment = assessModelRuleDisagreement(highRuleLowModel);
  assert.equal(assessment.hasDisagreement, true);
  assert.equal(assessment.summaryCode, "rule_higher_than_model");
});
