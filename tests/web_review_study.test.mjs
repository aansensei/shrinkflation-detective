import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import {
  BLIND_REVIEW_STUDY_STORAGE_KEY,
  BlindStudyError,
  FORBIDDEN_BLIND_PACK_KEYS,
  IDLE_PAUSE_MS,
  MAX_ACTIVE_DURATION_MS,
  buildBlindStudySessionExport,
  canonicalJsonStringify,
  clearBlindStudyStorage,
  computeBlindPackContentSha256,
  computeBlindStudyProgress,
  createBlindStudySession,
  createReviewTimerState,
  exportBlindStudySessionJson,
  getActiveDurationMs,
  getMaxNavigableStudyIndex,
  getNextUnreviewedStudyIndex,
  importBlindStudySessionJson,
  loadBlindStudyFromStorage,
  parseBlindReviewPackJson,
  pauseReviewTimer,
  recordBlindStudyDecision,
  recordReviewActivity,
  resumeReviewTimer,
  saveBlindStudyToStorage,
  sha256HexUtf8,
  switchReviewTimerPair,
  tickReviewTimer,
  updateBlindStudyUiState,
} from "../apps/web/src/lib/reviewStudy.ts";

const CAPTURE_SHA = "1".repeat(64);
const STATE_SHA = "2".repeat(64);
const MANIFEST_SHA = "3".repeat(64);
const OTHER_SHA = "4".repeat(64);

function makeProduct(productId, code, name, brand = "SunSip", quantity = "355 ml") {
  return {
    product_id: productId,
    code,
    name,
    brand,
    quantity,
    source_url: `https://world.openfoodfacts.org/product/${code}`,
  };
}

function makeSignedPackRaw(overrides = {}) {
  const base = {
    schema_version: 1,
    kind: "matching_blind_review_pack",
    study_id: "study-us-bev-2026-12",
    study_mode: "prospective",
    created_at: "2026-12-06T20:00:00Z",
    cutoff_at: "2026-12-02T23:59:59Z",
    cohort: "US:en:beverages",
    source: "open-prices-and-openfoodfacts",
    license: "ODbL-1.0",
    capture_id: "cap-20261206-01",
    capture_sha256: CAPTURE_SHA,
    source_state_sha256: STATE_SHA,
    candidate_generator: "normalized-brand-block+title-jaccard",
    min_candidate_score: 0.05,
    budget_per_arm: 1,
    total_assigned_items: 2,
    evaluator_manifest_sha256: MANIFEST_SHA,
    items: [
      {
        assignment_item_id: "item-001",
        presentation_order: 1,
        pair_id: "101::205",
        left: makeProduct(101, "0012000001010", "Cà phê sữa đá Original"),
        right: makeProduct(205, "0012000002050", "Ca phe sua da Zero Sugar", "SunSip", null),
      },
      {
        assignment_item_id: "item-002",
        presentation_order: 2,
        pair_id: "301::405",
        left: makeProduct(301, "0078000003010", "Sparkling Water Lime 12 fl oz"),
        right: makeProduct(405, "0078000004050", "Sparkling Water Lime 355 ml"),
      },
    ],
    ...overrides,
  };
  const digest = computeBlindPackContentSha256(base);
  return {
    ...base,
    pack_content_sha256: digest,
  };
}

function makeMemoryStorage(initial = {}) {
  const store = new Map(Object.entries(initial));
  return {
    store,
    getItem(key) {
      return store.has(key) ? store.get(key) : null;
    },
    setItem(key, value) {
      store.set(key, String(value));
    },
    removeItem(key) {
      store.delete(key);
    },
  };
}

test("pure-JS SHA-256 and canonical hash match Node crypto across UTF-8 and numeric edge cases", () => {
  for (const sample of ["", "abc", "Cà phê sữa đá 355 ml", "a".repeat(200)]) {
    const expected = createHash("sha256").update(sample, "utf8").digest("hex");
    assert.equal(sha256HexUtf8(sample), expected);
  }

  const fixture = makeSignedPackRaw({ min_candidate_score: 0.05 });
  const withoutDigest = { ...fixture };
  delete withoutDigest.pack_content_sha256;
  const canonical = canonicalJsonStringify(withoutDigest);
  const nodeSha = createHash("sha256").update(canonical, "utf8").digest("hex");
  assert.equal(fixture.pack_content_sha256, nodeSha);

  // Whole-number float values serialize identically to integers in canonical JSON.
  const zeroScorePack = makeSignedPackRaw({ min_candidate_score: 0.0 });
  const zeroCopy = { ...zeroScorePack };
  delete zeroCopy.pack_content_sha256;
  assert.match(canonicalJsonStringify(zeroCopy), /"min_candidate_score":0,/);
});

