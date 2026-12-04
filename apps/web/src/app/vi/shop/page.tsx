import type { Metadata } from "next";
import { RealPriceWorkspace } from "@/components/RealPriceWorkspace";
import { buildLocaleAlternates } from "@/i18n/routes";

export const metadata: Metadata = {
  title: "Giá thật và so sánh gói hàng",
  description: "Tra cứu giá đã ghi nhận và so sánh các gói hàng theo cùng đơn vị.",
  alternates: buildLocaleAlternates("/shop", "vi"),
};

export default function VietnameseShoppingPage() {
  return <RealPriceWorkspace />;
}
