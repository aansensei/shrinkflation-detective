"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useI18n } from "@/i18n/context";
import { Icon } from "@/components/Icon";
import { BowlStory } from "@/components/story/BowlStory";
import { RealDetectiveShelf } from "@/components/lens/RealDetectiveShelf";
import { StudyHomeSummary } from "@/components/StudyHomeSummary";
import { legacyStudyDestination } from "@/lib/overviewNavigation";

export function OverviewPage() {
  const { t, href } = useI18n();
  const router = useRouter();

  useEffect(() => {
    function resolveStudyLink() {
      const destination = legacyStudyDestination(window.location.hash);
      if (destination) router.replace(href(destination));
    }
    resolveStudyLink();
    window.addEventListener("hashchange", resolveStudyLink);
    return () => window.removeEventListener("hashchange", resolveStudyLink);
  }, [href, router]);

  return <div className="space-y-8 sm:space-y-12">
    <BowlStory variant="examples" />

    <StudyHomeSummary />

    <section id="project-overview" aria-labelledby="project-overview-heading"
      className="grid gap-7 border-t border-[var(--hairline)] pt-7 sm:pt-9 lg:grid-cols-[1.1fr_1fr] lg:gap-12">
      <div className="space-y-4">
        <p className="text-xs font-semibold uppercase tracking-widest text-[var(--aqua-deep)]">{t("overview.discipline")}</p>
        <h2 id="project-overview-heading" className="max-w-[23ch] font-serif text-2xl font-semibold leading-tight sm:text-3xl">{t("overview.title")}</h2>
        <p className="max-w-[55ch] text-base leading-7">{t("overview.lead")}</p>
        <p className="max-w-[60ch] text-sm leading-6 text-[var(--muted)]">{t("overview.role")}</p>
        <p className="font-mono text-xs leading-6 text-[var(--aqua-deep)]">Python / Neon PostgreSQL / Next.js</p>
      </div>
      <div className="min-w-0">
        <ol className="divide-y divide-[var(--hairline)] border-y border-[var(--hairline)]">
          {(["collect", "check", "compare"] as const).map((step, index) => <li key={step} className="grid grid-cols-[2rem_1fr] gap-3 py-4">
            <span aria-hidden="true" className="num pt-0.5 text-xs text-[var(--aqua-deep)]">0{index + 1}</span>
            <div><h3 className="text-sm font-semibold">{t(`overview.${step}.title`)}</h3>
              <p className="mt-1 text-sm leading-6 text-[var(--muted)]">{t(`overview.${step}.body`)}</p></div>
          </li>)}
        </ol>
        <p className="mt-4 text-xs leading-6 text-[var(--muted)]">{t("overview.status")}</p>
      </div>
    </section>

    <RealDetectiveShelf />

    <section id="overview-explore" aria-labelledby="overview-explore-heading" className="grid gap-5 border-t border-[var(--hairline)] pt-7 sm:pt-9 lg:grid-cols-[0.65fr_1fr] lg:gap-12">
      <div><h2 id="overview-explore-heading" className="font-serif text-2xl font-semibold">{t("overview.explore.title")}</h2>
        <p className="mt-3 max-w-[38ch] text-sm leading-6 text-[var(--muted)]">{t("overview.explore.body")}</p></div>
      <div className="divide-y divide-[var(--hairline)] border-y border-[var(--hairline)]">
        {([ ["findings", "/findings"], ["priceHistory", "/findings#price-history"], ["barcodeExperiment", "/method#barcode-experiment"], ["history", "/history"], ["tools", "/shop/tools"] ] as const).map(([key, path]) =>
          <Link key={key} href={href(path)} className="group flex min-h-[80px] items-center justify-between gap-5 py-4">
            <div><h3 className="text-sm font-semibold group-hover:text-[var(--aqua-deep)]">{t(`overview.explore.${key}.title`)}</h3>
              <p className="mt-1 text-sm leading-6 text-[var(--muted)]">{t(`overview.explore.${key}.body`)}</p></div>
            <Icon name="arrowRight" size={18} className="shrink-0 text-[var(--aqua-deep)]" />
          </Link>)}
        <a href="https://github.com/aansensei/shrinkflation-detective" target="_blank" rel="noreferrer"
          className="flex min-h-[56px] items-center justify-between gap-5 py-3 text-sm font-semibold hover:text-[var(--aqua-deep)]">
          {t("overview.source")}<Icon name="externalLink" size={16} />
        </a>
      </div>
    </section>
  </div>;
}