test("valid prospective and practice blind packs parse cleanly with leading-zero codes preserved", () => {
  const prospectivePack = parseBlindReviewPackJson(JSON.stringify(makeSignedPackRaw()));
  assert.equal(prospectivePack.study_mode, "prospective");
  assert.equal(prospectivePack.items[0].left.code, "0012000001010");
  assert.equal(prospectivePack.total_assigned_items, 2);

  const practiceRaw = makeSignedPackRaw({ study_mode: "practice", cutoff_at: null });
  const practicePack = parseBlindReviewPackJson(JSON.stringify(practiceRaw));
  assert.equal(practicePack.study_mode, "practice");
  assert.equal(practicePack.cutoff_at, null);
});

test("rejects queue artifacts, evaluator manifests, session files, tampered hashes, and all leakage fields", () => {
  const queueArtifact = JSON.parse(
    readFileSync("services/ml/matching/sample_queue_preview.v1.json", "utf8"),
  );
  assert.throws(
    () => parseBlindReviewPackJson(JSON.stringify(queueArtifact)),
    (err) => err instanceof BlindStudyError && err.code === "queue_artifact_rejected",
  );

  const evaluatorManifest = {
    schema_version: 1,
    kind: "matching_study_evaluator_manifest",
    study_id: "study-1",
    component_assignments: [],
    item_mappings: [],
  };
  assert.throws(
    () => parseBlindReviewPackJson(JSON.stringify(evaluatorManifest)),
    (err) => err instanceof BlindStudyError && err.code === "evaluator_manifest_rejected",
  );

  const pack = parseBlindReviewPackJson(JSON.stringify(makeSignedPackRaw()));
  const sessionExport = buildBlindStudySessionExport(createBlindStudySession(pack));
  assert.throws(
    () => parseBlindReviewPackJson(JSON.stringify(sessionExport)),
    (err) => err instanceof BlindStudyError && err.code === "session_artifact_rejected",
  );

  // Tampered metadata or product name fails canonical SHA-256 verification.
  const tampered = makeSignedPackRaw();
  tampered.items[0].left.name = "Tampered Product Name";
  assert.throws(
    () => parseBlindReviewPackJson(JSON.stringify(tampered)),
    (err) => err instanceof BlindStudyError && err.code === "tampered_pack_hash",
  );

  // Every forbidden key must be rejected recursively even if re-hashed.
  for (const forbiddenKey of FORBIDDEN_BLIND_PACK_KEYS) {
    const leaky = makeSignedPackRaw();
    leaky.items[0][forbiddenKey] = "leaked-value";
    leaky.pack_content_sha256 = computeBlindPackContentSha256(leaky);
    assert.throws(
      () => parseBlindReviewPackJson(JSON.stringify(leaky)),
      (err) => err instanceof BlindStudyError && err.code === "leakage_detected",
      `Expected leakage rejection for key ${forbiddenKey}`,
    );
  }

  assert.throws(
    () => parseBlindReviewPackJson("{bad json"),
    (err) => err instanceof BlindStudyError && err.code === "invalid_json",
  );
});

