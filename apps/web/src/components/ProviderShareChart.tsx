"use client";

import { useState } from "react";
import { useI18n } from "@/i18n/context";
import { providerPeriodGroups, type PackageSizeStudy } from "@/lib/packageSizeStudy";

export function ProviderShareChart({ study }: { study: PackageSizeStudy }) {
  const { t, formatNumber } = useI18n();
  const [showTable, setShowTable] = useState(false);
  const groups = providerPeriodGroups(study);
  if (!groups.length) return null;
  const provider = (source: string) => source === "LI" ? t("study.provider.li") : source;
  const period = (label: string) => {
    const [start, end] = label.split("-");
    return end ? t("study.provider.periodRange", { start, end }) : label;
  };
  const format = (n: number) => formatNumber(n, { maximumFractionDigits: 2 });
  const estimateText = (row: (typeof groups)[number]["rows"][number]) => row.estimate
    ? <span className="num"><strong>{format(row.estimate.value)}%</strong>{" "}
        <span className="text-[var(--muted)]">{t("study.forest.interval", {
          low: format(row.estimate.low), high: format(row.estimate.high),
        })}</span></span>
    : <span className="text-[var(--muted)]">{t(row.suppressed ? "study.provider.suppressed" : "study.provider.missing")}</span>;
  return <section className="panel min-w-0 space-y-3 p-3 sm:p-5" data-statistical-chart="provider" aria-labelledby="provider-heading">
    <header className="flex flex-wrap items-start justify-between gap-2">
      <h3 id="provider-heading" className="font-serif text-lg font-semibold">{t("study.provider.title")}</h3>
      <button type="button" className="btn-flat text-xs" aria-expanded={showTable} onClick={() => setShowTable(!showTable)}>
        {t(showTable ? "study.forest.showChart" : "study.forest.showTable")}
      </button>
    </header>
    <p className="text-xs leading-5 text-[var(--muted)]">{t("study.provider.scope")}</p>
    {showTable ? <table className="w-full table-fixed text-left text-xs" data-chart-table="true">
      <caption className="sr-only">{t("study.provider.title")}</caption>
      <thead><tr className="border-b border-[var(--hairline-strong)]">
        <th className="w-[28%] p-1">{t("study.provider.source")}</th>
        <th className="w-[28%] p-1">{t("study.provider.period")}</th>
        <th className="p-1">{t("study.forest.shareTitle")}</th>
      </tr></thead>
      <tbody>{groups.flatMap(group => group.rows.map(row => <tr key={group.source + row.period} className="border-b border-[var(--hairline)]" align-top>
        <th scope="row" className="break-words p-1 font-medium">{provider(group.source)}</th>
        <td className="break-words p-1">{period(row.period)}</td>
        <td className="break-words p-1">{estimateText(row)}</td>
      </tr>))}</tbody>
    </table> : <div className="grid min-w-0 items-start gap-4 lg:grid-cols-2" data-chart-content="true">
      {groups.map(group => <div key={group.source} className="min-w-0 space-y-2" data-provider-panel={group.source}>
        <h4 className="text-sm font-semibold">{provider(group.source)}</h4>
        {group.rows.map(row => <div key={row.period} data-provider-row={row.period} className="min-w-0">
          <div className="flex flex-wrap items-baseline justify-between gap-x-2 text-xs">
            <span>{period(row.period)}</span>{estimateText(row)}
          </div>
          <svg width="100%" height="16" className="block" aria-hidden="true">
            <line x1="0%" x2="100%" y1="8" y2="8" stroke="var(--hairline)" />
            <line x1="50%" x2="50%" y1="0" y2="16" stroke="var(--muted)" strokeDasharray="3 3" />
            {row.estimate && <>
              <line x1={row.estimate.low + "%"} x2={row.estimate.high + "%"} y1="8" y2="8" stroke="var(--aqua-deep)" strokeWidth="2" />
              {[row.estimate.low, row.estimate.high].map((end, index) => <line key={index} x1={end + "%"} x2={end + "%"} y1="4" y2="12" stroke="var(--aqua-deep)" />)}
              <circle cx={row.estimate.value + "%"} cy="8" r="4" fill="var(--aqua-deep)" />
            </>}
          </svg>
        </div>)}
        <div className="flex justify-between text-xs text-[var(--muted)]" aria-hidden="true">
          {[0, 50, 100].map(tick => <span key={tick} className="num">{formatNumber(tick)}%</span>)}
        </div>
      </div>)}
    </div>}
    <p className="border-t border-[var(--hairline)] pt-2 text-xs leading-5 text-[var(--muted)]">{t("study.provider.note")}</p>
  </section>;
}
