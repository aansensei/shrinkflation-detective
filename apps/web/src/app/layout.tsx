import type { Metadata, Viewport } from "next";
import { Fraunces, Inter, JetBrains_Mono } from "next/font/google";
import { Footer } from "@/components/Footer";
import { Header } from "@/components/Header";
import { SectionRail } from "@/components/SectionRail";
import { SampleBanner } from "@/components/SampleBanner";
import { withBasePath } from "@/lib/basePath";
import "./globals.css";

const fraunces = Fraunces({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-serif",
  display: "swap",
});

const inter = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-mono",
  display: "swap",
});

const isGithubPages = process.env.GITHUB_PAGES === "true";
const siteUrl =
  process.env.NEXT_PUBLIC_SITE_URL ||
  (isGithubPages ? "https://aansensei.github.io" : "https://aansensei.dev");

// Light is always the first-visit default; stored preference in sd-theme applies before first paint.
const THEME_INIT_SCRIPT = `(function(){var m="light";try{var s=localStorage.getItem("sd-theme");if(s==="dark"||s==="light"){m=s;}else if(s==="system"&&window.matchMedia("(prefers-color-scheme: dark)").matches){m="dark";}}catch(e){}document.documentElement.setAttribute("data-theme",m);var c=document.querySelector('meta[name="theme-color"]');if(c)c.content=m==="dark"?"#070B0C":"#F7FCFA";})();`;

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: {
    default: "Shrinkflation Detective",
    template: "%s | Shrinkflation Detective",
  },
  description:
    "Explore grocery price history, package sizes, and changes in unit prices.",
  ...(isGithubPages ? { robots: { index: false, follow: false } } : {}),
  icons: {
    icon: [
      { url: withBasePath("/brand/favicon-16x16.png"), sizes: "16x16", type: "image/png" },
      { url: withBasePath("/brand/favicon-32x32.png"), sizes: "32x32", type: "image/png" },
      { url: withBasePath("/brand/favicon-48x48.png"), sizes: "48x48", type: "image/png" },
      { url: withBasePath("/brand/favicon-96x96.png"), sizes: "96x96", type: "image/png" },
      { url: withBasePath("/brand/icon.svg"), type: "image/svg+xml" },
    ],
    apple: [
      { url: withBasePath("/brand/apple-touch-icon.png"), sizes: "180x180", type: "image/png" },
    ],
    other: [
      { rel: "mask-icon", url: withBasePath("/brand/safari-pinned-tab.svg"), color: "#0A6F63" },
    ],
  },
  manifest: withBasePath("/manifest.webmanifest"),
  openGraph: {
    title: "Shrinkflation Detective",
    description:
      "Compare grocery prices and package sizes, and explore how price forecasts are evaluated.",
    images: [
      {
        url: withBasePath("/brand/og-image.png"),
        width: 1200,
        height: 630,
        alt: "Shrinkflation Detective logo with a tilted hat",
      },
    ],
  },
  other: {
    "msapplication-config": withBasePath("/browserconfig.xml"),
    "msapplication-TileColor": "#F7FCFA",
  },
};

export const viewport: Viewport = {
  themeColor: "#F7FCFA",
  colorScheme: "light dark",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      data-theme="light"
      suppressHydrationWarning
      className={`${fraunces.variable} ${inter.variable} ${jetbrainsMono.variable}`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="flex min-h-dvh flex-col bg-[var(--bg)] text-[var(--ink)]">
        <a href="#main-content" className="skip-link">
          Skip to content
        </a>
        <div className="paper-grain" aria-hidden="true" />
        <SampleBanner visible />
        <Header />
        <main id="main-content" className="with-section-rail mx-auto w-full max-w-7xl flex-1 px-4 py-8">
          <SectionRail />
          <div className="min-w-0">{children}</div>
        </main>
        <Footer />
      </body>
    </html>
  );
}
