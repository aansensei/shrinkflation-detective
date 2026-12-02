import { DataStatePanel } from "@/components/DataStatePanel";
import { ProductInspectorView } from "@/components/ProductInspectorView";
import { getProductInspector } from "@/lib/apiClient";

interface ProductPageProps {
  params: Promise<{ id: string }>;
}

export default async function ProductInspectorPage({ params }: ProductPageProps) {
  const { id } = await params;
  const data = await getProductInspector(id);

  if (!data) {
    return (
      <DataStatePanel
        state="empty"
        title="Product not found"
        description={`No SKU matched identifier "${id}". Use Ctrl+K or return to the Wall of Shame to select an active product.`}
      />
    );
  }

  return <ProductInspectorView data={data} />;
}
