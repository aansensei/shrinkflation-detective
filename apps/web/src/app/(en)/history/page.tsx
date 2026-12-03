import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import Link from "next/link";
import { Icon } from "@/components/Icon";
import { PriceHistoryStatus } from "@/components/PriceHistoryStatus";

export const metadata: Metadata = {
  alternates: buildLocaleAlternates("/history", "en"),
  title: "Price History",
  description:
    "Collection database counts and latest scrape freshness for the Shrinkflation Detective pipeline.",
};

export default function HistoryPage() {
  return (
    <div className="space-y-6">
      <header className="border-b border-[var(--hairline)] pb-6">
        <nav
          aria-label="Breadcrumb"
          className="flex flex-wrap items-center gap-1.5 text-xs text-[var(--muted)]"
        >
          <Link
            href="/"
            className="inline-flex min-h-[44px] -my-3 items-center px-1 text-[var(--aqua-deep)] underline-offset-4 hover:underline"
          >
            Story
          </Link>
          <span aria-hidden="true">/</span>
          <span className="text-[var(--ink)]">Price History</span>
        </nav>

        <h1 className="font-serif mt-3 text-2xl font-semibold leading-tight text-[var(--ink)] sm:text-3xl">
          What has the collection pipeline saved so far?
        </h1>
        <p className="mt-3 max-w-[68ch] text-sm leading-6 text-[var(--muted)] sm:text-base">
          Saved catalog products, shelf price observations, scrape days, and raw batches from the
          collection database when a live backend API is connected.
        </p>
      </header>

      <PriceHistoryStatus />

      <nav
        aria-label="Next step"
        className="flex flex-wrap items-center gap-3 border-t border-[var(--hairline)] pt-6"
      >
        <Link href="/about" className="btn-flat btn-accent">
          <span>Read the method</span>
          <Icon name="arrowRight" size={16} />
        </Link>
        <Link href="/macro-health" className="btn-flat">
          <span>Check macro health</span>
          <Icon name="arrowRight" size={16} />
        </Link>
      </nav>
    </div>
  );
}
