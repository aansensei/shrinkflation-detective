import { metadata, viewport, SiteLayout } from "@/components/SiteLayout";

export { metadata, viewport };

export default function EnglishLayout({ children }: { children: React.ReactNode }) {
  return <SiteLayout locale="en">{children}</SiteLayout>;
}
