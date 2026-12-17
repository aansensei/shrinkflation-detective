"use client";

import { useState } from "react";
import { useI18n } from "@/i18n/context";
import { coverageGroups, type PackageSizeStudy } from "@/lib/packageSizeStudy";

export function CoverageFunnelChart({ study }: { study: PackageSizeStudy }) {
  const { t, formatNumber } = useI18n();
  const [showTable, setShowTable] = useState(false);
  const data = coverageGroups(study);
  const groups = data.groups;
  const share = (value: number | null) => value === null ? t("study.notAvailable") :
    `${formatNumber(value, { maximumFractionDigits: 2 })}%`;
  return <section className="panel min-w-0 space-y-3 p-3 sm:p-5" data-statistical-chart="coverage" aria-labelledby="coverage-heading">
    <header className="flex flex-wrap items-start justify-between gap-2">
      <h3 id="coverage-heading" className="font-serif text-lg font-semibold">{t("study.coverage.title")}</h3>
      <button type="button" className="btn-flat text-xs" aria-expanded={showTable} onClick={() => setShowTable(!showTable)}>
        {t(showTable ? "study.forest.showChart" : "study.forest.showTable")}
      </button>
    </header>
    <p className="text-xs leading-5 text-[var(--muted)]">{t("study.coverage.scope")}</p>
    {showTable ? <table className="w-full table-fixed text-left text-xs" data-chart-table="true">
      <caption className="sr-only">{t("study.coverage.title")}</caption>
      <thead><tr className="border-b border-[var(--hairline-strong)] text-[var(--muted)]">
        <th className="w-[55%] p-1">{t("study.coverage.stage")}</th>
        <th className="p-1">{t("study.coverage.count")}</th>
        <th className="p-1">{t("study.coverage.unit")}</th>
      </tr></thead>
      <tbody>{groups.flatMap(group => group.rows.map(row => <tr key={row.label} className="border-b border-[var(--hairline)] align-top">
        <th scope="row" className="break-words p-1 font-medium">{t(`study.coverage.${row.label}`)}</th>
        <td className="num break-words p-1">{formatNumber(row.count)}</td>
        <td className="break-words p-1">{t(`study.coverage.${group.unit}`)}</td>
      </tr>))}</tbody>
    </table> : <div className="grid min-w-0 items-start gap-4 lg:grid-cols-3" data-chart-content="true">
      {groups.map(group => <div key={group.unit} data-coverage-group={group.unit} className="min-w-0 space-y-2 border-t border-[var(--hairline-strong)] pt-2">
        <h4 className="text-sm font-semibold">{t(`study.coverage.${group.unit}`)}</h4>
        <p className="num text-xs text-[var(--muted)]">{t("study.coverage.scale", { count: formatNumber(group.total) })}</p>
        {group.rows.map(row => <div key={row.label} className="space-y-0.5" data-coverage-row={row.label}>
          <div className="flex flex-wrap items-baseline justify-between gap-x-2 text-xs">
            <span>{t(`study.coverage.${row.label}`)}</span>
            <span className="num font-semibold">{formatNumber(row.count)}</span>
          </div>
          <svg width="100%" height="10" className="block" aria-hidden="true">
            <rect x="0" width="100%" height="10" fill="var(--surface-2)" />
            <rect x="0" width={`${group.total > 0 ? row.count / group.total * 100 : 0}%`} height="10" fill="var(--aqua-deep)" />
          </svg>
        </div>)}
      </div>)}
    </div>}
    <div className="space-y-1 border-t border-[var(--hairline)] pt-2 text-xs leading-5 text-[var(--muted)]">
      <p>{t("study.coverage.retainedRate", { share: share(data.retainedShare), reductions: formatNumber(data.reductions), total: formatNumber(data.retained) })}</p>
      <p>{t("study.coverage.pairRate", { share: share(data.comparableShare), reductions: formatNumber(data.reductions), total: formatNumber(data.comparable) })}</p>
    </div>
  </section>;
}
