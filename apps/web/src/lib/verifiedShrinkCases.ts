import type { PackageShape } from "./packageIllustration";

export interface VerifiedShrinkCase {
  id: string;
  name: string;
  brand: string;
  country: "UK" | "US";
  shape: PackageShape;
  oldQuantity: number;
  newQuantity: number;
  unit: "g" | "ml" | "oz" | "count";
  source: { name: string; url: string; locator: string; published: string };
  prices: { old: number; next: number; currency: "GBP"; store: string } | null;
}

const which = {
  name: "Which?", published: "2024-01-20",
  url: "https://www.which.co.uk/news/article/honey-they-shrunk-the-groceries-which-reveals-more-victims-of-shrinkflation-and-skimpflation-azOV07Q5FC5r",
  locator: "Which groceries have shrunk?",
};

// Reviewed historical reports. These are not current offers or Open Prices records.
export const VERIFIED_SHRINK_CASES: readonly VerifiedShrinkCase[] = [
  { id: "doritos-2021", name: "Doritos Nacho Cheese", brand: "Doritos", country: "US",
    shape: "pouch", oldQuantity: 9.75, newQuantity: 9.25, unit: "oz", prices: null,
    source: { name: "Lila Alloula, Yale Economics senior essay", published: "2025",
      locator: "Abstract and Figure 3; downsizing studied in 2021",
      url: "https://economics.yale.edu/sites/default/files/2025-05/LILA%20ALLOU_%20Shrinkflation%20in%20the%20Snack%20Aisle_%20Evidence%20from%20Doritos%E2%80%99%202021%20Downsizing.pdf#page=11" } },
  { id: "pgtips-2024", name: "PG Tips Tasty Decaf Pyramid", brand: "PG Tips", country: "UK",
    shape: "box", oldQuantity: 180, newQuantity: 140, unit: "count", source: which,
    prices: { old: 4, next: 5.09, currency: "GBP", store: "Ocado" } },
  { id: "bisto-2024", name: "Bisto Best Chicken Gravy", brand: "Bisto", country: "UK",
    shape: "jar", oldQuantity: 250, newQuantity: 230, unit: "g", source: which, prices: null },
  { id: "colgate-2024", name: "Colgate Triple Action", brand: "Colgate", country: "UK",
    shape: "box", oldQuantity: 100, newQuantity: 75, unit: "ml", source: which, prices: null },
  { id: "andrex-2024", name: "Andrex Classic Clean Washlets", brand: "Andrex", country: "UK",
    shape: "tissue", oldQuantity: 40, newQuantity: 36, unit: "count", source: which, prices: null },
  { id: "listerine-2024", name: "Listerine Fresh Burst", brand: "Listerine", country: "UK",
    shape: "bottle", oldQuantity: 600, newQuantity: 500, unit: "ml", source: which, prices: null },
];

export function shrinkFinding(entry: VerifiedShrinkCase) {
  if (!(Number.isFinite(entry.oldQuantity) && Number.isFinite(entry.newQuantity)
    && entry.oldQuantity > 0 && entry.newQuantity > 0 && entry.newQuantity < entry.oldQuantity)) {
    throw new Error("A reviewed shrink case requires a positive decrease in the same unit");
  }
  if (entry.prices && ![entry.prices.old, entry.prices.next].every(value => Number.isFinite(value) && value > 0)) {
    throw new Error("Reported prices must be finite and positive");
  }
  return {
    quantityChangePct: (entry.newQuantity / entry.oldQuantity - 1) * 100,
    unitPriceChangePct: entry.prices
      ? ((entry.prices.next / entry.newQuantity) / (entry.prices.old / entry.oldQuantity) - 1) * 100
      : null,
  };
}
