import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire, Module } from "node:module";
import { dirname, resolve } from "node:path";
import { packageShape } from "../apps/web/src/lib/packageIllustration.ts";

const requireWeb = createRequire(resolve("apps/web/package.json"));
const { transformSync } = requireWeb("next/dist/build/swc");
const { createElement } = requireWeb("react");
const { renderToStaticMarkup } = requireWeb("react-dom/server");
const file = resolve("apps/web/src/components/lens/PackageSpecimenSvg.tsx");
const compiled = transformSync(readFileSync(file, "utf8"), {
  filename: file, module: { type: "commonjs" },
  jsc: { parser: { syntax: "typescript", tsx: true }, target: "es2020",
    transform: { react: { runtime: "automatic" } } },
}).code;
const component = new Module(file);
component.filename = file;
component.paths = Module._nodeModulePaths(dirname(file));
component._compile(compiled, file);
const { PackageSpecimenSvg } = component.exports;
const render = (props) => renderToStaticMarkup(createElement(PackageSpecimenSvg, {
  productId: "00123", brand: "Example", sizeLabel: "8.5 oz", shape: "pouch", ...props,
}));

test("real product names select distinct schematic silhouettes", () => {
  for (const [name, shape] of [
    ["OM Paprika gegr", "jar"], ["Tortilla Wraps", "pouch"], ["Protein+ Twarożek", "tub"],
    ["Müllermilch Protein Raspberry Taste", "bottle"], ["Chleb Proteinowy", "pouch"],
    ["Blauwe bessen", "tray"], ["Whole Oat Beverage", "carton"],
  ]) assert.equal(packageShape(name), shape);
});

test("unknown quantity reveals actual price finding without a fabricated shrink graphic", () => {
  const html = render({ weightDeltaPct: null, revealed: true, revealBadge: "Price +27%" });
  assert.ok(html.includes("Price +27%"));
  assert.ok(html.includes("8.5 oz"));
  assert.ok(!html.includes('fill="url(#coral-hatch-'));
  assert.ok(!html.includes('stroke-dasharray="4 3"'));
  assert.ok(!html.includes("<image"));
  const outside = render({ weightDeltaPct: null, revealed: false, revealBadge: "Price +27%" });
  assert.ok(!outside.includes("Price +27%"));
});

test("demo's verified numeric example retains its revealed loss hatch and size label", () => {
  const html = render({ weightDeltaPct: -15, revealed: true });
  assert.ok(html.includes('fill="url(#coral-hatch-'));
  assert.ok(html.includes("-15%"));
  assert.ok(html.includes("8.5 oz"));
  const outside = render({ weightDeltaPct: -15, revealed: false });
  assert.ok(!outside.includes('fill="url(#coral-hatch-'));
});

test("unchanged or larger packages do not receive a shrinkage hatch", () => {
  for (const weightDeltaPct of [0, 10]) {
    const html = render({ weightDeltaPct, revealed: true });
    assert.ok(!html.includes('fill="url(#coral-hatch-'));
    assert.ok(!html.includes('stroke-dasharray="4 3"'));
  }
});

test("loss badges remain inside the SVG viewport for wide and narrow packages", () => {
  for (const shape of ["pouch", "box", "jar", "tissue", "bottle", "tray", "tub", "carton"]) {
    const html = render({ shape, weightDeltaPct: -25, revealed: true });
    const badge = html.match(/transform="translate\((\d+) (\d+)\)"/);
    assert.ok(badge);
    assert.ok(Number(badge[1]) + 38 <= 160);
  }
});
