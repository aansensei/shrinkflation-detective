import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { LensShelf } from "@/components/lens/LensShelf";
import { BowlStory } from "@/components/story/BowlStory";
import { buildMockWallOfShame } from "@/mocks/sampleData";
import messages from "@/i18n/en.json";

export const metadata: Metadata = {
  title: messages["real.examples"],
  description: messages["real.sampleNotice"],
  alternates: buildLocaleAlternates("/examples", "en"),
};

export default function Examples() {
  const data = buildMockWallOfShame();
  return <div className="space-y-4">
    <p role="note" className="rounded-xl border border-[var(--hairline)] p-4 text-sm">{messages["real.sampleNotice"]}</p>
    <BowlStory />
    <LensShelf items={data.items} />
  </div>;
}
