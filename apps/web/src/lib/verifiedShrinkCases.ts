import type { PackageShape } from "./packageIllustration";
import {
  loadCanonicalQuantityEvidence,
  type EvaluatedQuantityEvidenceCase,
  type ReportedPeriod,
  type RetailerScope,
  type ReviewStatus,
} from "./quantityEvidence.ts";

export interface VerifiedShrinkCase {
  id: string;
  name: string;
  brand: string;
  country: string;
  shape: PackageShape;
  illustration: "chips" | "tea" | "spread" | "biscuits" | "wipes" | "detergent";
  oldQuantity: number;
  newQuantity: number;
  unit: "g" | "ml" | "oz" | "count" | "sheet" | "roll";
  source: { name: string; url: string; locator: string; published: string };
  prices: { old: number; next: number; currency: string; store: string };
  evidence?: {
    beforeRawLabel: string;
    afterRawLabel: string;
    beforePacks: number;
    afterPacks: number;
    beforePeriod: ReportedPeriod;
    afterPeriod: ReportedPeriod;
    publishedPeriod: ReportedPeriod;
    reviewStatus: ReviewStatus;
    reviewedOn: string;
    retailerScope: RetailerScope;
    exactJoinStatus: "eligible" | "blocked";
    exactJoinReasons: string[];
  };
}

export function toVerifiedShrinkCase(entry: EvaluatedQuantityEvidenceCase): VerifiedShrinkCase {
  if (entry.eligibility.historicalComparison.status !== "ready") {
    throw new Error(`Featured shelf case ${entry.id} is not ready for historical comparison`);
  }
  if (!entry.presentation) {
    throw new Error(`Featured shelf case ${entry.id} is missing illustration metadata`);
  }
  if (entry.before.price === null || entry.after.price === null) {
    throw new Error(`Featured shelf case ${entry.id} requires both before and after prices`);
  }
  const sharedUnit = entry.before.unit === entry.after.unit &&
    ["g", "ml", "oz", "count", "ct", "sheet", "roll"].includes(entry.before.unit);
  const unit = sharedUnit
    ? (entry.before.unit === "ct" ? "count" : entry.before.unit) as VerifiedShrinkCase["unit"]
    : (entry.before.dimension === "ct" ? "count" : entry.before.dimension) as VerifiedShrinkCase["unit"];
  const oldQuantity = sharedUnit ? entry.before.quantity * entry.before.packs : entry.before.totalNormalized!;
  const newQuantity = sharedUnit ? entry.after.quantity * entry.after.packs : entry.after.totalNormalized!;
  return {
    id: entry.id,
    name: entry.product.name,
    brand: entry.product.brand,
    country: entry.product.market,
    shape: entry.presentation.shape,
    illustration: entry.presentation.illustration,
    oldQuantity,
    newQuantity,
    unit,
    source: {
      name: entry.source.publisher,
      url: entry.source.url,
      locator: entry.source.locator,
      published: entry.source.published.value ?? "",
    },
    prices: {
      old: entry.before.price,
      next: entry.after.price,
      currency: entry.before.currency!,
      store: entry.product.retailer ?? "",
    },
    evidence: {
      beforeRawLabel: entry.before.rawQuantityLabel,
      afterRawLabel: entry.after.rawQuantityLabel,
      beforePacks: entry.before.packs,
      afterPacks: entry.after.packs,
      beforePeriod: entry.before.observedPeriod,
      afterPeriod: entry.after.observedPeriod,
      publishedPeriod: entry.source.published,
      reviewStatus: entry.review.status,
      reviewedOn: entry.review.reviewedOn,
      retailerScope: entry.product.retailerScope,
      exactJoinStatus: entry.eligibility.exactObservationJoin.status,
      exactJoinReasons: entry.eligibility.exactObservationJoin.reasons,
    },
  };
}

// Derived directly from the single canonical quantity_evidence.v1.json registry.
export const VERIFIED_SHRINK_CASES: readonly VerifiedShrinkCase[] =
  loadCanonicalQuantityEvidence().cases.filter(entry => entry.presentation &&
    entry.review.status !== "structural_only" &&
    entry.eligibility.historicalComparison.status === "ready" &&
    entry.after.totalNormalized! < entry.before.totalNormalized!
  ).map(toVerifiedShrinkCase);

export function shrinkFinding(entry: VerifiedShrinkCase) {
  if (
    !(
      Number.isFinite(entry.oldQuantity) &&
      Number.isFinite(entry.newQuantity) &&
      entry.oldQuantity > 0 &&
      entry.newQuantity > 0 &&
      entry.newQuantity < entry.oldQuantity
    )
  ) {
    throw new Error("A reviewed shrink case requires a positive decrease in the same unit");
  }
  if (
    !entry.prices ||
    ![entry.prices.old, entry.prices.next].every((value) => Number.isFinite(value) && value > 0)
  ) {
    throw new Error("Reported prices must be finite and positive");
  }
  return {
    priceChangePct: (entry.prices.next / entry.prices.old - 1) * 100,
    quantityChangePct: (entry.newQuantity / entry.oldQuantity - 1) * 100,
    unitPriceChangePct:
      ((entry.prices.next / entry.newQuantity) / (entry.prices.old / entry.oldQuantity) - 1) * 100,
  };
}

export function caseUnitPrices(entry: VerifiedShrinkCase) {
  shrinkFinding(entry);
  const basis = entry.unit === "g" || entry.unit === "ml" ? 100 : 1;
  return {
    old: (entry.prices.old / entry.oldQuantity) * basis,
    next: (entry.prices.next / entry.newQuantity) * basis,
    basis,
  };
}
