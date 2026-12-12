import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { StudyFindingsPage } from "@/components/StudyFindingsPage";
import messages from "@/i18n/en.json";

export const metadata: Metadata = {
  title: messages["study.meta.homeTitle"],
  description: messages["study.meta.homeDescription"],
  alternates: buildLocaleAlternates("/findings", "en"),
};

export default function Page() {
  return <StudyFindingsPage />;
}
