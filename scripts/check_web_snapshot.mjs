import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { isHistoryCatalog } from "../apps/web/src/lib/priceHistory.ts";
import { isRealCatalog } from "../apps/web/src/lib/shopping.ts";

const path = process.argv[2] ?? "apps/web/public/data/open-prices.json";
const comparePath = process.argv[3];
const raw = readFileSync(path);
const digest = createHash("sha256").update(raw).digest("hex");
const catalog = JSON.parse(raw.toString("utf8"));

if (!isRealCatalog(catalog) || !isHistoryCatalog(catalog) ||
    catalog.observations.length === 0 || catalog.history.series.length === 0) {
  throw new Error("The exported real snapshot does not satisfy the frontend contracts");
}

if (comparePath) {
  const otherRaw = readFileSync(comparePath);
  const otherDigest = createHash("sha256").update(otherRaw).digest("hex");
  if (Buffer.compare(raw, otherRaw) !== 0) {
    throw new Error(
      `Snapshot byte mismatch between ${path} (${digest}) and ${comparePath} (${otherDigest})`
    );
  }
}

const matchNote = comparePath ? ` and byte-matched ${comparePath}` : "";
console.log(
  `Frontend accepts ${catalog.observations.length} real observations and ${catalog.history.series.length} comparable histories (sha256: ${digest})${matchNote}.`
);
