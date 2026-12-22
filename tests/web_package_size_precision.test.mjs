import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { isCombinedPrecision } from "../apps/web/src/lib/packageSizePrecision.ts";

const read = (path) => JSON.parse(readFileSync(path, "utf8"));
const published = () => read("apps/web/public/data/package-size-precision-combined.json");
const study = read("apps/web/public/data/package-size-study.json");
const valid = (artifact) => isCombinedPrecision(
  artifact, study.provenance.zip_sha256, study.provenance.verification_sample_size,
  study.headline.total_reductions + study.headline.total_enlargements,
);

test("published combined precision validates against the study", () => {
  assert.ok(valid(published()));
});

test("combined precision is rejected when a wave or a manifest does not match", () => {
  for (const damage of [
    (a) => { a.waves.second.records_opened = a.waves.second.sample_size + 1; },
    (a) => { a.waves.first.unsure = -1; },
    (a) => { a.waves.second.regrade_changed = a.waves.second.regraded + 1; },
    (a) => { a.sample_size = a.waves.first.sample_size; },
    (a) => { a.wave2_manifest_sha256 = a.wave1_manifest_sha256; },
    (a) => { delete a.waves; },
  ]) {
    const artifact = published();
    damage(artifact);
    assert.equal(valid(artifact), false);
  }
});

test("the wave sentence has every placeholder in both languages", () => {
  for (const locale of ["en", "vi"]) {
    const text = read(`apps/web/src/i18n/${locale}.json`)["study.precision.waves"];
    for (const name of ["firstUnsure", "firstSize", "secondUnsure", "secondSize", "opened", "regraded"]) {
      assert.ok(text.includes(`{${name}}`), `${locale} ${name}`);
    }
  }
});
