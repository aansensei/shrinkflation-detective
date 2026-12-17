"use client";

import { useState } from "react";
import { useI18n } from "@/i18n/context";
import type { PackageSizeStudy } from "@/lib/packageSizeStudy";

export function ChangeDistributionChart({ study }: { study: PackageSizeStudy }) {
  const { t, formatNumber } = useI18n();
  const [showTable, setShowTable] = useState(false);
  const distribution = study.change_distribution;
  if (!distribution) return null;
  const { bin_edges: edges, counts } = distribution;
  const minimum = edges[0], maximum = edges[edges.length - 1];
  const position = (value: number) => `${(value - minimum) / (maximum - minimum) * 100}%`;
  const magnitude = Math.max(1, ...counts);
  const plotTop = 20, plotBottom = 164;
  const rows = counts.map((count, i) => ({ count, low: edges[i], high: edges[i + 1] }));
  const redMedian = -study.headline.median_reduction_pct, enlMedian = study.headline.median_enlargement_pct;
  const medians = [ { value: redMedian, label: "reduction" }, { value: enlMedian, label: "enlargement" } ] as const;
  const signed = (value: number) => `${formatNumber(value, { maximumFractionDigits: 2, signDisplay: "exceptZero" })}%`;
  return <section className="panel min-w-0 space-y-3 p-3 sm:p-5" data-statistical-chart="change-distribution" aria-labelledby="change-distribution-heading">
    <header className="flex flex-wrap items-start justify-between gap-2">
      <h3 id="change-distribution-heading" className="font-serif text-lg font-semibold">{t("study.histogram.title")}</h3>
      <button type="button" className="btn-flat text-xs" aria-expanded={showTable} onClick={() => setShowTable(!showTable)}>
        {t(showTable ? "study.forest.showChart" : "study.forest.showTable")}
      </button>
    </header>
    <p className="text-xs leading-5 text-[var(--muted)]">{t("study.histogram.scope")}</p>
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
      {medians.map(median => <span key={median.label} className="inline-flex items-center gap-1.5">
        <span className={`h-2.5 w-2.5 border border-[var(--study-rise-edge)] ${median.label === "reduction" ? "bg-[var(--study-cut)]" : "bg-[var(--study-rise)]"}`} aria-hidden="true" />
        <span>{t(`methodStudy.sample.${median.label}`)}: {t("study.histogram.median", { value: signed(median.value) })}</span>
      </span>)}
    </div>
    {showTable ? <table className="w-full table-fixed text-left text-xs" data-chart-table="true">
      <caption className="sr-only">{t("study.histogram.title")}</caption>
      <thead><tr className="border-b border-[var(--hairline-strong)]">
        <th className="w-[65%] p-1">{t("study.histogram.change")}</th>
        <th className="p-1">{t("study.histogram.count")}</th>
      </tr></thead>
      <tbody>{rows.map(row => <tr key={row.low} className="border-b border-[var(--hairline)]">
        <th scope="row" className="num break-words p-1 font-medium">{t("study.histogram.range", { low: signed(row.low), high: signed(row.high) })}</th>
        <td className="num p-1">{formatNumber(row.count)}</td>
      </tr>)}</tbody>
    </table> : <div className="min-w-0 space-y-1" data-chart-content="true">
      <p className="text-xs font-semibold">{t("study.histogram.count")}</p>
      <div className="grid min-w-0 grid-cols-[auto_minmax(0,1fr)] gap-x-2">
        <div className="relative h-[164px] text-right text-xs text-[var(--muted)]" aria-hidden="true">
          <span className="num relative top-[11px]">{formatNumber(magnitude)}</span>
          <span className="num absolute bottom-0 right-0">{formatNumber(0)}</span>
        </div>
        <div className="min-w-0">
          <svg width="100%" height="164" className="block overflow-visible" aria-hidden="true">
            <line x1="0%" x2="100%" y1={plotTop} y2={plotTop} stroke="var(--hairline)" />
            <line x1="0%" x2="100%" y1={plotBottom-1} y2={plotBottom-1} stroke="var(--muted)" />
            {rows.map(row => {
              const height = row.count / magnitude * (plotBottom - plotTop);
              return <g key={row.low} data-change-bin={row.low}>
                <rect x={position(row.low)} y={plotBottom - height} width={`${(row.high - row.low) / (maximum - minimum) * 100}%`} height={height}
                  fill={row.high <= 0 ? "var(--study-cut)" : "var(--study-rise)"} stroke="var(--study-rise-edge)" strokeWidth="1" />
                {row.count > 0 && <text x={position((row.low + row.high) / 2)} y={plotBottom - height - 4} fill="var(--ink)" fontSize="12" textAnchor="middle">{formatNumber(row.count)}</text>}
              </g>;
            })}
            <line x1={position(0)} x2={position(0)} y1="0" y2={plotBottom} stroke="var(--muted)" strokeWidth="2" data-change-zero="true" />
            {medians.map(median => <line key={median.label} x1={position(median.value)} x2={position(median.value)} y1={plotTop} y2={plotBottom}
              stroke="var(--ink)" strokeWidth="1.5" strokeDasharray="4 3" data-change-median={median.label} />)}
          </svg>
          <div className="flex justify-between text-xs text-[var(--muted)]" aria-hidden="true">
            {[minimum, 0, maximum].map(tick => <span key={tick} className="num">{signed(tick)}</span>)}
          </div>
        </div>
      </div>
      <p className="text-center text-xs text-[var(--muted)]">{t("study.histogram.change")}</p>
    </div>}
    <p className="text-xs leading-5 text-[var(--muted)]">{t("study.histogram.note")}</p>
  </section>;
}
