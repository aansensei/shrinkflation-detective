import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { OverviewPage } from "@/components/OverviewPage";
import messages from "@/i18n/en.json";

export const metadata: Metadata = {
  title: messages["overview.meta.title"],
  description: messages["overview.meta.description"],
  alternates: buildLocaleAlternates("/", "en"),
};

export default function Page() {
  return <OverviewPage />;
}
