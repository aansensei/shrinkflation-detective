import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { isMatchingQueueArtifact, matchingQueueLoadState } from "../apps/web/src/lib/matchingQueue.ts";

const readArtifact = () => JSON.parse(readFileSync("services/ml/matching/sample_queue_preview.v1.json", "utf8"));

test("producer preview meets the consumer contract and respects expiry and future timestamps", () => {
  const artifact = readArtifact();
  assert.equal(isMatchingQueueArtifact(artifact), true);
  assert.equal(matchingQueueLoadState(artifact, Date.parse(artifact.generated_at)), "ready");
  assert.equal(matchingQueueLoadState(artifact, Date.parse(artifact.expires_at)), "expired");
  assert.equal(matchingQueueLoadState(artifact, Date.parse(artifact.generated_at) - 600_000), "unavailable");
});

const corruptions = {
  missing_metrics: a => { a.evaluation_summary = {}; },
  missing_metadata: a => { delete a.model_version; },
  invalid_fraction: a => { a.evaluation_summary.model_average_precision = 1.1; },
  nonfinite_metric: a => { a.evaluation_summary.log_loss = Infinity; },
  invalid_count: a => { a.evaluation_summary.test_pairs = -1; },
  inconsistent_counts: a => { a.evaluation_summary.unknown_pairs += 1; },
  invalid_expiry: a => { a.expires_at = a.generated_at; },
  invalid_probability: a => { a.items[0].calibrated_probability = 4; },
  duplicate_pair: a => { a.items.push(structuredClone(a.items[0])); },
  duplicate_rank: a => { a.items[1].rank = a.items[0].rank; },
  different_identity: a => { a.items[0].pair_id = "1::2"; },
  unsafe_url: a => { a.items[0].left.source_url = "https://world.openfoodfacts.org.attacker.test/product/1"; },
  malformed_reason: a => { a.items[0].reasons = [null]; },
  invalid_score: a => { a.items[0].model_score = NaN; },
  unsupported_promotion: a => { a.gate_status = "ready_for_review"; a.gate_reasons = []; },
  invalid_bundle_sha: a => { a.bundle_sha256 = "xyz"; },
  invalid_capture_sha: a => { a.capture_sha256 = "1234"; },
  invalid_score_kind: a => { a.score_kind = "calibrated_probability"; },
  invalid_pilot_status: a => { a.items[0].pilot_pair_status = "auto_promoted"; },
  invalid_coverage: a => { a.cohort_coverage = { total_active_products: -1 }; },
};

test("queue accepts full v2 provenance metadata", () => {
  const artifact = readArtifact();
  artifact.capture_id = "cap-20261206T204514Z-test";
  artifact.capture_sha256 = "a".repeat(64);
  artifact.source_fetched_at = artifact.generated_at;
  artifact.bundle_id = "bundle-logreg-l2-c0.05-v1-d4bb242fe0cb";
  artifact.bundle_sha256 = "b".repeat(64);
  artifact.model_parameters_sha256 = "c".repeat(64);
  artifact.feature_version = "matching-features-v1";
  artifact.feature_schema_sha256 = "d".repeat(64);
  artifact.feature_implementation_sha256 = "e".repeat(64);
  artifact.score_kind = "uncalibrated_logistic_score";
  artifact.threshold_scale = "uncalibrated_logistic_score";
  artifact.cohort_coverage = {
    total_active_products: 100,
    cohort_products_named_branded: 20,
    distinct_families: 5,
    eligible_candidates_total: 10,
    unreviewed_candidates_in_queue: 10,
    inspected_pilot_in_queue: 0,
  };
  artifact.items[0].pilot_pair_status = "unreviewed_candidate";
  assert.equal(isMatchingQueueArtifact(artifact), true);
});
for (const [name, mutate] of Object.entries(corruptions)) {
  test(`queue rejects ${name}`, () => {
    const artifact = readArtifact();
    mutate(artifact);
    assert.equal(isMatchingQueueArtifact(artifact), false);
  });
}
