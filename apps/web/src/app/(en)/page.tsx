import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { LensShelf } from "@/components/lens/LensShelf";
import { BowlStory } from "@/components/story/BowlStory";
import { getWallOfShame } from "@/lib/apiClient";
import { ShoppingEntry } from "@/components/ShoppingEntry";

export const metadata: Metadata = {
  alternates: buildLocaleAlternates("/", "en"),
  title: "Story and Specimen Shelf",
  description:
    "Same craving, 27% more money, less in the bowl. Inspect unchanged-looking grocery packages with a draggable jeweller's loupe.",
};

export default async function HomePage() {
  const data = await getWallOfShame();

  return (
    <div className="space-y-4">
      <ShoppingEntry />
      <BowlStory />
      <LensShelf items={data.items} />
    </div>
  );
}
