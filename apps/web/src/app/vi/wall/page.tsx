import type { Metadata } from "next";
import Link from "next/link";
import { Icon } from "@/components/Icon";
import { WallOfShameTable } from "@/components/WallOfShameTable";
import { buildLocaleAlternates } from "@/i18n/routes";
import { getWallOfShame } from "@/lib/apiClient";

export const metadata: Metadata = {
  title: "Bảng giá",
  description: "So sánh các sản phẩm mẫu theo lượng hàng giảm và mức tăng giá theo đơn vị.",
  alternates: buildLocaleAlternates("/wall", "vi"),
};

export default async function VietnameseWall() {
  const data = await getWallOfShame();
  const top = data.items.reduce<(typeof data.items)[number] | null>(
    (best, item) => !best || item.unit_price_inflation_pct > best.unit_price_inflation_pct ? item : best,
    null,
  );
  return (
    <div id="wall" className="space-y-4 sm:space-y-8">
      <header className="space-y-3 border-b border-[var(--hairline)] pb-3 sm:pb-6">
        <nav aria-label="Đường dẫn trang" className="flex items-center gap-2 text-xs text-[var(--muted)]">
          <Link href="/vi" className="inline-flex min-h-[44px] items-center text-[var(--aqua-deep)]">Chuyện</Link>
          <span aria-hidden="true">/</span><span aria-current="page">Bảng giá</span>
        </nav>
        <h1 className="font-serif text-[26px] font-semibold leading-[32px] sm:text-[32px] sm:leading-[38px]">
          Sản phẩm nào tăng giá theo đơn vị nhiều nhất?
        </h1>
      </header>
      <WallOfShameTable initialData={data} />
      <section id="top-case" className="panel-tint flex flex-wrap items-center justify-between gap-4 p-5">
        <p className="text-sm">{top ? <><strong>{top.name}</strong> đứng đầu bảng với mức tăng {top.unit_price_inflation_pct.toFixed(2)}% theo đơn vị.</> : "Mở hồ sơ để xem thay đổi kích cỡ."}</p>
        <div className="flex flex-wrap gap-2">
          {top ? <Link href={`/vi/products/${top.id}`} className="btn-flat btn-accent">Xem hồ sơ <Icon name="arrowRight" size={16} /></Link> : null}
          <Link href="/vi/play" className="btn-flat">Thử tìm gói thu nhỏ</Link>
        </div>
      </section>
    </div>
  );
}
