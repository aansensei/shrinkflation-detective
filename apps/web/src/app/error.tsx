"use client";

import { DataStatePanel } from "@/components/DataStatePanel";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <DataStatePanel
      state="error"
      title="Unable to render view"
      description={error.message || "An unexpected client or API error occurred."}
      onRetry={reset}
    />
  );
}
