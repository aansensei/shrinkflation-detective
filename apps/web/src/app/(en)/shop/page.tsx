import type { Metadata } from "next";
import { RealPriceWorkspace } from "@/components/RealPriceWorkspace";
import { buildLocaleAlternates } from "@/i18n/routes";

export const metadata: Metadata = {
  title: "Compare package prices per unit",
  description: "Compare two packages using their prices and declared net contents.",
  alternates: buildLocaleAlternates("/shop", "en"),
};

export default function ShoppingPage() {
  return <RealPriceWorkspace mode="compare" />;
}
