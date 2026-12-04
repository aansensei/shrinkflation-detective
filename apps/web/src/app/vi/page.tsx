import type { Metadata } from "next";
import { LensShelf } from "@/components/lens/LensShelf";
import { BowlStory } from "@/components/story/BowlStory";
import { buildLocaleAlternates } from "@/i18n/routes";
import { getWallOfShame } from "@/lib/apiClient";
import { ShoppingEntry } from "@/components/ShoppingEntry";

export const metadata: Metadata = {
  title: "Câu chuyện và kệ hàng",
  description: "Một đĩa mì xào giòn tăng giá 27% trong khi tôm mực ít đi.",
  alternates: buildLocaleAlternates("/", "vi"),
};

export default async function VietnameseHome() {
  const data = await getWallOfShame();
  return <div className="space-y-4"><ShoppingEntry /><BowlStory /><LensShelf items={data.items} /></div>;
}
