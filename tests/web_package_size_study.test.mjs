import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import {
  computeChartLayout,
  extractCaseCategories,
  filterStudyCases,
  findSensitivity,
  findSourcePeriod,
  formatStudyCategory,
  isPackageSizeStudy,
  partitionStudyYears,
  trendRobustnessLimits,
  robustnessForestRows,
  coverageGroups,
  providerPeriodGroups,
  pooledPeriodEstimates,
  isChangeDistribution,
  USDA_CATEGORY_VI,
} from "../apps/web/src/lib/packageSizeStudy.ts";

const studyArtifact = JSON.parse(
  readFileSync(resolve("apps/web/public/data/package-size-study.json"), "utf8"),
);

test("trend limits use validated artifact intervals and require agreement across seeds", () => {
  assert.equal(isPackageSizeStudy(studyArtifact), true);
  const limits = trendRobustnessLimits(studyArtifact);
  assert.ok(limits);
  const largest = studyArtifact.robustness.variants.find((row) => row.name === "without_largest_10");
  const equal = studyArtifact.robustness.variants.find((row) => row.name === "equal_brand_owner");
  assert.equal(limits.ownerCount, largest.removed_brands.length);
  assert.deepEqual(limits.largest, largest.label_insight);
  assert.deepEqual(limits.equal, equal.label_insight);
  const absent = structuredClone(studyArtifact);
  delete absent.robustness;
  assert.equal(isPackageSizeStudy(absent), true);
  assert.equal(trendRobustnessLimits(absent), null);
  for (const damage of ["nonfinite", "reversed", "missingSecond", "duplicate"]) {
    const invalid = structuredClone(studyArtifact);
    const row = invalid.robustness.variants[0];
    if (damage === "nonfinite") row.label_insight.ci_low = Infinity;
    if (damage === "reversed") row.label_insight.ci_low = row.label_insight.ci_high + 1;
    if (damage === "missingSecond") delete row.second_seed;
    if (damage === "duplicate") invalid.robustness.variants.push(row);
    assert.equal(isPackageSizeStudy(invalid), false, damage);
  }
  const unstable = structuredClone(studyArtifact);
  const row = unstable.robustness.variants.find((item) => item.name === "without_largest_10");
  row.label_insight.conclusion = "seed_sensitive";
  assert.equal(trendRobustnessLimits(unstable), null);
});

test("isPackageSizeStudy accepts the generated Phase A US FDC study artifact", () => {
  assert.equal(isPackageSizeStudy(studyArtifact), true);
  assert.equal(studyArtifact.schema_version, 1);
  assert.ok(studyArtifact.cases.length > 0);
  assert.ok(studyArtifact.categories.length > 0);
});

test("isPackageSizeStudy rejects missing, tampered, or malformed study payloads", () => {
  assert.equal(isPackageSizeStudy(null), false);
  assert.equal(isPackageSizeStudy({}), false);
  assert.equal(isPackageSizeStudy({ ...studyArtifact, schema_version: 2 }), false);
  assert.equal(isPackageSizeStudy({ ...studyArtifact, yearly: [] }), false);
  assert.equal(
    isPackageSizeStudy({
      ...studyArtifact,
      provenance: { ...studyArtifact.provenance, precision_status: "" },
    }),
    false,
  );
  assert.equal(
    isPackageSizeStudy({
      ...studyArtifact,
      cases: [{ ...studyArtifact.cases[0], direction: "other" }],
    }),
    false,
  );
  assert.equal(
    isPackageSizeStudy({
      ...studyArtifact,
      cases: [{ ...studyArtifact.cases[0], fdc_url_after: "http://insecure.example" }],
    }),
    false,
  );
  assert.equal(
    isPackageSizeStudy({
      ...studyArtifact,
      unconfirmed_new_barcode_candidates: { bad: true },
    }),
    false,
  );
});

test("partitionStudyYears separates eligible years from thin and suppressed years", () => {
  const { eligible, thinOrSuppressed, thin, suppressed } = partitionStudyYears(studyArtifact.yearly);
  assert.deepEqual(
    eligible.map((y) => y.year),
    [2021, 2022, 2023],
  );
  assert.deepEqual(
    thin.map((y) => y.year),
    [2018, 2019, 2020, 2024, 2025],
  );
  assert.deepEqual(
    suppressed.map((y) => y.year),
    [2018, 2019, 2020, 2025],
  );
  assert.equal(eligible.length + thinOrSuppressed.length, studyArtifact.yearly.length);
});

