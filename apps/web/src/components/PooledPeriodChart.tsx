"use client";

import Link from "next/link";
import { useState } from "react";
import { useI18n } from "@/i18n/context";
import { pooledPeriodEstimates, type PackageSizeStudy } from "@/lib/packageSizeStudy";

export function PooledPeriodChart({ study }: { study: PackageSizeStudy }) {
  const { t, href, formatNumber } = useI18n();
  const [showTable, setShowTable] = useState(false);
  const rows = pooledPeriodEstimates(study);
  if (!rows.length) return null;
  const format = (value: number) => formatNumber(value, { maximumFractionDigits: 1 });
  const period = (label: string) => {
    const [start, end] = label.split("-");
    return end ? t("study.provider.periodRange", { start, end }) : label;
  };
  const estimateText = (row: (typeof rows)[number]) => row.estimate
    ? <span className="num"><strong>{format(row.estimate.value)}%</strong>{" "}
        <span className="text-[var(--muted)]">{t("study.forest.interval", {
          low: format(row.estimate.low), high: format(row.estimate.high),
        })}</span></span>
    : <span className="text-[var(--muted)]">{t("study.provider.missing")}</span>;
  return <section className="mt-3 min-w-0 space-y-1 border-t border-[var(--hairline)] pt-1"
    data-statistical-chart="home-period" aria-labelledby="home-period-heading">
    <header className="flex flex-wrap items-center justify-between gap-x-2">
      <h3 id="home-period-heading" className="text-sm font-semibold">{t("overview.period.title")}</h3>
      <button type="button" className="btn-flat text-xs" aria-expanded={showTable}
        onClick={() => setShowTable(!showTable)}>{t(showTable ? "study.forest.showChart" : "study.forest.showTable")}</button>
    </header>
    {showTable ? <table className="w-full table-fixed text-left text-xs" data-chart-table="true">
      <caption className="sr-only">{t("overview.period.title")}</caption>
      <thead><tr className="border-b border-[var(--hairline-strong)]">
        <th className="w-[38%] p-1">{t("study.provider.period")}</th>
        <th className="p-1">{t("study.forest.shareTitle")}</th>
      </tr></thead>
      <tbody>{rows.map(row => <tr key={row.period} className="border-b border-[var(--hairline)]">
        <th scope="row" className="break-words p-1 font-medium">{period(row.period)}</th>
        <td className="break-words p-1">{estimateText(row)}</td>
      </tr>)}</tbody>
    </table> : <div className="min-w-0 space-y-1" data-chart-content="true">
      {rows.map(row => <div key={row.period} data-period-row={row.period}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-2 text-xs">
          <span>{period(row.period)}</span>{estimateText(row)}
        </div>
        <svg width="100%" height="14" className="block" aria-hidden="true">
          <line x1="0%" x2="100%" y1="7" y2="7" stroke="var(--hairline)" />
          <line x1="50%" x2="50%" y1="0" y2="14" stroke="var(--muted)" strokeDasharray="3 3" />
          {row.estimate && <>
            <line x1={`${row.estimate.low}%`} x2={`${row.estimate.high}%`} y1="7" y2="7" stroke="var(--aqua-deep)" strokeWidth="2" />
            {[row.estimate.low, row.estimate.high].map((end, index) => <line key={index} x1={`${end}%`} x2={`${end}%`} y1="3" y2="11" stroke="var(--aqua-deep)" />)}
            <circle cx={`${row.estimate.value}%`} cy="7" r="4" fill="var(--aqua-deep)" />
          </>}
        </svg>
      </div>)}
      <div className="flex justify-between text-xs text-[var(--muted)]" aria-hidden="true">
        {[0, 50, 100].map(tick => <span key={tick} className="num">{formatNumber(tick)}%</span>)}
      </div>
    </div>}
    <p className="text-xs leading-4 text-[var(--muted)]">{t("overview.period.scope")} {" "}
      <Link href={`${href("/findings")}#provider-heading`} className="font-semibold text-[var(--aqua-deep)] underline">
        {t("overview.period.providerLink")}
      </Link>
    </p>
  </section>;
}
