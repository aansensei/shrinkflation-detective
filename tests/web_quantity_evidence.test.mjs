import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import {
  evaluateQuantityEvidenceCase,
  loadCanonicalQuantityEvidence,
  matchQuantityEvidenceToSeries,
  validateQuantityEvidenceRegistry,
} from "../apps/web/src/lib/quantityEvidence.ts";
import { VERIFIED_SHRINK_CASES, toVerifiedShrinkCase } from "../apps/web/src/lib/verifiedShrinkCases.ts";

const golden = JSON.parse(
  readFileSync(resolve("tests/fixtures/quantity_evidence_golden.json"), "utf8"),
);
const enMessages = JSON.parse(readFileSync(resolve("apps/web/src/i18n/en.json"), "utf8"));
const viMessages = JSON.parse(readFileSync(resolve("apps/web/src/i18n/vi.json"), "utf8"));

test("canonical quantity evidence derives VERIFIED_SHRINK_CASES with zero exact real joins", () => {
  const canonical = loadCanonicalQuantityEvidence();
  assert.equal(canonical.schemaVersion, 1);
  assert.equal(canonical.isSynthetic, false);
  assert.equal(canonical.caseCount, 6);
  assert.equal(canonical.historicalReadyCount, 6);
  assert.equal(canonical.exactJoinEligibleCount, 0);
  assert.deepEqual(
    VERIFIED_SHRINK_CASES.map((c) => c.id),
    canonical.cases.map((c) => c.id),
  );
  for (const item of VERIFIED_SHRINK_CASES) {
    assert.ok(item.evidence, `${item.id} should include canonical evidence metadata`);
    assert.equal(item.evidence.exactJoinStatus, "blocked");
  }
});

test("shared golden fixtures match exact unrounded arithmetic and eligibility in TypeScript", () => {
  const validated = validateQuantityEvidenceRegistry(golden);
  const byId = new Map(validated.cases.map((c) => [c.id, c]));

  for (const raw of golden.cases) {
    const ev = byId.get(raw.id);
    assert.ok(ev, `Missing evaluated case ${raw.id}`);
    const exp = raw.expected;
    assert.equal(ev.eligibility.historicalComparison.status, exp.historical_status, raw.id);
    assert.equal(ev.eligibility.exactObservationJoin.status, exp.exact_join_status, raw.id);
    if (exp.exact_join_reasons) {
      assert.deepEqual(ev.eligibility.exactObservationJoin.reasons, exp.exact_join_reasons, raw.id);
    }
    if (exp.historical_reasons) {
      assert.deepEqual(ev.eligibility.historicalComparison.reasons, exp.historical_reasons, raw.id);
    }
    if (exp.historical_status === "ready") {
      assert.equal(ev.eligibility.historicalComparison.dimension, exp.dimension, raw.id);
      assert.ok(
        Math.abs(ev.eligibility.historicalComparison.shelfPriceChangePct - Number(exp.shelf_price_change_pct)) < 1e-8,
        `${raw.id}: shelfPriceChangePct`,
      );
      assert.ok(
        Math.abs(ev.eligibility.historicalComparison.quantityChangePct - Number(exp.quantity_change_pct)) < 1e-8,
        `${raw.id}: quantityChangePct`,
      );
      assert.ok(
        Math.abs(ev.eligibility.historicalComparison.unitCostChangePct - Number(exp.unit_cost_change_pct)) < 1e-8,
        `${raw.id}: unitCostChangePct`,
      );
    }
  }
});

test("end-to-end positive fixture matching enforces strict identity, conflicts, and synthetic isolation", () => {
  const validatedSynth = validateQuantityEvidenceRegistry(golden);
  assert.throws(() => matchQuantityEvidenceToSeries(validatedSynth, []), /Synthetic/);

  const series = [
    {
      id: "s-match",
      barcode: "0012345678905",
      store: "Pinecrest Market",
      currency: "USD",
      points: [
        { observed_at: "2026-01-15", price: "4.99" },
        { observed_at: "2026-03-15", price: "4.99" },
      ],
    },
    {
      id: "s-other-store",
      barcode: "0012345678905",
      store: "Different Store",
      currency: "USD",
      points: [
        { observed_at: "2026-01-15", price: "4.99" },
        { observed_at: "2026-03-15", price: "4.99" },
      ],
    },
  ];
  for (const item of series) Object.assign(item, { country: "US", location_id: 101, price_basis: "package" });
  const res = matchQuantityEvidenceToSeries(validatedSynth, series, { allowSynthetic: true });
  assert.equal(res.matchedSeriesCount, 1);
  assert.equal(res.unmatchedSeriesCount, 1);
  assert.equal(res.conflictCount, 0);
  assert.equal(res.matchedSeries[0].caseId, "fixture-oz-unchanged-price");

  // Reject unsafe URL, boolean quantity, and contradictory exact dates.
  const badUrl = structuredClone(golden.cases[0]);
  badUrl.source.url = "javascript:alert(1)";
  assert.throws(() => evaluateQuantityEvidenceCase(badUrl));

  const badBool = structuredClone(golden.cases[0]);
  badBool.before.quantity = true;
  assert.throws(() => evaluateQuantityEvidenceCase(badBool));

  const badDates = structuredClone(golden.cases[0]);
  badDates.after.observed_period = { precision: "exact_date", value: "2026-01-10" };
  assert.throws(() => evaluateQuantityEvidenceCase(badDates));
});