test("append-only revisions never double-count unique completed pairs and block unverified confirmed_successor", () => {
  const pack = parseBlindReviewPackJson(JSON.stringify(makeSignedPackRaw()));
  let session = createBlindStudySession(pack, "2026-12-06T20:05:00Z");

  let progress = computeBlindStudyProgress(session);
  assert.equal(progress.completedUniquePairs, 0);
  assert.equal(progress.sessionStatus, "in_progress");

  // Record first decision on pair 101::205.
  const first = recordBlindStudyDecision(session, {
    eventId: "study-ev-1",
    item: pack.items[0],
    decision: "unknown",
    reviewerId: "op-an",
    rationale: "Need label inspection for sweetener difference.",
    recordedAt: "2026-12-06T20:06:00Z",
    activeDurationMs: 12000,
  });
  session = first.state;
  assert.equal(first.event.source_artifact_id, `US:en:beverages:${pack.pack_content_sha256.slice(0, 12)}`);
  assert.equal(first.event.source_artifact_sha256, pack.pack_content_sha256);
  assert.equal(first.event.source_state_sha256, pack.source_state_sha256);
  assert.equal(first.event.provenance, "local_operator_review");
  assert.equal(first.event.reviewer_role, "operator");
  assert.equal(first.event.supersedes_event_id, null);

  // Revise pair 101::205 twice; unique completed pairs must remain 1.
  const rev1 = recordBlindStudyDecision(session, {
    eventId: "study-ev-2",
    item: pack.items[0],
    decision: "different_variant",
    reviewerId: "op-an",
    rationale: "Right product states Zero Sugar while left is Original.",
    recordedAt: "2026-12-06T20:06:30Z",
    activeDurationMs: 8000,
  });
  session = rev1.state;
  assert.equal(rev1.event.supersedes_event_id, "study-ev-1");

  const rev2 = recordBlindStudyDecision(session, {
    eventId: "study-ev-3",
    item: pack.items[0],
    decision: "different_variant",
    reviewerId: "op-an",
    rationale: "Confirmed sugar vs zero sugar difference from title.",
    recordedAt: "2026-12-06T20:07:00Z",
    activeDurationMs: 5000,
  });
  session = rev2.state;
  assert.equal(rev2.event.supersedes_event_id, "study-ev-2");

  progress = computeBlindStudyProgress(session);
  assert.equal(progress.completedUniquePairs, 1);
  assert.equal(progress.remainingPairs, 1);
  assert.equal(progress.correctionCount, 2);
  assert.equal(progress.totalActiveDurationMs, 25000);
  assert.equal(progress.sessionStatus, "in_progress");

  // Early incomplete export uses explicit incomplete_export status.
  const incompleteExport = buildBlindStudySessionExport(session, {
    mode: "incomplete_export",
    exportedAt: "2026-12-06T20:07:30Z",
  });
  assert.equal(incompleteExport.session_status, "incomplete_export");
  assert.equal(incompleteExport.completed_unique_pairs, 1);
  assert.equal(incompleteExport.assigned_total, 2);

  // confirmed_successor remains blocked without verified dated transition evidence.
  assert.throws(
    () =>
      recordBlindStudyDecision(session, {
        eventId: "study-ev-bad-succ",
        item: pack.items[1],
        decision: "confirmed_successor",
        reviewerId: "op-an",
        rationale: "Attempt without dated transition evidence.",
        recordedAt: "2026-12-06T20:07:45Z",
      }),
    (err) => err instanceof BlindStudyError && err.code === "invalid_event",
  );

  // Completing second pair transitions session status to completed.
  session = recordBlindStudyDecision(session, {
    eventId: "study-ev-4",
    item: pack.items[1],
    decision: "comparable_variant",
    reviewerId: "op-an",
    rationale: "12 fl oz and 355 ml match same lime sparkling water.",
    recordedAt: "2026-12-06T20:08:00Z",
    activeDurationMs: 9000,
  }).state;

  const completedExport = JSON.parse(
    exportBlindStudySessionJson(session, { exportedAt: "2026-12-06T20:08:10Z" }),
  );
  assert.equal(completedExport.kind, "matching_blind_study_session");
  assert.equal(completedExport.session_status, "completed");
  assert.equal(completedExport.completed_unique_pairs, 2);
  assert.equal(completedExport.events.length, 4);

  const exportText = JSON.stringify(completedExport);
  for (const forbidden of FORBIDDEN_BLIND_PACK_KEYS) {
    assert.equal(
      Object.prototype.hasOwnProperty.call(completedExport, forbidden),
      false,
      `Export must not contain ${forbidden}`,
    );
    assert.equal(
      exportText.includes(`"${forbidden}":`),
      false,
      `Export JSON must not serialize key ${forbidden}`,
    );
  }
});

