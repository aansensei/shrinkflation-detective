"use client";

import { useI18n } from "@/i18n/context";
import { trendRobustnessLimits, type PackageSizeStudy } from "@/lib/packageSizeStudy";

export function StudyTrendLimit({ study }: { study: PackageSizeStudy }) {
  const { t, formatNumber } = useI18n();
  const limits = trendRobustnessLimits(study);
  if (!limits) return null;
  const number = (value: number) => formatNumber(value, {
    minimumFractionDigits: 2, maximumFractionDigits: 2,
  });
  return (
    <p
      data-study-trend-limit="true"
      role="note"
      className="mt-3 rounded-[4px] border border-[var(--hairline-strong)] bg-[var(--surface-2)] p-3 text-xs leading-5 text-[var(--ink)]"
    >
      {t("study.trendLimit.body", {
        ownerCount: formatNumber(limits.ownerCount),
        largeLow: number(limits.largest.ci_low), largeHigh: number(limits.largest.ci_high),
        equalLow: number(limits.equal.ci_low), equalHigh: number(limits.equal.ci_high),
      })}
    </p>
  );
}
