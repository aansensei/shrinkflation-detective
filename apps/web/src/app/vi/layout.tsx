import type { Metadata } from "next";
import { SiteLayout, viewport, metadata as sharedMetadata } from "@/components/SiteLayout";
import { withBasePath } from "@/lib/basePath";

export { viewport };

export const metadata: Metadata = {
  ...sharedMetadata,
  title: { default: "Shrinkflation Detective", template: "%s | Shrinkflation Detective" },
  description: "Theo dõi giá thực phẩm, quy cách đóng gói và giá theo đơn vị.",
  openGraph: {
    title: "Shrinkflation Detective",
    description: "Soi kỹ giá theo đơn vị và lượng hàng đã bớt đi trong mỗi gói.",
    locale: "vi_VN",
    images: [{ url: withBasePath("/brand/og-image-vi.png"), width: 1200, height: 630 }],
  },
};

export default function VietnameseLayout({ children }: { children: React.ReactNode }) {
  return <SiteLayout locale="vi">{children}</SiteLayout>;
}
