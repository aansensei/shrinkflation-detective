import { Suspense } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { DataStatePanel } from "@/components/DataStatePanel";
import { Icon } from "@/components/Icon";
import { WallOfShameTable } from "@/components/WallOfShameTable";
import { getWallOfShame } from "@/lib/apiClient";

export const metadata: Metadata = {
  title: "Wall of Shame",
  description:
    "Sortable unit price inflation ledger comparing fictional grocery staples by lost package volume and P90 anomaly flags.",
};

export default async function WallPage() {
  const data = await getWallOfShame();
  const topItem =
    data.items.length > 0
      ? data.items.reduce((best, item) =>
          item.unit_price_inflation_pct > best.unit_price_inflation_pct ? item : best,
        )
      : null;
  const topId = topItem?.id ?? "sku-nv-001";

  return (
    <div className="space-y-8">
      <header className="space-y-3 border-b border-[var(--hairline)] pb-6">
        <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-xs text-[var(--muted)]">
          <Link
            href="/"
            className="inline-flex min-h-[44px] -my-2 items-center px-1 font-medium text-[var(--aqua-deep)] underline-offset-4 hover:underline"
          >
            Story
          </Link>
          <span aria-hidden="true">/</span>
          <span aria-current="page" className="font-medium text-[var(--ink)]">
            Wall of Shame
          </span>
        </nav>

        <h1 className="font-serif text-[26px] font-semibold leading-[32px] tracking-[-0.02em] text-[var(--ink)] sm:text-[32px] sm:leading-[38px]">
          Which grocery staples shrank most per unit?
        </h1>
      </header>

      <Suspense
        fallback={
          <DataStatePanel
            state="loading"
            title="Loading Wall of Shame"
            description="Preparing sortable shrinkflation ledger and URL filters."
          />
        }
      >
        <WallOfShameTable initialData={data} />
      </Suspense>

      <section
        aria-label="Next step"
        className="panel-tint flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="space-y-1">
          <div className="text-xs font-medium uppercase tracking-wider text-[var(--aqua-deep)]">
            Next step
          </div>
          <p className="text-sm text-[var(--ink)]">
            {topItem ? (
              <>
                <span className="font-semibold">{topItem.name}</span> leads this ledger at{" "}
                <span className="num font-semibold text-[var(--alert)]">
                  +{topItem.unit_price_inflation_pct.toFixed(2)}%
                </span>{" "}
                unit inflation.
              </>
            ) : (
              "Open the leading case file to inspect the package shrinkage timeline."
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Link href={`/products/${topId}`} className="btn-flat btn-accent">
            <span>Inspect the top case</span>
            <Icon name="arrowRight" size={16} />
          </Link>
          <Link href="/play" className="btn-flat">
            <span>Try Spot the Shrink</span>
          </Link>
        </div>
      </section>
    </div>
  );
}
