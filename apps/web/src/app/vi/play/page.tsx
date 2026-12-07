import type { Metadata } from "next";
import Link from "next/link";
import { SpotTheShrink } from "@/components/play/SpotTheShrink";
import { ThermalReceipt } from "@/components/play/ThermalReceipt";
import { buildLocaleAlternates } from "@/i18n/routes";

export const metadata: Metadata = {
  title: "Đố vui và hóa đơn cả năm",
  description: "Tập nhận ra định lượng giảm qua hồ sơ có nguồn, rồi thử giỏ hàng hư cấu trong 52 tuần.",
  alternates: buildLocaleAlternates("/play", "vi"),
};

export default function VietnamesePlay() {
  return <div className="space-y-8">
    <header id="quiz" className="border-b border-[var(--hairline)] pb-6">
      <p className="text-xs font-medium text-[var(--aqua-deep)]">Góc tương tác. Game: ca có nguồn. Hóa đơn cả năm: ví dụ hư cấu.</p>
      <h1 className="font-serif mt-3 max-w-[26ch] text-[24px] font-semibold leading-[32px] sm:text-3xl">Bạn có nhận ra gói nào nhỏ đi và chi phí tăng bao nhiêu mỗi năm?</h1>
    </header>
    <SpotTheShrink /><ThermalReceipt />
    <nav className="flex flex-wrap gap-3" aria-label="Xem tiếp">
      <Link href="/vi/about" className="btn-flat">Xem phương pháp</Link>
      <Link href="/vi/wall" className="btn-flat btn-accent">Mở biến động giá đã ghi nhận</Link>
    </nav>
  </div>;
}