test("filterStudyCases filters by direction, category, and case-insensitive search query", () => {
  const all = filterStudyCases(studyArtifact.cases);
  assert.equal(all.length, studyArtifact.cases.length);

  const reductions = filterStudyCases(studyArtifact.cases, { direction: "reduction" });
  assert.ok(reductions.length > 0);
  assert.ok(reductions.every((c) => c.direction === "reduction"));

  const enlargements = filterStudyCases(studyArtifact.cases, { direction: "enlargement" });
  assert.ok(enlargements.length > 0);
  assert.ok(enlargements.every((c) => c.direction === "enlargement"));
  assert.equal(reductions.length + enlargements.length, all.length);

  const categories = extractCaseCategories(studyArtifact.cases);
  assert.ok(categories.length > 1);
  const firstCat = categories[0];
  const catFiltered = filterStudyCases(studyArtifact.cases, { category: firstCat });
  assert.ok(catFiltered.length > 0);
  assert.ok(catFiltered.every((c) => c.category === firstCat));

  const sample = studyArtifact.cases[0];
  const byQuery = filterStudyCases(studyArtifact.cases, {
    query: sample.gtin.toLowerCase(),
  });
  assert.ok(byQuery.some((c) => c.id === sample.id));

  assert.deepEqual(
    filterStudyCases(studyArtifact.cases, { query: "nonexistent-xyz-999999" }),
    [],
  );
});

test("the artifact reports the rise inside a single data provider", () => {
  const rise = studyArtifact.source_rise;
  const before = findSourcePeriod(studyArtifact, rise.source, rise.from_label);
  const after = findSourcePeriod(studyArtifact, rise.source, rise.to_label);
  assert.ok(Math.abs(after.reduction_share_pct - before.reduction_share_pct - rise.points) < 0.02);
  assert.equal(isPackageSizeStudy({ ...studyArtifact, by_source: undefined }), false);
  assert.equal(isPackageSizeStudy({ ...studyArtifact, source_rise: { points: "x" } }), false);
});

test("findSensitivity retrieves named sensitivity specifications", () => {
  const primary = findSensitivity(studyArtifact, "2_to_25_pct");
  assert.ok(primary);
  assert.equal(primary.reductions, studyArtifact.headline.total_reductions);
  assert.equal(findSensitivity(studyArtifact, "missing_spec"), undefined);
});

test("US package size study EN and VI copy satisfies parity, diacritics, and dash rules", () => {
  const en = JSON.parse(readFileSync(resolve("apps/web/src/i18n/en.json"), "utf8"));
  const vi = JSON.parse(readFileSync(resolve("apps/web/src/i18n/vi.json"), "utf8"));

  const studyKeys = Object.keys(en).filter(
    (k) =>
      k.startsWith("study.") ||
      k.startsWith("methodStudy.") ||
      k === "nav.finding" ||
      k === "nav.method" ||
      k === "nav.compare" ||
      k === "nav.shopTools",
  );
  assert.ok(studyKeys.length >= 60);

  for (const key of studyKeys) {
    assert.ok(Object.hasOwn(vi, key), `Missing VI key: ${key}`);
    for (const [lang, dict] of [
      ["en", en],
      ["vi", vi],
    ]) {
      const value = dict[key];
      assert.equal(typeof value, "string", `${lang}:${key}`);
      assert.ok(value.trim().length > 0, `${lang}:${key} empty`);
      assert.equal(/[\u2013\u2014]/.test(value), false, `${lang}:${key} has em/en dash`);
      assert.equal(/\s-\s/.test(value), false, `${lang}:${key} has spaced hyphen`);
    }
  }

  assert.match(vi["study.cases.notVerifiedNotice"], /[\u00C0-\u1EF9]/);
  assert.match(vi["study.chart.thinWarning"], /[\u00C0-\u1EF9]/);
  assert.match(vi["methodStudy.title"], /[\u00C0-\u1EF9]/);
  assert.equal(en["study.headline.kicker"].startsWith("Section "), false);
  assert.equal(vi["study.headline.kicker"].startsWith("Mục "), false);
  assert.equal(en["study.headline.medianSummary"].includes("{red}"), false);
  assert.equal(vi["study.headline.medianSummary"].includes("{red}"), false);
});

