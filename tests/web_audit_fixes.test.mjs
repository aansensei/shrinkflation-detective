import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";

test("home, macro-health, and SiteLayout metadata stay complete across EN and VI", () => {
  for (const locale of ["(en)", "vi"]) {
    const home = readFileSync(`apps/web/src/app/${locale}/page.tsx`, "utf8");
    assert.match(home, /messages\["overview\.meta\.title"\]/);
    assert.match(home, /Shrinkflation Detective/);

    const macro = readFileSync(`apps/web/src/app/${locale}/macro-health/page.tsx`, "utf8");
    assert.match(macro, /messages\["real\.readinessPageIntro"\]/);
    assert.doesNotMatch(macro, /messages\["real\.intro"\]/);
  }

  const layout = readFileSync("apps/web/src/components/SiteLayout.tsx", "utf8");
  assert.match(layout, /locale:\s*"en_US"/);
  assert.ok(layout.indexOf("<Header />") < layout.indexOf("<SampleBanner"));

  const enAbout = readFileSync("apps/web/src/app/(en)/about/page.tsx", "utf8");
  assert.doesNotMatch(enAbout, /exported by hand/i);
  assert.match(enAbout, /top 5,000/);
});

test("navigation surfaces history, macro-health, and clean footer status pills", () => {
  const palette = readFileSync("apps/web/src/components/CommandPalette.tsx", "utf8");
  assert.match(palette, /href:\s*"\/history"/);
  assert.match(palette, /href:\s*"\/macro-health"/);

  const footer = readFileSync("apps/web/src/components/Footer.tsx", "utf8");
  assert.match(footer, /href:\s*"\/history"/);
  assert.match(footer, /href:\s*"\/macro-health"/);
  assert.doesNotMatch(footer, /" \/wall"/);
  assert.match(footer, /"shop\.footerPill"/);
  assert.match(footer, /"\/findings"/);
});

