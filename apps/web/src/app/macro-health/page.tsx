import { MacroHealthView } from "@/components/MacroHealthView";
import { getMacroHealth } from "@/lib/apiClient";

export default async function MacroHealthPage() {
  const data = await getMacroHealth();
  return <MacroHealthView data={data} />;
}