test("USDA categories have Vietnamese display names with fallback and preserve raw filter keys", () => {
  const allStudyCats = new Set([
    ...studyArtifact.categories.map((c) => c.category),
    ...studyArtifact.cases.map((c) => c.category),
    ...(studyArtifact.unconfirmed_new_barcode_candidates?.target_categories ?? []),
  ]);

  for (const raw of allStudyCats) {
    assert.ok(Object.hasOwn(USDA_CATEGORY_VI, raw), `Missing VI category mapping for: ${raw}`);
    const viName = formatStudyCategory(raw, "vi");
    assert.ok(viName.trim().length > 0);
    assert.match(viName, /[\u00C0-\u1EF9]/, `Expected diacritics in VI category: ${raw} -> ${viName}`);
    assert.equal(/[\u2013\u2014]/.test(viName), false);
    assert.equal(/\s-\s/.test(viName), false);
    assert.equal(formatStudyCategory(raw, "en"), raw);
  }

  assert.equal(formatStudyCategory("Unlisted Custom Category", "vi"), "Unlisted Custom Category");
  assert.deepEqual(extractCaseCategories(studyArtifact.cases).includes("Yogurt"), true);
  assert.ok(filterStudyCases(studyArtifact.cases, { query: "sữa chua" }).length > 0);
});

test("computeChartLayout keeps chart text >= 11 px on phones and proportional on desktop", () => {
  for (const width of [262, 344]) {
    const layout = computeChartLayout(width, 5);
    assert.equal(layout.width, width);
    assert.ok(layout.fontSize >= 11, `Expected fontSize >= 11 for ${width}px, got ${layout.fontSize}`);
    assert.ok(layout.slotWidth > layout.barWidth * 2);
  }
  const desktop = computeChartLayout(1152, 5);
  assert.ok(desktop.fontSize >= 12 && desktop.fontSize <= 16);
});

import { FROZEN_PRECISION_MANIFEST_SHA256, isPublicPrecision } from "../apps/web/src/lib/packageSizePrecision.ts";

test("optional measured precision rejects invalid or reversed fixture bounds", () => {
  const fixture = {
    schema_version: 1, manifest_sha256: FROZEN_PRECISION_MANIFEST_SHA256,
    zip_sha256: studyArtifact.provenance.zip_sha256, population_size: 719, sample_size: 60,
    scenarios: {
      unsure_wrong: { precision_pct: 70, ci_low: 50, ci_high: 85 },
      unsure_correct: { precision_pct: 80, ci_low: 60, ci_high: 95 },
    },
  };
  const validate = (value) => isPublicPrecision(value, fixture.zip_sha256, 60, 719);
  assert.equal(validate(fixture), true);
  assert.equal(validate(null), false);
  assert.equal(validate({ status: "unmeasured" }), false);
  for (const update of [{ manifest_sha256: "bad" }, { sample_size: 59 }, { population_size: 1 },
    { scenarios: { ...fixture.scenarios, unsure_wrong: { precision_pct: 70, ci_low: 80, ci_high: 90 } } },
    { scenarios: { ...fixture.scenarios, unsure_correct: { precision_pct: 65, ci_low: 45, ci_high: 95 } } }]) {
    assert.equal(validate({ ...fixture, ...update }), false);
  }
});

test("robustness forest reads ordered estimates and intervals from the artifact without substitution", () => {
  const fixture = structuredClone(studyArtifact);
  // Synthetic chart estimates isolate the display transformation from published results.
  for (const row of [
    fixture.robustness.baseline,
    ...fixture.robustness.variants,
    fixture.robustness.leave_one_out_min,
    fixture.robustness.leave_one_out_max,
  ]) {
    row.reduction_share_pct = 55;
    row.ci_low = 42;
    row.ci_high = 66;
    row.label_insight.difference_points = 3;
    row.label_insight.ci_low = -4;
    row.label_insight.ci_high = 9;
  }
  const path = resolve(mkdtempSync(resolve(tmpdir(), "synthetic-forest-")), "study.json");
  writeFileSync(path, JSON.stringify(fixture));
  const loaded = JSON.parse(readFileSync(path, "utf8"));
  assert.ok(isPackageSizeStudy(loaded));
  const rows = robustnessForestRows(loaded);
  assert.equal(rows.length, 1 + loaded.robustness.variants.length + 2);
  assert.equal(rows[0].name, "baseline");
  assert.deepEqual(rows[0].share, { value: 55, low: 42, high: 66 });
  assert.deepEqual(rows[0].rise, { value: 3, low: -4, high: 9 });
  assert.equal(rows[1].excludedCount, loaded.robustness.variants[0].removed_brands.length);
  assert.equal(rows.at(-1).removedBrand, loaded.robustness.leave_one_out_max.removed_brand);
  assert.deepEqual(robustnessForestRows({ ...loaded, robustness: undefined }), []);
  loaded.robustness.baseline.ci_low = -1;
  assert.equal(isPackageSizeStudy(loaded), false);
});

