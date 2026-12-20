"use client";

import Link from "next/link";
import { Icon } from "@/components/Icon";
import { PooledPeriodChart } from "@/components/PooledPeriodChart";
import { PrecisionNotice } from "@/components/PrecisionNotice";
import { usePackageSizeStudy } from "@/hooks/usePackageSizeStudy";
import { useI18n } from "@/i18n/context";

export function StudyHomeSummary() {
  const { t, href, formatNumber } = useI18n();
  const state = usePackageSizeStudy();
  if (state.status !== "ready") return null;
  const study = state.data;
  const { headline } = study;
  const pct = (value: number) => formatNumber(value, { maximumFractionDigits: 1 });
  return (
    <section id="study-headline" aria-labelledby="study-headline-heading">
      <p className="text-xs font-semibold uppercase tracking-widest text-[var(--aqua-deep)]">
        {t("overview.study.eyebrow")}
      </p>
      <h2 id="study-headline-heading"
        className="mt-1.5 max-w-[40ch] font-serif text-xl font-semibold leading-snug sm:text-2xl">
        {t("study.answer.line", {
          share: pct(headline.overall_reduction_share_pct),
          total: formatNumber(headline.total_reductions + headline.total_enlargements),
          median: pct(headline.median_reduction_pct),
        })}
      </h2>
      <p className="mt-2 max-w-[62ch] text-sm leading-5 sm:leading-6">
        {t("overview.study.interval", {
          low: pct(headline.overall_ci_low),
          high: pct(headline.overall_ci_high),
        })}
      </p>
      <PooledPeriodChart study={study} />
      <p className="mt-2 max-w-[62ch] text-xs leading-5 text-[var(--muted)]">
        {t("overview.study.scope", {
          usRows: formatNumber(study.provenance.us_rows),
          pairs: formatNumber(study.provenance.updated_pairs_total),
        })}{" "}
        <PrecisionNotice study={study} />
      </p>
      <Link href={href("/findings")}
        className="mt-2 inline-flex min-h-[44px] items-center gap-2 text-sm font-semibold text-[var(--aqua-deep)] hover:underline">
        {t("overview.study.cta")}
        <Icon name="arrowRight" size={16} />
      </Link>
    </section>
  );
}
