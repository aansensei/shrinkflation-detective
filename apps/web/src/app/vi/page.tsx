import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { PackageSizeStudySections } from "@/components/PackageSizeStudySections";
import { BowlStory } from "@/components/story/BowlStory";
import messages from "@/i18n/vi.json";

export const metadata: Metadata = {
  title: messages["study.meta.homeTitle"],
  description: messages["study.meta.homeDescription"],
  alternates: buildLocaleAlternates("/", "vi"),
};

export default function Page() {
  return (
    <div className="space-y-6">
      <BowlStory variant="home" />
      <PackageSizeStudySections />
    </div>
  );
}
