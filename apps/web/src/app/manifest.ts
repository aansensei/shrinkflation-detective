import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Shrinkflation Detective",
    short_name: "Shrinkflation",
    description: "Real-Time Retail Price Integrity and Unit-Economics Engine.",
    start_url: "/",
    display: "standalone",
    background_color: "#070B0C",
    theme_color: "#070B0C",
    icons: [
      {
        src: "/brand/icon-192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/brand/icon-512.png",
        sizes: "512x512",
        type: "image/png",
      },
      {
        src: "/brand/icon-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
