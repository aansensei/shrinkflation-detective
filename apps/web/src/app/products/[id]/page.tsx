import { Suspense } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { DataStatePanel } from "@/components/DataStatePanel";
import { Icon } from "@/components/Icon";
import { ProductInspectorView } from "@/components/ProductInspectorView";
import { getProductInspector } from "@/lib/apiClient";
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
  const data = await getProductInspector(id);

  if (!data) {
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
  );
}
