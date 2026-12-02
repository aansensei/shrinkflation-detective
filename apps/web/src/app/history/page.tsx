import { PriceHistoryStatus } from "@/components/PriceHistoryStatus";

export default function HistoryPage() {
  return (
    <section className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Collected price history</h1>
        <p className="mt-2 text-sm text-[var(--text-muted)]">
          Saved catalog and price observations from the collection database.
        </p>
      </div>
      <PriceHistoryStatus />
    </section>
  );
}
