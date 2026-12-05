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
component.require = (id) => id === "@/lib/verifiedShrinkCases" ? { shrinkFinding } : web(id);
component._compile(transformSync(readFileSync(file, "utf8"), {
  filename: file, module: { type: "commonjs" },
  jsc: { parser: { syntax: "typescript", tsx: true }, target: "es2020",
    transform: { react: { runtime: "automatic" } } },
}).code, file);
const render = (entry, revealed) => renderToStaticMarkup(createElement(
  component.exports.VerifiedPackageIllustration, { entry, revealed }));

test("six reviewed products have six distinct drawings without external images", () => {
  const signatures = new Set();
  for (const entry of VERIFIED_SHRINK_CASES) {
    const html = render(entry, false);
    const paths = [...html.matchAll(/ d="([^"]+)"/g)].map(m => m[1]).join("|");
    signatures.add(paths);
    assert.ok(html.includes(entry.brand.toUpperCase().replaceAll("'", "&#x27;")));
    assert.ok(html.includes(`${entry.oldQuantity} ${entry.unit}`));
    assert.ok(!html.includes("<image"));
    assert.ok(!html.includes('fill="url(#loss-'));
  }
  assert.equal(signatures.size, 6);
});

test("each loupe illustration reveals the sourced smaller quantity and matching loss", () => {
  for (const entry of VERIFIED_SHRINK_CASES) {
    const html = render(entry, true);
    assert.ok(html.includes(`${entry.newQuantity} ${entry.unit}`));
    assert.ok(html.includes(`${shrinkFinding(entry).quantityChangePct.toFixed(1)}%`));
    assert.ok(html.includes('fill="url(#loss-'));
    assert.ok(!html.includes("NaN"));
  }
});
