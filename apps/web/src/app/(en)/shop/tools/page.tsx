import type { Metadata } from "next";
import { RealPriceWorkspace } from "@/components/RealPriceWorkspace";
import { buildLocaleAlternates } from "@/i18n/routes";
import messages from "@/i18n/en.json";

export const metadata: Metadata = {
  title: messages["shop.toolsTitle"],
  description: messages["shop.toolsIntro"],
  alternates: buildLocaleAlternates("/shop/tools", "en"),
};

export default function ShoppingToolsPage() {
  return <RealPriceWorkspace mode="tools" />;
}
