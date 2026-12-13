import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { OverviewPage } from "@/components/OverviewPage";
import messages from "@/i18n/vi.json";

export const metadata: Metadata = {
  title: {
    absolute: `${messages["overview.meta.title"]} | Shrinkflation Detective`,
  },
  description: messages["overview.meta.description"],
  alternates: buildLocaleAlternates("/", "vi"),
};

export default function Page() {
  return <OverviewPage />;
}
