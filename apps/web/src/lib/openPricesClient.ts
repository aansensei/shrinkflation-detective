import { withBasePath } from "./basePath.ts";
import { isHistoryCatalog, type HistoryCatalog } from "./priceHistory.ts";
import { isRealCatalog, type RealCatalog } from "./shopping.ts";

let cachedUrl: string | null = null;
let cachedPayloadPromise: Promise<unknown> | null = null;

/**
 * Fetches `/data/open-prices.json` once per URL in memory across client-side
 * navigations. Clears failed promises so subsequent retries can recover.
 */
export function loadOpenPricesSnapshotJson(): Promise<unknown> {
  const url = withBasePath("/data/open-prices.json");
  if (cachedPayloadPromise && cachedUrl === url) {
    return cachedPayloadPromise;
  }
  cachedUrl = url;
  const pending = fetch(url)
    .then((response) => {
      if (!response.ok) {
        throw new Error("Open Prices snapshot unavailable");
      }
      return response.json() as Promise<unknown>;
    })
    .catch((error: unknown) => {
      if (cachedPayloadPromise === pending) {
        cachedPayloadPromise = null;
      }
      throw error;
    });
  cachedPayloadPromise = pending;
  return pending;
}

export async function loadValidatedRealCatalog(): Promise<RealCatalog> {
  const payload = await loadOpenPricesSnapshotJson();
  if (!isRealCatalog(payload)) {
    throw new Error("Invalid real catalog snapshot");
  }
  return payload;
}

export async function loadValidatedHistoryCatalog(): Promise<HistoryCatalog> {
  const payload = await loadOpenPricesSnapshotJson();
  if (!isHistoryCatalog(payload)) {
    throw new Error("Invalid price history snapshot");
  }
  return payload;
}
