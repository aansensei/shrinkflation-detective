import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire, Module } from "node:module";
import { dirname, resolve } from "node:path";
import * as shopping from "../apps/web/src/lib/shopping.ts";
import * as basket from "../apps/web/src/lib/basket.ts";
import * as checkoutOptimizer from "../apps/web/src/lib/checkoutOptimizer.ts";

const web = createRequire(resolve("apps/web/package.json"));
const { transformSync } = web("next/dist/build/swc");
const { createElement } = web("react");
const { renderToStaticMarkup } = web("react-dom/server");

let activeLocale = "en";
const enMessages = JSON.parse(readFileSync(resolve("apps/web/src/i18n/en.json"), "utf8"));
const viMessages = JSON.parse(readFileSync(resolve("apps/web/src/i18n/vi.json"), "utf8"));

function t(locale, key, params = {}) {
  const dict = locale === "vi" ? viMessages : enMessages;
  let template = dict[key] ?? key;
  for (const [paramKey, value] of Object.entries(params)) {
    template = template.replaceAll(`{${paramKey}}`, String(value));
  }
  return template;
}

function compileComponent(relativePath, stubs) {
  const file = resolve(relativePath);
  const mod = new Module(file);
  mod.filename = file;
  mod.paths = Module._nodeModulePaths(dirname(file));
  mod.require = (id) => {
    if (Object.hasOwn(stubs, id)) return stubs[id];
    if (id.startsWith("@/")) return {};
    return web(id);
  };
  const compiled = transformSync(readFileSync(file, "utf8"), {
    filename: file,
    module: { type: "commonjs" },
    jsc: {
      parser: { syntax: "typescript", tsx: true },
      target: "es2020",
      transform: { react: { runtime: "automatic" } },
    },
  }).code;
  mod._compile(compiled, file);
  return mod.exports;
}

const i18nStub = () => ({
  locale: activeLocale,
  t: (key, params) => t(activeLocale, key, params),
  formatNumber: (n, options) => new Intl.NumberFormat(activeLocale === "vi" ? "vi-VN" : "en-US", options).format(n),
  formatDate: (iso) => iso,
});

const priceBookMod = compileComponent("apps/web/src/components/PersonalPriceBook.tsx", {
  "@/components/Icon": { Icon: () => null },
  "@/i18n/context": { useI18n: i18nStub },
  "@/lib/shopping": shopping,
});

const basketMod = compileComponent("apps/web/src/components/ConstantQuantityBasket.tsx", {
  "@/components/Icon": { Icon: () => null },
  "@/i18n/context": { useI18n: i18nStub },
  "@/lib/basket": basket,
  "@/lib/shopping": shopping,
});

const checkoutMod = compileComponent("apps/web/src/components/CheckoutPlanner.tsx", {
  "@/components/Icon": { Icon: () => null },
  "@/i18n/context": { useI18n: i18nStub },
  "@/lib/checkoutOptimizer": checkoutOptimizer,
  "@/lib/shopping": shopping,
});

const disclosureMod = compileComponent("apps/web/src/components/MobileDisclosure.tsx", {});

const workspaceMod = compileComponent("apps/web/src/components/RealPriceWorkspace.tsx", {
  "@/components/MobileDisclosure": disclosureMod,
  "@/components/CheckoutPlanner": checkoutMod,
  "@/components/ConstantQuantityBasket": basketMod,
  "@/components/PersonalPriceBook": priceBookMod,
  "@/i18n/context": { useI18n: i18nStub },
  "@/lib/basePath": { withBasePath: (p) => p },
  "@/lib/shopping": shopping,
});

test("EN and VI price book translations maintain key parity, diacritics, and AGENTS prose rules", () => {
  const enKeys = Object.keys(enMessages).filter((k) => k.startsWith("priceBook."));
  const viKeys = Object.keys(viMessages).filter((k) => k.startsWith("priceBook."));
  assert.deepEqual(enKeys, viKeys);
  assert.ok(enKeys.length >= 40);

  for (const [lang, dict] of [["en", enMessages], ["vi", viMessages]]) {
    for (const key of enKeys) {
      const value = dict[key];
      assert.equal(typeof value, "string", `${lang}:${key}`);
      assert.ok(value.trim().length > 0, `${lang}:${key}`);
      assert.equal(/[\u2013\u2014]/.test(value), false, `${lang}:${key} has em/en dash`);
      assert.equal(/\s-\s/.test(value), false, `${lang}:${key} has spaced hyphen punctuation`);
    }
  }
  assert.match(viMessages["priceBook.title"], /[\u00C0-\u1EF9]/);
  assert.match(viMessages["priceBook.localNoticeBody"], /[\u00C0-\u1EF9]/);
});

test("PersonalPriceBook and RealPriceWorkspace render local privacy, user-entered labels, and accessible fields in EN and VI", () => {
  for (const lang of ["en", "vi"]) {
    activeLocale = lang;
    const html = renderToStaticMarkup(createElement(workspaceMod.RealPriceWorkspace));

    assert.ok(html.includes('id="shop-compare"'));
    assert.ok(html.includes('id="price-book"'));
    assert.ok(html.includes('id="basket-analysis"'));
    assert.ok(html.includes('id="checkout-planner"'));
    assert.ok(html.includes('id="real-prices"'));
    assert.ok(html.includes('id="shop-source"'));

    const dict = lang === "en" ? enMessages : viMessages;
    assert.ok(html.includes(dict["priceBook.title"]));
    assert.ok(html.includes(dict["priceBook.userBadge"]));
    assert.ok(html.includes(dict["priceBook.localNoticeTitle"]));
    assert.ok(html.includes(dict["priceBook.localNoticeBody"]));
    assert.ok(html.includes(dict["priceBook.exportJson"]));
    assert.ok(html.includes(dict["priceBook.importJson"]));
    assert.ok(html.includes('id="price-book-history"'));
    assert.ok(html.includes(dict["priceBook.history.title"]));
    assert.ok(html.includes(dict["priceBook.history.provenance"]));

    for (const fieldId of [
      "pb-name",
      "pb-barcode",
      "pb-store",
      "pb-date",
      "pb-price",
      "pb-currency",
      "pb-quantity",
      "pb-unit",
      "pb-packs",
      "pb-filter",
    ]) {
      assert.ok(html.includes(`for="${fieldId}"`), `${lang} missing label for ${fieldId}`);
      assert.ok(html.includes(`id="${fieldId}"`), `${lang} missing input id ${fieldId}`);
    }
  }
});

test("SectionRail registers price-book and basket-analysis sections for /shop route", () => {
  const railSource = readFileSync(resolve("apps/web/src/components/SectionRail.tsx"), "utf8");
  assert.ok(railSource.includes('"/shop"'));
  assert.ok(railSource.includes('id: "price-book"'));
  assert.ok(railSource.includes('id: "basket-analysis"'));
  assert.ok(railSource.includes('"price-book": t("priceBook.title")'));
  assert.ok(railSource.includes('"basket-analysis": t("basket.title")'));
});
