import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire, Module } from "node:module";
import { resolve } from "node:path";
import * as data from "../apps/web/src/lib/verifiedShrinkCases.ts";

const web = createRequire(resolve("apps/web/package.json"));
const { transformSync } = web("next/dist/build/swc");
const { createElement } = web("react");
const { renderToStaticMarkup } = web("react-dom/server");
let locale = "en";
const file = resolve("apps/web/src/components/lens/RealDetectiveShelf.tsx");
const component = new Module(file);
component.require = id => {
  if (id === "@/lib/verifiedShrinkCases") return data;
  if (id === "@/components/lens/VerifiedPackageIllustration") return { VerifiedPackageIllustration: () => null };
  if (id === "@/i18n/context") return { useI18n: () => ({
    locale, t: key => key,
    formatNumber: (n, options) => new Intl.NumberFormat(locale, options).format(n),
  }) };
  if (id.startsWith("@/")) return {};
  return web(id);
};
component._compile(transformSync(readFileSync(file, "utf8"), {
  filename: file, module: { type: "commonjs" },
  jsc: { parser: { syntax: "typescript", tsx: true }, target: "es2020",
    transform: { react: { runtime: "automatic" } } },
}).code, file);

test("each EN and VI card renders shelf price, quantity and normalized unit price on both sides of the loupe", () => {
  for (const language of ["en", "vi"]) {
    locale = language;
    for (const entry of data.VERIFIED_SHRINK_CASES) {
      for (const revealed of [false, true]) {
        const html = renderToStaticMarkup(createElement(component.exports.ProductFace, { entry, revealed }));
        const prices = data.caseUnitPrices(entry);
        const currency = (n, decimals) => new Intl.NumberFormat(language === "vi" ? "vi-VN" : "en-GB", {
          style: "currency", currency: "GBP", minimumFractionDigits: decimals, maximumFractionDigits: decimals,
        }).format(n);
        assert.ok(html.includes(currency(revealed ? entry.prices.next : entry.prices.old, 2)), entry.id);
        assert.ok(html.includes(currency(revealed ? prices.next : prices.old, 4)), entry.id);
        const quantity = revealed ? entry.newQuantity : entry.oldQuantity;
        const unit = entry.unit === "count" ? (language === "vi" ? "đơn vị" : "items") : entry.unit;
        assert.ok(html.includes(`>${quantity} ${unit}<`), entry.id);
      }
    }
  }
});