test("coverage keeps record, pair and event scales separate and uses both denominators", () => {
  const synthetic = {
    provenance: { us_rows: 100, readable_package_weight_rows: 50,
      empty_package_weight_rows: 48, unparseable_package_weight_rows: 2,
      updated_pairs_total: 20 },
    headline: { total_reductions: 3, total_enlargements: 2 },
  };
  const path = resolve(mkdtempSync(resolve(tmpdir(), "synthetic-coverage-")), "study.json");
  writeFileSync(path, JSON.stringify(synthetic));
  const result = coverageGroups(JSON.parse(readFileSync(path, "utf8")));
  assert.deepEqual(result.groups.map(group => group.total), [100, 20, 5]);
  assert.equal(result.retainedShare, 60);
  assert.equal(result.comparableShare, 15);
  synthetic.provenance.updated_pairs_total = 0;
  assert.equal(coverageGroups(synthetic).comparableShare, null);
});

test("provider panels preserve stored intervals and hide suppressed or missing estimates", () => {
  const synthetic = { by_source: [
    { source: "A", label: "2000", reduction_share_pct: 70, ci_low: 35, ci_high: 90, is_suppressed: false },
    { source: "B", label: "2000", reduction_share_pct: 100, ci_low: 100, ci_high: 100, is_suppressed: true },
    { source: "B", label: "2001", reduction_share_pct: 30, ci_low: 10, ci_high: 45, is_suppressed: false },
  ] };
  const path = resolve(mkdtempSync(resolve(tmpdir(), "synthetic-provider-")), "study.json");
  writeFileSync(path, JSON.stringify(synthetic));
  const groups = providerPeriodGroups(JSON.parse(readFileSync(path, "utf8")));
  assert.deepEqual(groups[0].rows[0].estimate, { value: 70, low: 35, high: 90 });
  assert.deepEqual(groups[0].rows[1], { period: "2001", estimate: null, suppressed: false });
  assert.deepEqual(groups[1].rows[0], { period: "2000", estimate: null, suppressed: true });
  assert.deepEqual(groups[1].rows[1].estimate, { value: 30, low: 10, high: 45 });
  synthetic.by_source[0].ci_low = 80;
  assert.equal(providerPeriodGroups(synthetic)[0].rows[0].estimate, null);
});


test("home periods preserve the supplied pooled intervals and show missing values without estimates", () => {
  const synthetic = { pooled_periods: [
    { label: "2000", reduction_share_pct: 45, ci_low: 30, ci_high: 70 },
    { label: "2001", reduction_share_pct: null, ci_low: null, ci_high: null },
    { label: "2002", reduction_share_pct: 75, ci_low: 80, ci_high: 90 },
  ] };
  const path = resolve(mkdtempSync(resolve(tmpdir(), "synthetic-pooled-periods-")), "study.json");
  writeFileSync(path, JSON.stringify(synthetic));
  assert.deepEqual(pooledPeriodEstimates(JSON.parse(readFileSync(path, "utf8"))), [
    { period: "2000", estimate: { value: 45, low: 30, high: 70 } },
    { period: "2001", estimate: null },
    { period: "2002", estimate: null },
  ]);
});


test("change distribution reconciles all bins to both direction totals", () => {
  const synthetic = { bin_edges: [-25,-20,-15,-10,-5,0,5,10,15,20,25], counts: [1,1,0,0,2,1,1,0,0,2] };
  const path = resolve(mkdtempSync(resolve(tmpdir(), "synthetic-histogram-")), "distribution.json");
  writeFileSync(path, JSON.stringify(synthetic));
  const loaded = JSON.parse(readFileSync(path, "utf8"));
  const headline = { total_reductions: 4, total_enlargements: 4 };
  assert.equal(isChangeDistribution(loaded, headline), true);
  assert.equal(isChangeDistribution({ ...loaded, counts: [1,1,0,0,1,1,1,0,0,3] }, headline), false);
  assert.equal(isChangeDistribution({ ...loaded, bin_edges: [-25,-20,-15,-10,-4,0,5,10,15,20,25] }, headline), false);
  const study = structuredClone(studyArtifact);
  study.change_distribution = synthetic;
  assert.equal(isPackageSizeStudy(study), false);
});
