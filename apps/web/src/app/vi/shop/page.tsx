import type { Metadata } from "next";
import { RealPriceWorkspace } from "@/components/RealPriceWorkspace";
import { buildLocaleAlternates } from "@/i18n/routes";

export const metadata: Metadata = {
  title: "So sánh giá theo đơn vị",
  description: "So sánh hai gói hàng bằng giá bán và hàm lượng tịnh khai báo.",
  alternates: buildLocaleAlternates("/shop", "vi"),
};

export default function VietnameseShoppingPage() {
  return <RealPriceWorkspace mode="compare" />;
}
