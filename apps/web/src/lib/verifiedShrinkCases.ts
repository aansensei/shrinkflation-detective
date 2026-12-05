import type { PackageShape } from "./packageIllustration";

export interface VerifiedShrinkCase {
  id: string;
  name: string;
  brand: string;
  country: "UK" | "US";
  shape: PackageShape;
  illustration: "chips" | "tea" | "spread" | "biscuits" | "wipes" | "detergent";
  oldQuantity: number;
  newQuantity: number;
  unit: "g" | "ml" | "oz" | "count";
  source: { name: string; url: string; locator: string; published: string };
  prices: { old: number; next: number; currency: "GBP"; store: string };
}

const which = {
  name: "Which?", published: "2024-01-20",
  url: "https://www.which.co.uk/news/article/honey-they-shrunk-the-groceries-which-reveals-more-victims-of-shrinkflation-and-skimpflation-azOV07Q5FC5r",
  locator: "Which groceries have shrunk?",
};

// Reviewed historical reports. These are not current offers or Open Prices records.
const which2019 = {
  name: "Which?", published: "2019-02-23",
  url: "https://www.which.co.uk/news/article/shrinking-products-are-we-paying-more-for-less-a0Px52J4CFU1",
  locator: "Which products have shrunk?",
};
const iplc = {
  name: "IPLC Research Report 2024", published: "2024-05",
  url: "https://www.iplc-europe.com/wp-content/uploads/2024/05/INLINE-4030-IPLC-Research-Report-2024-web.pdf#page=26",
  locator: "Pages 26 and 27, UK table. 2021 compared with 2024",
};

export const VERIFIED_SHRINK_CASES: readonly VerifiedShrinkCase[] = [
  { id: "doritos-2019", name: "Doritos", brand: "Doritos", country: "UK",
    illustration: "chips", shape: "pouch", oldQuantity: 200, newQuantity: 180, unit: "g", source: which2019,
    prices: { old: 1, next: 1, currency: "GBP", store: "Asda" } },
  { id: "pgtips-2024", name: "PG Tips Tasty Decaf Pyramid", brand: "PG Tips", country: "UK",
    illustration: "tea", shape: "box", oldQuantity: 180, newQuantity: 140, unit: "count", source: which,
    prices: { old: 4, next: 5.09, currency: "GBP", store: "Ocado" } },
  { id: "sunpat-2024", name: "Sun Pat Peanut Butter", brand: "Sun Pat", country: "UK",
    illustration: "spread", shape: "jar", oldQuantity: 400, newQuantity: 300, unit: "g", source: iplc,
    prices: { old: 2.50, next: 2.20, currency: "GBP", store: "Tesco" } },
  { id: "mcvities-2019", name: "McVitie's Digestives", brand: "McVitie's", country: "UK",
    illustration: "biscuits", shape: "pouch", oldQuantity: 500, newQuantity: 400, unit: "g", source: which2019,
    prices: { old: 1.10, next: 1, currency: "GBP", store: "Tesco" } },
  { id: "morrisons-2024", name: "Morrisons Baby Wipes", brand: "Morrisons", country: "UK",
    illustration: "wipes", shape: "tissue", oldQuantity: 64, newQuantity: 60, unit: "count", source: iplc,
    prices: { old: 0.50, next: 0.65, currency: "GBP", store: "Morrisons" } },
  { id: "ecover-2019", name: "Ecover Washing-up Liquid", brand: "Ecover", country: "UK",
    illustration: "detergent", shape: "bottle", oldQuantity: 1000, newQuantity: 950, unit: "ml", source: which2019,
    prices: { old: 2.40, next: 2.50, currency: "GBP", store: "" } },
];

export function shrinkFinding(entry: VerifiedShrinkCase) {
  if (!(Number.isFinite(entry.oldQuantity) && Number.isFinite(entry.newQuantity)
    && entry.oldQuantity > 0 && entry.newQuantity > 0 && entry.newQuantity < entry.oldQuantity)) {
    throw new Error("A reviewed shrink case requires a positive decrease in the same unit");
  }
  if (!entry.prices || ![entry.prices.old, entry.prices.next].every(value => Number.isFinite(value) && value > 0)) {
    throw new Error("Reported prices must be finite and positive");
  }
  return {
    priceChangePct: (entry.prices.next / entry.prices.old - 1) * 100,
    quantityChangePct: (entry.newQuantity / entry.oldQuantity - 1) * 100,
    unitPriceChangePct: ((entry.prices.next / entry.newQuantity) / (entry.prices.old / entry.oldQuantity) - 1) * 100,
  };
}

export function caseUnitPrices(entry: VerifiedShrinkCase) {
  shrinkFinding(entry);
  const basis = entry.unit === "g" || entry.unit === "ml" ? 100 : 1;
  return { old: entry.prices.old / entry.oldQuantity * basis,
    next: entry.prices.next / entry.newQuantity * basis, basis };
}
