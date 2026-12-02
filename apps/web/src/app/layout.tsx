import type { Metadata, Viewport } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import { Header } from "@/components/Header";
import { SampleBanner } from "@/components/SampleBanner";
import { isSampleMode } from "@/lib/apiClient";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: "Shrinkflation Detective",
    template: "%s | Shrinkflation Detective",
  },
  description:
    "Real-Time Retail Price Integrity and Unit-Economics Engine powered by Conformalized Quantile LightGBM and TreeSHAP.",
  icons: {
    icon: [
      { url: "/brand/favicon-16x16.png", sizes: "16x16", type: "image/png" },
      { url: "/brand/favicon-32x32.png", sizes: "32x32", type: "image/png" },
      { url: "/brand/favicon-48x48.png", sizes: "48x48", type: "image/png" },
      { url: "/brand/favicon-96x96.png", sizes: "96x96", type: "image/png" },
      { url: "/brand/icon.svg", type: "image/svg+xml" },
    ],
    apple: [{ url: "/brand/apple-touch-icon.png", sizes: "180x180", type: "image/png" }],
    other: [
      { rel: "mask-icon", url: "/brand/safari-pinned-tab.svg", color: "#7FFFD4" },
    ],
  },
  manifest: "/site.webmanifest",
  openGraph: {
    title: "Shrinkflation Detective",
    description:
      "Real-Time Retail Price Integrity and Unit-Economics Engine.",
    images: [{ url: "/brand/og-image.png", width: 1200, height: 630, alt: "Shrinkflation Detective" }],
  },
  other: {
    "msapplication-config": "/browserconfig.xml",
    "msapplication-TileColor": "#070B0C",
  },
};

export const viewport: Viewport = {
  themeColor: "#070B0C",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${jetbrainsMono.variable}`}>
      <body className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
        <SampleBanner visible={isSampleMode()} />
        <Header />
        <main className="mx-auto max-w-7xl px-4 py-6">{children}</main>
      </body>
    </html>
  );
}
