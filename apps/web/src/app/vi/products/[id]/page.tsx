import type { Metadata } from "next";
import Link from "next/link";
import { DataStatePanel } from "@/components/DataStatePanel";
import { ProductInspectorView } from "@/components/ProductInspectorView";
import { buildLocaleAlternates } from "@/i18n/routes";
import { getProductInspector, getValidatedForecast } from "@/lib/apiClient";
import { FICTIONAL_PRODUCTS, getAllProductIds } from "@/mocks/sampleData";

type Props = { params: Promise<{ id: string }> };
export function generateStaticParams() { return getAllProductIds().map((id) => ({ id })); }
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const item = FICTIONAL_PRODUCTS.find((product) => product.id === id);
  return { title: item ? `Hồ sơ ${item.name}` : "Hồ sơ sản phẩm", alternates: buildLocaleAlternates(`/products/${id}`, "vi") };
}
export default async function VietnameseCase({ params }: Props) {
  const { id } = await params;
  const [data, response] = await Promise.all([getProductInspector(id), getValidatedForecast(id)]);
  const forecast = response.status === "ready" ? response.forecast : null;
  if (!data && !forecast) return <div className="space-y-4">
    <DataStatePanel state="empty" title="Không tìm thấy hồ sơ" description={`Không có sản phẩm mang mã ${id}.`} />
    <Link href="/vi/wall" className="btn-flat">Về biến động giá</Link>
  </div>;
  const validated = forecast ? <section className="panel space-y-3 p-4">
    <h2 className="font-serif text-lg">{forecast.is_sample ? "Dự báo mẫu" : "Dự báo đã được kiểm định"}</h2>
    <p className="text-xs text-[var(--muted)]">{forecast.product_id}. {forecast.target_at.slice(0, 10)} UTC. {forecast.currency} trên {forecast.base_unit}.</p>
    <dl className="grid grid-cols-3 gap-2 text-xs">
      {([["Mốc dưới", forecast.interval.p10], ["Trung vị", forecast.interval.p50], ["Mốc trên", forecast.interval.p90]] as const).map(([label, value]) => <div key={label}><dt>{label}</dt><dd className="num">{new Intl.NumberFormat("vi-VN", {maximumSignificantDigits:5}).format(value)}</dd></div>)}
    </dl>
  </section> : <p role="status" className="panel p-3 text-xs text-[var(--muted)]">Chưa có dự báo đã được kiểm định cho sản phẩm này.</p>;
  return data ? <ProductInspectorView key={id} data={data} validated={validated} /> : validated;
}
