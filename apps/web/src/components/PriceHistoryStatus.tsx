"use client";

import { useEffect, useState } from "react";

type HistoryStatus = {
  status: "connected" | "unavailable" | "not_configured";
  catalog_products?: number | null;
  saved_observations?: number | null;
  scrape_days?: number | null;
  latest_scrape_date?: string | null;
  bronze_payloads?: number | null;
  message: string;
};

export function PriceHistoryStatus() {
  const [status, setStatus] = useState<HistoryStatus | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/history/status", { cache: "no-store", signal: controller.signal })
      .then((response) => response.json())
      .then((value: HistoryStatus) => setStatus(value))
      .catch(() => {
        if (!controller.signal.aborted) {
          setStatus({ status: "unavailable", message: "The saved price history could not be reached." });
        }
      });
    return () => controller.abort();
  }, []);

  if (!status) {
    return <p role="status" className="text-sm text-[var(--text-muted)]">Loading saved history...</p>;
  }
  if (status.status !== "connected") {
    return (
      <div className="panel p-5" role="status">
        <p className="text-sm font-medium">Price history is unavailable</p>
        <p className="mt-2 text-xs text-[var(--text-muted)]">{status.message}</p>
      </div>
    );
  }

  const metrics = [
    ["Catalog products", status.catalog_products],
    ["Saved price observations", status.saved_observations],
    ["Scrape days", status.scrape_days],
    ["Raw observation batches", status.bronze_payloads],
  ] as const;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {metrics.map(([label, value]) => (
          <div className="panel p-5" key={label}>
            <p className="text-xs text-[var(--text-muted)]">{label}</p>
            <p className="num mt-2 text-2xl text-[var(--accent)]">
              {value == null ? "Not initialized" : value.toLocaleString()}
            </p>
          </div>
        ))}
      </div>
      <p className="text-xs text-[var(--text-muted)]">
        Latest saved scrape: {status.latest_scrape_date ?? "Not available"}.
        {" "}These counts come from saved observations.
      </p>
    </div>
  );
}
