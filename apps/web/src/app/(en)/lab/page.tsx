import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { RealPriceHistory } from "@/components/RealPriceHistory";
import messages from "@/i18n/en.json";

export const metadata: Metadata = {
  title: messages["real.title.readiness"],
  description: messages["real.readinessPageIntro"],
  alternates: buildLocaleAlternates("/lab", "en"),
};

export default function LabPage() {
  return <RealPriceHistory view="readiness" />;
}
