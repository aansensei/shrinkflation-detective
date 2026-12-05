import { readFileSync } from "node:fs";
import { isHistoryCatalog } from "../apps/web/src/lib/priceHistory.ts";
import { isRealCatalog } from "../apps/web/src/lib/shopping.ts";

const path = process.argv[2] ?? "apps/web/public/data/open-prices.json";
const catalog = JSON.parse(readFileSync(path, "utf8"));
if (!isRealCatalog(catalog) || !isHistoryCatalog(catalog) ||
    catalog.observations.length === 0 || catalog.history.series.length === 0) {
  throw new Error("The exported real snapshot does not satisfy the frontend contracts");
}
console.log(`Frontend accepts ${catalog.observations.length} real observations and ${catalog.history.series.length} comparable histories.`);
