import type { MetadataRoute } from "next";
import { withBasePath } from "@/lib/basePath";

export const dynamic = "force-static";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Shrinkflation Detective",
    short_name: "Shrinkflation",
    description:
      "Calibrated unit price forensics for everyday groceries, comparing shelf prices against package weight changes.",
    start_url: withBasePath("/"),
    display: "standalone",
    background_color: "#F7FCFA",
    theme_color: "#F7FCFA",
    icons: [
      {
        src: withBasePath("/brand/icon-192.png"),
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: withBasePath("/brand/icon-512.png"),
        sizes: "512x512",
        type: "image/png",
      },
      {
        src: withBasePath("/brand/icon-maskable-512.png"),
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
