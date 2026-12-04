import type { Metadata } from "next";
import { RealPriceWorkspace } from "@/components/RealPriceWorkspace";
import { buildLocaleAlternates } from "@/i18n/routes";

export const metadata: Metadata = {
  title: "Real prices and package comparison",
  description: "Browse dated Open Prices observations and compare actual package offers per unit.",
  alternates: buildLocaleAlternates("/shop", "en"),
};

export default function ShoppingPage() {
  return <RealPriceWorkspace />;
}
