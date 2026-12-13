import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { RealPriceHistory } from "@/components/RealPriceHistory";
import messages from "@/i18n/en.json";

export const metadata: Metadata = {
  title: messages["real.title.readiness"],
  description: messages["real.readinessPageIntro"],
  alternates: buildLocaleAlternates("/macro-health", "en"),
};

export default function Page() {
  return <RealPriceHistory view="readiness" />;
}