test("session import restores matching pack state and rejects mismatched packs or tampered counts", () => {
  const pack = parseBlindReviewPackJson(JSON.stringify(makeSignedPackRaw()));
  let session = createBlindStudySession(pack, "2026-12-06T20:05:00Z");
  session = recordBlindStudyDecision(session, {
    eventId: "study-ev-10",
    item: pack.items[0],
    decision: "comparable_variant",
    reviewerId: "op-an",
    rationale: "Same product line and formulation.",
    recordedAt: "2026-12-06T20:06:00Z",
    activeDurationMs: 11000,
  }).state;

  const exportedRaw = exportBlindStudySessionJson(session, {
    mode: "incomplete_export",
    exportedAt: "2026-12-06T20:06:30Z",
  });
  const restored = importBlindStudySessionJson(exportedRaw, pack);
  assert.equal(restored.appendedCount, 1);
  assert.equal(restored.replayedCount, 0);
  assert.equal(computeBlindStudyProgress(restored.state).completedUniquePairs, 1);

  // Re-importing into existing session replays idempotently.
  const replayed = importBlindStudySessionJson(exportedRaw, pack, restored.state);
  assert.equal(replayed.appendedCount, 0);
  assert.equal(replayed.replayedCount, 1);

  // Different pack hash must reject.
  const otherPack = parseBlindReviewPackJson(
    JSON.stringify(makeSignedPackRaw({ study_id: "study-other-pack" })),
  );
  assert.throws(
    () => importBlindStudySessionJson(exportedRaw, otherPack),
    (err) => err instanceof BlindStudyError && err.code === "session_pack_mismatch",
  );

  // Wrong manifest hash in session payload must reject.
  const badManifestSession = JSON.parse(exportedRaw);
  badManifestSession.evaluator_manifest_sha256 = OTHER_SHA;
  assert.throws(
    () => importBlindStudySessionJson(JSON.stringify(badManifestSession), pack),
    (err) => err instanceof BlindStudyError && err.code === "session_pack_mismatch",
  );

  // Tampered completed_unique_pairs must reject.
  const badCountSession = JSON.parse(exportedRaw);
  badCountSession.completed_unique_pairs = 2;
  assert.throws(
    () => importBlindStudySessionJson(JSON.stringify(badCountSession), pack),
    (err) => err instanceof BlindStudyError && err.code === "invalid_session_schema",
  );

  // Non-operator event in browser study session must reject.
  const adjSession = JSON.parse(exportedRaw);
  adjSession.events[0].reviewer_role = "adjudicator";
  adjSession.events[0].provenance = "independent_adjudication";
  assert.throws(
    () => importBlindStudySessionJson(JSON.stringify(adjSession), pack),
    (err) => err instanceof BlindStudyError && err.code === "invalid_event",
  );
});

test("storage key is isolated from existing app keys and handles denied or corrupt storage safely", () => {
  assert.equal(BLIND_REVIEW_STUDY_STORAGE_KEY, "sd-matching-blind-study-v1");

  const mem = makeMemoryStorage({
    "sd-matching-review-v1": "keep-review",
    "sd-price-book-v1": "keep-price-book",
    "sd-basket-config-v1": "keep-basket",
  });

  const pack = parseBlindReviewPackJson(JSON.stringify(makeSignedPackRaw()));
  const session = recordBlindStudyDecision(createBlindStudySession(pack), {
    eventId: "study-ev-20",
    item: pack.items[0],
    decision: "skip",
    reviewerId: "op-an",
    rationale: "Ambiguous title without quantity.",
    activeDurationMs: 4000,
  }).state;

  const saved = saveBlindStudyToStorage(session, mem);
  assert.equal(saved.ok, true);
  assert.equal(saved.storageStatus, "ready");
  assert.equal(mem.store.get("sd-matching-review-v1"), "keep-review");
  assert.equal(mem.store.get("sd-price-book-v1"), "keep-price-book");
  assert.equal(mem.store.get("sd-basket-config-v1"), "keep-basket");

  const loaded = loadBlindStudyFromStorage(mem);
  assert.equal(loaded.storageStatus, "ready");
  assert.ok(loaded.state);
  assert.equal(computeBlindStudyProgress(loaded.state).completedUniquePairs, 1);

  clearBlindStudyStorage(mem);
  assert.equal(mem.store.has(BLIND_REVIEW_STUDY_STORAGE_KEY), false);
  assert.equal(mem.store.get("sd-matching-review-v1"), "keep-review");

  const denied = {
    getItem() {
      throw new Error("denied");
    },
    setItem() {
      throw new Error("denied");
    },
    removeItem() {
      throw new Error("denied");
    },
  };
  assert.equal(loadBlindStudyFromStorage(denied).storageStatus, "unavailable");
  assert.equal(saveBlindStudyToStorage(session, denied).storageStatus, "unavailable");

  const corrupt = makeMemoryStorage({ [BLIND_REVIEW_STUDY_STORAGE_KEY]: "{not-valid-json" });
  const corruptLoad = loadBlindStudyFromStorage(corrupt);
  assert.equal(corruptLoad.storageStatus, "corrupt");
  assert.equal(corruptLoad.state, null);
});

