import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { isSampleDesign } from "../apps/web/src/lib/packageSizeSampleDesign.ts";

test("sample design accepts only aggregate counts reconciling to the frozen totals", () => {
  const synthetic = { schema_version: 1, manifest_sha256: "a".repeat(64),
    population_size: 719, sample_size: 60, strata: [
      { label: "2021_or_earlier|other_cat|reduction", population: 300, sample: 20 },
      { label: "2022_2023|top5_cat|enlargement", population: 419, sample: 40 },
    ] };
  const path = resolve(mkdtempSync(resolve(tmpdir(), "synthetic-sample-design-")), "design.json");
  writeFileSync(path, JSON.stringify(synthetic));
  const loaded = JSON.parse(readFileSync(path, "utf8"));
  assert.equal(isSampleDesign(loaded), true);
  for (const patch of [{ manifest_sha256: "invalid" }, { sample_size: 59 },
    { strata: [{ ...loaded.strata[0], event_id: "fictional" }, loaded.strata[1]] },
    { strata: [{ ...loaded.strata[0], sample: 19 }, loaded.strata[1]] },
    { strata: [loaded.strata[0], { ...loaded.strata[1], label: loaded.strata[0].label }] }]) {
    assert.equal(isSampleDesign({ ...loaded, ...patch }), false);
  }
});