test("EN and VI verified evidence keys maintain parity, diacritics, and punctuation rules", () => {
  const enKeys = Object.keys(enMessages).filter((k) => k.startsWith("verified.")).sort();
  const viKeys = Object.keys(viMessages).filter((k) => k.startsWith("verified.")).sort();
  assert.deepEqual(enKeys, viKeys);
  for (const [lang, dict] of [["en", enMessages], ["vi", viMessages]]) {
    for (const key of enKeys) {
      const value = dict[key];
      assert.equal(typeof value, "string", `${lang}:${key}`);
      assert.ok(value.trim().length > 0, `${lang}:${key}`);
      assert.equal(/[\u2013\u2014]/.test(value), false, `${lang}:${key} has em/en dash`);
      assert.equal(/\s-\s/.test(value), false, `${lang}:${key} has spaced hyphen`);
    }
  }
  assert.match(viMessages["verified.evidenceLimitation"], /[\u00C0-\u1EF9]/);
});

test("history matching rejects wrong market, branch, price basis, price and same-day disagreement", () => {
  const registry = validateQuantityEvidenceRegistry(golden);
  const base = { id: "scope", barcode: "0012345678905", store: "Pinecrest Market",
    currency: "USD", country: "US", location_id: 101, price_basis: "package",
    points: [{ observed_at: "2026-01-15", price: "4.99" }, { observed_at: "2026-03-15", price: "4.99" }] };
  assert.equal(matchQuantityEvidenceToSeries(registry, [base], { allowSynthetic: true }).matchedSeriesCount, 1);
  for (const change of [{ country: "CA" }, { location_id: 102 }, { price_basis: "kg" },
    { points: [{ observed_at: "2026-01-15", price: "100" }, base.points[1]] },
    { points: [...base.points, { observed_at: "2026-01-15", price: "5.49" }] }]) {
    assert.equal(matchQuantityEvidenceToSeries(registry, [{ ...base, ...change }], { allowSynthetic: true }).matchedSeriesCount, 0);
  }
  const publicUnreviewed = validateQuantityEvidenceRegistry({ ...golden, is_synthetic: false });
  assert.equal(publicUnreviewed.exactJoinEligibleCount, 0);
});

test("shelf adapter preserves currency and computes mixed-unit multipack quantities", () => {
  const raw = structuredClone(golden.cases.find(c => c.id === "fixture-mixed-units-multipack"));
  raw.presentation = { shape: "bottle", illustration: "detergent" };
  const result = toVerifiedShrinkCase(evaluateQuantityEvidenceCase(raw));
  assert.equal(result.prices.currency, "USD");
  assert.equal(result.country, "US");
  assert.equal(result.oldQuantity, 2000);
  assert.equal(result.newQuantity, 1500);
  assert.equal(result.unit, "ml");
  for (const value of ["0x10", "1_000", "1e10000", "1e-10000"]) {
    const invalid = structuredClone(raw);
    invalid.before.quantity = value;
    assert.throws(() => evaluateQuantityEvidenceCase(invalid));
  }
});

test("Python fixture export is consumed by the frontend matcher and shelf adapter", () => {
  const directory = mkdtempSync(resolve(tmpdir(), "sd-evidence-"));
  try {
    const raw = structuredClone(golden);
    raw.cases[0].presentation = { shape: "pouch", illustration: "chips" };
    const source = resolve(directory, "fixture-registry.json");
    const snapshot = resolve(directory, "fixture-prices.json");
    const output = resolve(directory, "fixture-export.json");
    const series = { id: "fixture-integration", barcode: "0012345678905", store: "Pinecrest Market",
      currency: "USD", country: "US", location_id: 101, price_basis: "package",
      points: [{ observed_at: "2026-01-15", price: "4.99" }, { observed_at: "2026-03-15", price: "4.99" }] };
    writeFileSync(source, JSON.stringify(raw));
    writeFileSync(snapshot, JSON.stringify({ history: { series: [series] } }));
    const localPython = process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python";
    const python = process.env.SD_TEST_PYTHON ?? (existsSync(localPython) ? resolve(localPython) : "python");
    execFileSync(python, ["-c", "from pathlib import Path; import sys; from services.ingestion.quantity_evidence import export_quantity_evidence; export_quantity_evidence(registry_path=Path(sys.argv[1]), snapshot_path=Path(sys.argv[2]), output_path=Path(sys.argv[3]), allow_synthetic=True)", source, snapshot, output]);
    const artifact = JSON.parse(readFileSync(output, "utf8"));
    const consumed = validateQuantityEvidenceRegistry(artifact);
    const match = matchQuantityEvidenceToSeries(consumed, [series], { allowSynthetic: true });
    assert.equal(match.matchedSeriesCount, artifact.matching.matched_series_count);
    assert.equal(match.matchedSeries[0].caseId, artifact.matching.matched_series[0].case_id);
    const card = toVerifiedShrinkCase(consumed.cases[0]);
    assert.equal(card.oldQuantity, 10);
    assert.equal(card.newQuantity, 8.5);
    assert.equal(card.prices.currency, "USD");
    assert.ok(Math.abs(consumed.cases[0].eligibility.historicalComparison.unitCostChangePct - 17.6470588235294) < 1e-9);
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
});
