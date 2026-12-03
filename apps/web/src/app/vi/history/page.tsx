import type { Metadata } from "next";
import Link from "next/link";
import { PriceHistoryStatus } from "@/components/PriceHistoryStatus";
import { buildLocaleAlternates } from "@/i18n/routes";

export const metadata: Metadata = {
  title: "Lịch sử giá",
  description: "Thông tin về giá đã lưu và thời gian thu thập gần nhất.",
  alternates: buildLocaleAlternates("/history", "vi"),
};

export default function VietnameseHistory() {
  return <div className="space-y-6">
    <header className="border-b border-[var(--hairline)] pb-6">
      <nav aria-label="Đường dẫn trang" className="flex items-center gap-2 text-xs">
        <Link href="/vi" className="inline-flex min-h-[44px] items-center text-[var(--aqua-deep)]">Chuyện</Link>
        <span aria-hidden="true">/</span><span>Lịch sử giá</span>
      </nav>
      <h1 className="font-serif mt-3 text-2xl font-semibold sm:text-3xl">Dữ liệu thu thập đã lưu được những gì?</h1>
      <p className="mt-3 max-w-[68ch] text-sm leading-6 text-[var(--muted)]">Khi kết nối với dịch vụ dữ liệu, trang này hiển thị số sản phẩm, giá ghi nhận, ngày thu thập và các lô dữ liệu gốc.</p>
    </header>
    <PriceHistoryStatus />
    <nav className="flex flex-wrap gap-3" aria-label="Xem tiếp">
      <Link href="/vi/about" className="btn-flat btn-accent">Xem phương pháp</Link>
      <Link href="/vi/macro-health" className="btn-flat">Xem dữ liệu vĩ mô</Link>
    </nav>
  </div>;
}
