import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { isBarcodePairCheck } from "../apps/web/src/lib/barcodePairCheck.ts";

const published = () => JSON.parse(readFileSync("apps/web/public/data/barcode-pair-check.json", "utf8"));

test("published barcode pair check carries bounded owner review counts", () => {
  const check = published();
  assert.ok(isBarcodePairCheck(check));
  assert.ok(check.labelled);
  check.labelled.methods.jaccard.same = check.labelled.top_k + 1;
  assert.equal(isBarcodePairCheck(check), false);
});

test("the review sentence has every placeholder in both languages", () => {
  for (const locale of ["en", "vi"]) {
    const text = JSON.parse(readFileSync(`apps/web/src/i18n/${locale}.json`, "utf8"))["methodStudy.pairCheck.labelled"];
    for (const name of ["total", "k", "jaccard", "tfidf", "svd", "random", "randomSame", "randomUnsure"]) {
      assert.ok(text.includes(`{${name}}`), `${locale} ${name}`);
    }
  }
});
