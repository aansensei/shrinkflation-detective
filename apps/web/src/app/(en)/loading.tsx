import { DataStatePanel } from "@/components/DataStatePanel";

export default function Loading() {
  return (
    <DataStatePanel
      state="loading"
      title="Calibrating specimen view"
      description="Loading unit price snapshots, conformal intervals, and macro series."
    />
  );
}
