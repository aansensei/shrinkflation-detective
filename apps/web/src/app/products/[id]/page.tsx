import { Suspense } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { DataStatePanel } from "@/components/DataStatePanel";
import { Icon } from "@/components/Icon";
import { ProductInspectorView } from "@/components/ProductInspectorView";
import { getProductInspector, getValidatedForecast } from "@/lib/apiClient";
import { FICTIONAL_PRODUCTS, getAllProductIds } from "@/mocks/sampleData";

interface ProductPageProps {
  params: Promise<{ id: string }>;
}

export function generateStaticParams(): Array<{ id: string }> {
  return getAllProductIds().map((id) => ({ id }));
}

export async function generateMetadata({ params }: ProductPageProps): Promise<Metadata> {
  const { id } = await params;
  const match = FICTIONAL_PRODUCTS.find((item) => item.id === id);
  return {
    title: match ? `${match.name} Case File` : "Case File",
  };
}

export default async function ProductInspectorPage({ params }: ProductPageProps) {
  const { id } = await params;
  const [data, response] = await Promise.all([
    getProductInspector(id),
    getValidatedForecast(id),
  ]);
  const forecast = response.status === "ready" ? response.forecast : null;

  if (!data && !forecast) {
    return (
      <div className="space-y-4">
        <DataStatePanel
          state="empty"
          title="Case file not found"
          description={`No SKU matched identifier "${id}". Press Ctrl+K to open a case or return to the Wall of Shame.`}
        />
        <Link href="/wall" className="btn-flat">
          <Icon name="arrowLeft" size={16} />
          <span>Return to Wall of Shame</span>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {data && (
        <Suspense
          fallback={
            <DataStatePanel
              state="loading"
              title="Loading forensic dossier"
              description="Preparing tape measure timeline, conformal forecast band, and TreeSHAP attribution."
            />
          }
        >
          <ProductInspectorView data={data} />
        </Suspense>
      )}
      {forecast ? (
        <section className="panel min-w-0 space-y-3 p-4" aria-labelledby="forecast-title">
          <h2 id="forecast-title" className="font-serif text-lg text-[var(--ink)]">
            {forecast.is_sample ? "Sample forecast" : "Validated forecast"}
          </h2>
          <p className="wrap-break-word text-xs text-[var(--muted)]">
            {forecast.product_id}. {forecast.target_at.slice(0, 10)} UTC. {forecast.currency} per {forecast.base_unit}.
          </p>
          <dl className="grid grid-cols-3 gap-2 text-xs">
            {([
              ["Lower bound", forecast.interval.p10],
              ["Median", forecast.interval.p50],
              ["Upper bound", forecast.interval.p90],
            ] as const).map(([label, price]) => (
              <div key={label} className="min-w-0">
                <dt className="text-[var(--muted)]">{label}</dt>
                <dd className="num wrap-break-word">{price.toPrecision(5)}</dd>
              </div>
            ))}
          </dl>
        </section>
      ) : (
        <p role="status" className="panel p-3 text-xs text-[var(--muted)]">
          No validated forecast is available for this product.
        </p>
      )}
    </div>
  );
}
