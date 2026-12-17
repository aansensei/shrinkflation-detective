import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { isForecastDistribution } from "../apps/web/src/lib/forecastDistribution.ts";

test("distribution validates synthetic bins, snapshot alignment and aggregate-only contract", () => {
  const asOf = "2026-01-01T00:00:00Z";
  const bins = (edges, counts) => edges.map(([min_days, max_days], index) => ({ min_days, max_days, count: counts[index] }));
  const fixture = {
    schema_version: 1, as_of: asOf, computed_at: asOf, state_sha256: "a".repeat(64),
    required_run_days: 45, series: 3, unambiguous_series_dates: 5,
    conflicting_series_dates: 1, snapshot_availability_days: 1,
    gap_pairs: 3, observed_max_run_days: 3, median_gap_days: 1,
    longest_run_bins: bins([[0,0],[1,1],[2,2],[3,3],[4,4],[5,5],[6,null]], [1,1,0,1,0,0,0]),
    gap_bins: bins([[1,1],[2,7],[8,14],[15,30],[31,60],[61,90],[91,365],[366,null]], [2,0,1,0,0,0,0,0]),
  };
  const catalog = { generated_at: asOf, readiness: { series: 3, unambiguous_series_dates: 5,
    conflicting_series_dates: 1, snapshot_availability_days: 1 } };
  const path = resolve(mkdtempSync(resolve(tmpdir(), "synthetic-distribution-")), "distribution.json");
  writeFileSync(path, JSON.stringify(fixture));
  const loaded = JSON.parse(readFileSync(path, "utf8"));
  assert.ok(isForecastDistribution(loaded, catalog));
  for (const update of [
    { state_sha256: "invalid" }, { required_run_days: 14 }, { series: 4 },
    { gap_pairs: 4 }, { as_of: "2025-01-01T00:00:00Z" }, { observed_max_run_days: 6 },
    { median_gap_days: 80 }, { rows: [] }, { longest_run_bins: [] },
    { gap_bins: [{...loaded.gap_bins[0], count: 99}, ...loaded.gap_bins.slice(1)] },
  ]) assert.equal(isForecastDistribution({...loaded, ...update}, catalog), false);
});

