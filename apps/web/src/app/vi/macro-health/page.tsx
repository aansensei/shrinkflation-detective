import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { RealPriceHistory } from "@/components/RealPriceHistory";
import messages from "@/i18n/vi.json";

export const metadata: Metadata = {
  title: messages["real.title.readiness"],
  description: messages["real.readinessPageIntro"],
  alternates: buildLocaleAlternates("/macro-health", "vi"),
};

export default function Page() {
  return <RealPriceHistory view="readiness" />;
}
