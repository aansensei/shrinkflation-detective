import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { RealPriceHistory } from "@/components/RealPriceHistory";
import { BowlStory } from "@/components/story/BowlStory";
import messages from "@/i18n/vi.json";

export const metadata: Metadata = {
  title: messages["real.title.overview"],
  description: messages["real.intro"],
  alternates: buildLocaleAlternates("/", "vi"),
};

export default function Page() {
  return <div className="space-y-8"><BowlStory /><RealPriceHistory view="overview" /></div>;
}
