import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { legacyStudyDestination } from "../apps/web/src/lib/overviewNavigation.ts";

test("only published study anchors move from Overview to Findings", () => {
  for (const hash of ["#headline-sizes", "#size-categories", "#case-browser", "#shop-cta"]) {
    assert.equal(legacyStudyDestination(hash), `/findings${hash}`);
  }
  for (const hash of ["", "#story", "#shelf", "#project-overview", "#unknown"]) {
    assert.equal(legacyStudyDestination(hash), null);
  }
});

test("both home routes retain the same story and loupe composition", () => {
  const overview = readFileSync("apps/web/src/components/OverviewPage.tsx", "utf8");
  assert.ok(overview.indexOf("<BowlStory") < overview.indexOf("<StudyHomeSummary"));
  assert.ok(overview.indexOf("<StudyHomeSummary") < overview.indexOf("<RealDetectiveShelf"));
  assert.ok(overview.indexOf("<BowlStory") < overview.indexOf("<RealDetectiveShelf"));
  const rail = readFileSync("apps/web/src/components/SectionRail.tsx", "utf8");
  // The rail highlights by position, so its order follows the page.
  assert.ok(rail.indexOf('{ id: "story"') < rail.indexOf('{ id: "study-headline"'));
  assert.ok(overview.includes('<BowlStory variant="examples" />'));
  assert.ok(overview.includes('"/method#barcode-experiment"'));
  assert.ok(!overview.includes("PackageSizeStudySections"));
  for (const locale of ["(en)", "vi"]) {
    const page = readFileSync(`apps/web/src/app/${locale}/page.tsx`, "utf8");
    assert.ok(page.includes("<OverviewPage />"));
    assert.ok(page.includes('messages["overview.meta.title"]'));
    const findings = readFileSync(`apps/web/src/app/${locale}/findings/page.tsx`, "utf8");
    assert.ok(findings.includes("<StudyFindingsPage />"));
  }
});

test("overview copy has language parity and states the implementation limits plainly", () => {
  const en = JSON.parse(readFileSync("apps/web/src/i18n/en.json", "utf8"));
  const vi = JSON.parse(readFileSync("apps/web/src/i18n/vi.json", "utf8"));
  const keys = Object.keys(en).filter((key) => key.startsWith("overview."));
  assert.ok(keys.length >= 20);
  for (const key of keys) {
    for (const dict of [en, vi]) {
      assert.equal(typeof dict[key], "string");
      assert.ok(dict[key].trim());
      assert.ok(!/[\u2013\u2014]|\s-\s|30 seconds|30 giây|đọc nhanh|recruiter|at a glance/i.test(dict[key]));
    }
  }
  assert.match(en["overview.status"], /experimental.*forecasting.*not ready/);
  assert.match(vi["overview.status"], /thử nghiệm.*dự báo.*chưa/);
});
