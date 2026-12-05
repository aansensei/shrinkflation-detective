import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { RealPriceHistory } from "@/components/RealPriceHistory";
import messages from "@/i18n/en.json";

export const metadata: Metadata = {
  title: messages["real.title.history"],
  description: messages["real.intro"],
  alternates: buildLocaleAlternates("/history", "en"),
};

export default function Page() {
  return <RealPriceHistory view="history" />;
}