test("active study timer reuses matchingReview idle pause, visibility pause, pair switch, and cap", () => {
  let timer = createReviewTimerState(1000, "101::205", true);
  timer = tickReviewTimer(timer, 21000, true);
  assert.equal(getActiveDurationMs(timer, 21000, true), 20000);

  timer = tickReviewTimer(timer, 90000, true);
  assert.equal(timer.isIdlePaused, true);
  assert.equal(timer.accumulatedMs, IDLE_PAUSE_MS);

  timer = recordReviewActivity(timer, 91000);
  timer = pauseReviewTimer(timer, 96000);
  timer = tickReviewTimer(timer, 120000, true);
  assert.equal(timer.accumulatedMs, IDLE_PAUSE_MS + 5000);

  timer = resumeReviewTimer(timer, 121000);
  timer = tickReviewTimer(timer, 126000, false);
  assert.equal(timer.accumulatedMs, IDLE_PAUSE_MS + 5000);

  const switched = switchReviewTimerPair(timer, 130000, "301::405", true);
  assert.equal(switched.pairId, "301::405");
  assert.equal(switched.accumulatedMs, 0);
  assert.ok(MAX_ACTIVE_DURATION_MS >= 1_800_000);
});

test("BlindReviewStudy component defines all used i18n keys in EN/VI and contains zero leakage tokens", () => {
  const source = readFileSync("apps/web/src/components/matching/BlindReviewStudy.tsx", "utf8");

  const keyCalls = Array.from(source.matchAll(/tr\("([^"]+)"/g), (m) => m[1]);
  assert.ok(keyCalls.length > 10);
  for (const key of keyCalls) {
    assert.ok(
      source.includes(`"${key}":`),
      `Missing fallback definition for ${key} in BlindReviewStudy.tsx`,
    );
  }

  for (const decision of [
    "comparable_variant",
    "coexisting_package_size",
    "different_variant",
    "confirmed_successor",
    "unknown",
    "skip",
    "disagreement",
  ]) {
    assert.ok(source.includes(`"matchingStudy.decision.${decision}":`), `Missing ${decision} fallback`);
  }

  const strictUiTokens = [
    "arm_a",
    "arm_b",
    "arm_a_rules",
    "arm_b_frozen_model",
    "model_score",
    "baseline_score",
    "calibrated_probability",
    "decision_state",
    "unresolved_reason",
    "family_id",
    "pilot_pair_status",
    "reviewed_label",
    "score_kind",
    "frozen_threshold",
    "component_id",
  ];
  for (const token of strictUiTokens) {
    assert.equal(
      source.includes(token),
      false,
      `BlindReviewStudy.tsx must not contain unblinded token ${token}`,
    );
  }

  // Must not preselect a default outcome or enable submit when decision is null.
  assert.ok(source.includes("useState<ReviewDecision | null>(null)"));
  assert.ok(source.includes("disabled={decision === null}"));
});

test("storage schema v2 persists UI checkpoint, pause state, bounded timers, and migrates v1 safely", () => {
  const pack = parseBlindReviewPackJson(JSON.stringify(makeSignedPackRaw()));
  let session = createBlindStudySession(pack, "2026-12-06T20:05:00Z");

  // Unreviewed item 0 locks forward navigation past index 0.
  assert.equal(getNextUnreviewedStudyIndex(pack, session.log), 0);
  assert.equal(getMaxNavigableStudyIndex(pack, session.log), 0);

  // Record decision for pair 0 clears its in-flight timer and unlocks index 1.
  session = updateBlindStudyUiState(session, {
    currentItemIndex: 0,
    isManuallyPaused: false,
    inFlightPairTimers: { [pack.items[0].pair_id]: 4200 },
  });
  session = recordBlindStudyDecision(session, {
    eventId: "study-v2-ev-1",
    item: pack.items[0],
    decision: "comparable_variant",
    reviewerId: "op-an",
    rationale: "Verified exact flavor and size match.",
    recordedAt: "2026-12-06T20:06:00Z",
    activeDurationMs: 4200,
  }).state;
  assert.equal(session.ui_state.in_flight_pair_timers[pack.items[0].pair_id], undefined);
  assert.equal(getNextUnreviewedStudyIndex(pack, session.log), 1);
  assert.equal(getMaxNavigableStudyIndex(pack, session.log), 1);

  // Advance to index 1, accumulate 8500 ms, pause manually, and persist as v2 envelope.
  session = updateBlindStudyUiState(session, {
    currentItemIndex: 1,
    isManuallyPaused: true,
    inFlightPairTimers: { [pack.items[1].pair_id]: 8500 },
  });
  const mem = makeMemoryStorage();
  const saved = saveBlindStudyToStorage(session, mem);
  assert.equal(saved.ok, true);

  const rawV2 = JSON.parse(mem.store.get(BLIND_REVIEW_STUDY_STORAGE_KEY));
  assert.equal(rawV2.schema_version, 2);
  assert.equal(rawV2.ui_state.current_item_index, 1);
  assert.equal(rawV2.ui_state.current_pair_id, pack.items[1].pair_id);
  assert.equal(rawV2.ui_state.is_manually_paused, true);
  assert.equal(rawV2.ui_state.in_flight_pair_timers[pack.items[1].pair_id], 8500);

  const reloaded = loadBlindStudyFromStorage(mem);
  assert.equal(reloaded.storageStatus, "ready");
  assert.equal(reloaded.state.ui_state.current_item_index, 1);
  assert.equal(reloaded.state.ui_state.is_manually_paused, true);
  assert.equal(reloaded.state.ui_state.in_flight_pair_timers[pack.items[1].pair_id], 8500);

  // Legacy v1 storage migrates cleanly to next unreviewed index with pause=false.
  const v1Envelope = {
    schema_version: 1,
    kind: rawV2.kind,
    pack: rawV2.pack,
    session: rawV2.session,
  };
  const v1Mem = makeMemoryStorage({
    [BLIND_REVIEW_STUDY_STORAGE_KEY]: JSON.stringify(v1Envelope),
  });
  const migrated = loadBlindStudyFromStorage(v1Mem);
  assert.equal(migrated.storageStatus, "ready");
  assert.equal(migrated.state.ui_state.current_item_index, 1);
  assert.equal(migrated.state.ui_state.is_manually_paused, false);
  assert.deepEqual(migrated.state.ui_state.in_flight_pair_timers, {});

  // Corrupted or out-of-bounds v2 ui_state must return corrupt rather than silently trusting it.
  const badTimerEnv = structuredClone(rawV2);
  badTimerEnv.ui_state.in_flight_pair_timers[pack.items[1].pair_id] = MAX_ACTIVE_DURATION_MS + 1;
  const badMem = makeMemoryStorage({
    [BLIND_REVIEW_STUDY_STORAGE_KEY]: JSON.stringify(badTimerEnv),
  });
  const corruptLoad = loadBlindStudyFromStorage(badMem);
  assert.equal(corruptLoad.storageStatus, "corrupt");
  assert.equal(corruptLoad.state, null);

  // Unknown pair or mismatched current_pair_id is rejected as corrupt.
  const badPairEnv = structuredClone(rawV2);
  badPairEnv.ui_state.current_pair_id = pack.items[0].pair_id;
  const badPairMem = makeMemoryStorage({
    [BLIND_REVIEW_STUDY_STORAGE_KEY]: JSON.stringify(badPairEnv),
  });
  assert.equal(loadBlindStudyFromStorage(badPairMem).storageStatus, "corrupt");
});
