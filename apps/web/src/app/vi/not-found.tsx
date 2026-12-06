import Link from "next/link";
import { Icon } from "@/components/Icon";

export default function VietnameseNotFound() {
  return <div className="mx-auto max-w-xl space-y-5 py-12">
    <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">Lỗi 404</p>
    <h1 className="font-serif text-3xl font-semibold">Không tìm thấy hồ sơ</h1>
    <p className="text-sm leading-6 text-[var(--muted)]">Không tìm thấy trang hoặc mã sản phẩm này. Bạn có thể trở về câu chuyện hoặc xem biến động giá đã ghi nhận.</p>
    <div className="flex flex-wrap gap-3">
      <Link href="/vi" className="btn-flat btn-accent"><Icon name="arrowLeft" size={16} />Về câu chuyện</Link>
      <Link href="/vi/wall" className="btn-flat">Biến động giá</Link>
    </div>
  </div>;
}
