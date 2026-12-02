import { WallOfShameTable } from "@/components/WallOfShameTable";
import { getWallOfShame } from "@/lib/apiClient";

export default async function HomePage() {
  const data = await getWallOfShame();
  return <WallOfShameTable initialData={data} />;
}
