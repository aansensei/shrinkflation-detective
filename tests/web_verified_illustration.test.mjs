import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire, Module } from "node:module";
import { dirname, resolve } from "node:path";
import { VERIFIED_SHRINK_CASES, shrinkFinding } from "../apps/web/src/lib/verifiedShrinkCases.ts";

const web = createRequire(resolve("apps/web/package.json"));
const { transformSync } = web("next/dist/build/swc");
const { createElement } = web("react");
const { renderToStaticMarkup } = web("react-dom/server");
const file = resolve("apps/web/src/components/lens/VerifiedPackageIllustration.tsx");
const component = new Module(file);
component.filename = file;
component.paths = Module._nodeModulePaths(dirname(file));
let activeLocale = "en";
component.require = (id) => {
  if (id === "@/lib/verifiedShrinkCases") return { shrinkFinding };
  if (id === "@/i18n/context") {
    return {
      useI18n: () => ({
        locale: activeLocale,
        formatNumber: (n, options) => new Intl.NumberFormat(activeLocale === "vi" ? "vi-VN" : "en-GB", options).format(n),
      }),
    };
  }
  return web(id);
};
component._compile(transformSync(readFileSync(file, "utf8"), {
  filename: file, module: { type: "commonjs" },
  jsc: { parser: { syntax: "typescript", tsx: true }, target: "es2020",
    transform: { react: { runtime: "automatic" } } },
}).code, file);
const render = (entry, revealed) => renderToStaticMarkup(createElement(
  component.exports.VerifiedPackageIllustration, { entry, revealed }));

test("six reviewed products have six distinct drawings without external images", () => {
  for (const lang of ["en", "vi"]) {
    activeLocale = lang;
    const signatures = new Set();
    for (const entry of VERIFIED_SHRINK_CASES) {
      const html = render(entry, false);
      const paths = [...html.matchAll(/ d="([^"]+)"/g)].map(m => m[1]).join("|");
      signatures.add(paths);
      assert.ok(html.includes(entry.brand.toUpperCase().replaceAll("'", "&#x27;")));
      const unitLabel = entry.unit === "count" ? (lang === "vi" ? "đơn vị" : "items") : entry.unit;
      assert.ok(html.includes(`${entry.oldQuantity} ${unitLabel}`));
      assert.ok(!html.includes("<image"));
      assert.ok(!html.includes('fill="url(#loss-'));
    }
    assert.equal(signatures.size, 6);
  }
});

test("each loupe illustration reveals the sourced smaller quantity and matching loss", () => {
  for (const lang of ["en", "vi"]) {
    activeLocale = lang;
    for (const entry of VERIFIED_SHRINK_CASES) {
      const html = render(entry, true);
      const unitLabel = entry.unit === "count" ? (lang === "vi" ? "đơn vị" : "items") : entry.unit;
      assert.ok(html.includes(`${entry.newQuantity} ${unitLabel}`));
      const expectedPct = new Intl.NumberFormat(lang === "vi" ? "vi-VN" : "en-GB", {
        maximumFractionDigits: 2,
      }).format(shrinkFinding(entry).quantityChangePct);
      assert.ok(html.includes(`${expectedPct}%`), `${lang}:${entry.id} missing ${expectedPct}%`);
      assert.ok(html.includes('fill="url(#loss-'));
      assert.ok(!html.includes("NaN"));
    }
  }
});

test("loss strip touches each resized product envelope and keeps its base anchored", () => {
  for (const entry of VERIFIED_SHRINK_CASES) {
    const html = render(entry, true);
    const strip = html.match(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="url\(#loss-/);
    const transform = html.match(/transform="translate\(0 ([\d.]+)\) scale\(1 ([\d.]+)\) translate\(0 -[\d.]+\)"/);
    assert.ok(strip && transform, entry.id);
    const [, , top, , cut] = strip.map(Number);
    const [, base, scale] = transform.map(Number);
    const reducedTop = base + (top - base) * scale;
    assert.ok(Math.abs(reducedTop - (top + cut)) < 1e-8, `${entry.id}: detached loss strip`);
    assert.ok(Math.abs((base - top) * (1 - scale) / (base - top)
      + shrinkFinding(entry).quantityChangePct / 100) < 1e-8);
    if (entry.illustration === "biscuits" || entry.illustration === "wipes") {
      assert.ok(top >= 40, `${entry.id}: strip must track the low packet, not the tall bottle frame`);
    }
  }
});
