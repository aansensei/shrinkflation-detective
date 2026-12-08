import type { Metadata } from "next";
import { MethodStudyView } from "@/components/MethodStudyView";
import { buildLocaleAlternates } from "@/i18n/routes";
import messages from "@/i18n/vi.json";

export const metadata: Metadata = {
  title: messages["study.meta.methodTitle"],
  description: messages["study.meta.methodDescription"],
  alternates: buildLocaleAlternates("/method", "vi"),
};

export default function VietnameseMethodPage() {
  return <MethodStudyView />;
}
