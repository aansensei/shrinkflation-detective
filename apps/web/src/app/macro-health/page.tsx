import type { Metadata } from "next";
import { MacroHealthView } from "@/components/MacroHealthView";
import { getMacroHealth } from "@/lib/apiClient";

export const metadata: Metadata = {
  title: "Macro Health and Calibration",
  description:
    "Compares unit-adjusted shelf inflation against Food at Home CPI and Finished Goods PPI alongside Conformalized Quantile Regression coverage and drift checks.",
};

export default async function MacroHealthPage() {
  const data = await getMacroHealth();
  return <MacroHealthView data={data} />;
}