test("shopper tools localize date ranges, warn on stale checkout inputs, and meet touch sizing", () => {
  const en = JSON.parse(readFileSync("apps/web/src/i18n/en.json", "utf8"));
  const vi = JSON.parse(readFileSync("apps/web/src/i18n/vi.json", "utf8"));
  for (const key of [
    "priceBook.field.identityHint",
    "basket.fixedQuantityNote",
    "basket.dateRange",
    "basket.pairGapDays",
  ]) {
    for (const dict of [en, vi]) {
      assert.equal(typeof dict[key], "string");
      assert.ok(dict[key].trim().length > 0);
      assert.ok(!/[\u2013\u2014]|\s-\s/.test(dict[key]));
    }
  }

  const basket = readFileSync("apps/web/src/components/ConstantQuantityBasket.tsx", "utf8");
  assert.match(basket, /t\("basket\.dateRange"/);
  assert.match(basket, /t\("basket\.pairGapDays"/);
  assert.match(basket, /t\("basket\.fixedQuantityNote"/);
  assert.doesNotMatch(basket, /formatDate\(.*\)\s*\}\s*to\s*\{/);

  const checkout = readFileSync("apps/web/src/components/CheckoutPlanner.tsx", "utf8");
  assert.match(checkout, /checkout\.staleInputsNotice/);
  assert.match(checkout, /if\s*\(demands\.length === 0 && result !== null\)/);

  const studySections = readFileSync("apps/web/src/components/PackageSizeStudySections.tsx", "utf8");
  assert.doesNotMatch(studySections, /min-h-\[34px\]/);

  const css = readFileSync("apps/web/src/app/globals.css", "utf8");
  assert.match(css, /\.phone-navigation[\s\S]*minmax\(44px,\s*1fr\)/);
  assert.match(css, /html\.sheet-open \.back-to-top/);
});

test("author portrait asset stays lightweight and Open Prices uses shared cached loader", async () => {
  const avatarBytes = statSync("apps/web/public/author-avatar.jpg").size;
  assert.ok(avatarBytes < 150_000, `Expected author-avatar.jpg < 150 KB, got ${avatarBytes}`);

  const workspace = readFileSync("apps/web/src/components/RealPriceWorkspace.tsx", "utf8");
  const history = readFileSync("apps/web/src/components/RealPriceHistory.tsx", "utf8");
  assert.match(workspace, /loadValidatedRealCatalog/);
  assert.match(history, /loadValidatedHistoryCatalog/);

  let calls = 0;
  const originalFetch = globalThis.fetch;
  try {
    const clientMod = await import("../apps/web/src/lib/openPricesClient.ts");
    globalThis.fetch = async () => {
      calls += 1;
      return {
        ok: true,
        text: async () => JSON.stringify({ cached: true }),
      };
    };
    const [a, b] = await Promise.all([
      clientMod.loadOpenPricesSnapshotJson(),
      clientMod.loadOpenPricesSnapshotJson(),
    ]);
    assert.deepEqual(a, { cached: true });
    assert.deepEqual(b, { cached: true });
    assert.equal(calls, 1);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("release polish keeps author links in one mobile row, result before method, visible focus, and reduced-motion guards", () => {
  const author = readFileSync("apps/web/src/components/AuthorDossier.tsx", "utf8");
  assert.match(author, /className="author-links"/);

  const css = readFileSync("apps/web/src/app/globals.css", "utf8");
  assert.match(css, /\.author-links\s*\{[\s\S]*grid-template-columns:\s*repeat\(4,\s*minmax\(0,\s*1fr\)\)/);
  assert.doesNotMatch(css, /\.btn-flat:focus-visible[\s\S]*outline:\s*none/);
  assert.match(css, /\.btn-flat:focus-visible,[\s\S]*outline:\s*2px solid var\(--aqua-deep\)/);
  assert.match(css, /h1,[\s\S]*text-wrap:\s*balance/);
  assert.match(css, /prefers-reduced-motion:\s*reduce[\s\S]*\.basket-quantity-bar-animate/);

  const basket = readFileSync("apps/web/src/components/ConstantQuantityBasket.tsx", "utf8");
  const resultIdx = basket.indexOf("basket.resultTakeaway");
  const visualIdx = basket.indexOf('data-basket-shrink-visual="true"');
  const methodIdx = basket.indexOf("basket.methodHeading");
  assert.ok(resultIdx > 0 && visualIdx > 0 && methodIdx > 0);
  assert.ok(resultIdx < methodIdx && visualIdx < methodIdx);

  const blindStudy = readFileSync("apps/web/src/components/matching/BlindReviewStudy.tsx", "utf8");
  assert.match(blindStudy, /id="blind-next-locked-hint"/);
  assert.match(blindStudy, /id="blind-decision-required-hint"/);
  assert.match(blindStudy, /className="blind-progress-fill/);

  const studySections = readFileSync("apps/web/src/components/PackageSizeStudySections.tsx", "utf8");
  assert.match(studySections, /useScrollReveal\(chartRevealRef,\s*"\[data-chart-reveal\]"\)/);
  assert.match(studySections, /yearly-chart-bar/);
});

test("sample banner stays off findings/real pages and ML claims stay bounded in EN and VI", () => {
  const banner = readFileSync("apps/web/src/components/SampleBanner.tsx", "utf8");
  assert.match(banner, /pathname === "\/play" \|\| pathname\.startsWith\("\/products\/"\)/);
  assert.doesNotMatch(banner, /\[".*"\]\.includes\(pathname\)/);

  const glossary = readFileSync("apps/web/src/components/GlossaryTerm.tsx", "utf8");
  const enAbout = readFileSync("apps/web/src/app/(en)/about/page.tsx", "utf8");
  const en = JSON.parse(readFileSync("apps/web/src/i18n/en.json", "utf8"));
  const vi = JSON.parse(readFileSync("apps/web/src/i18n/vi.json", "utf8"));

  assert.doesNotMatch(glossary, /guarantee finite sample coverage/i);
  assert.match(glossary, /exchangeability/i);
  assert.match(glossary, /changing time series/i);
  assert.match(glossary, /does not establish causal effects/i);

  assert.doesNotMatch(enAbout, /Price Integrity Anomaly/i);
  assert.doesNotMatch(enAbout, /calibrated unit price lens/i);
  assert.match(enAbout, /exchangeability/i);
  assert.match(enAbout, /does not establish causal effects/i);

  for (const key of ["glossary.CQR", "about.method.cqr.body"]) {
    assert.match(en[key], /exchangeability/i);
    assert.match(en[key], /changing time series/i);
    assert.match(vi[key], /hoán đổi được/i);
    assert.match(vi[key], /chuỗi thời gian/i);
  }
  for (const key of ["glossary.TreeSHAP", "about.method.treeshap.body", "scale.lead"]) {
    assert.match(en[key], /does not establish causal effects/i);
    assert.match(vi[key], /không xác lập quan hệ nhân quả/i);
  }
  assert.doesNotMatch(en["glossary.CQR"], /guarantee finite sample coverage/i);
  assert.doesNotMatch(en["glossary.P90"], /Price Integrity Anomaly/i);
  assert.doesNotMatch(enAbout, /the package size actually sold on each date/i);
  assert.doesNotMatch(en["about.method.scd2.body"], /the package size actually sold on each date/i);
  for (const key of [
    "about.method.status.builtNotRun",
    "about.method.status.noGo",
    "about.method.scd2.body",
    "about.method.cqr.body",
    "about.method.treeshap.body",
    "about.method.sfi.body",
  ]) {
    assert.equal(typeof en[key], "string");
    assert.equal(typeof vi[key], "string");
    assert.ok(!/[\u2013\u2014]|\s-\s/.test(en[key]), `EN dash rule: ${key}`);
    assert.ok(!/[\u2013\u2014]|\s-\s/.test(vi[key]), `VI dash rule: ${key}`);
  }
});
