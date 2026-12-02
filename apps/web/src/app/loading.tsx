import { DataStatePanel } from "@/components/DataStatePanel";

export default function Loading() {
  return (
    <DataStatePanel
      state="loading"
      title="Loading Shrinkflation Detective"
      description="Preparing unit-price snapshots, conformal intervals, and macro series."
    />
  );
}
