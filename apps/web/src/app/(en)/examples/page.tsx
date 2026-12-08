import type { Metadata } from "next";
import { BowlStory } from "@/components/story/BowlStory";
import { RealDetectiveShelf } from "@/components/lens/RealDetectiveShelf";
import { buildLocaleAlternates } from "@/i18n/routes";
import messages from "@/i18n/en.json";

export const metadata: Metadata = {
  title: messages["real.examples"],
  description: messages["detective.intro"],
  alternates: buildLocaleAlternates("/examples", "en"),
};

export default function Examples() {
  return (
    <div className="space-y-8">
      <BowlStory variant="examples" />
      <RealDetectiveShelf />
    </div>
  );
}
