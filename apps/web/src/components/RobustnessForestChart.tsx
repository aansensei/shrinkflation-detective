"use client";

import { useState } from "react";
import { useI18n } from "@/i18n/context";
import { robustnessForestRows, type ForestRow, type PackageSizeStudy } from "@/lib/packageSizeStudy";

type Estimate = ForestRow["share"];

function useSpecLabel() {
  const { t } = useI18n();
  return (row: ForestRow) => {
    switch (row.name) {
      case "baseline": return t("study.forest.baseline");
      case "without_largest_1":
      case "without_largest_5":
      case "without_largest_10": return t("study.forest.excludeLargest", { count: row.excludedCount ?? "" });
      case "equal_brand_owner": return t("study.forest.equalBrand");
      case "without_unit_relabels": return t("study.forest.noRelabels");
      case "without_cross_provider": return t("study.forest.noCrossProvider");
      case "leave_one_out_min": return t("study.forest.looMin");
      case "leave_one_out_max": return t("study.forest.looMax");
    }
  };
}

function EstimateText({ estimate, suffix }: { estimate: Estimate; suffix: string }) {
  const { formatNumber, t } = useI18n();
  const format = (n: number) => formatNumber(n, { maximumFractionDigits: 2 });
  return <span className="num text-xs text-[var(--ink)]">
    <strong>{format(estimate.value)}{suffix}</strong>{" "}
    <span className="text-[var(--muted)]">
      {t("study.forest.interval", { low: format(estimate.low), high: format(estimate.high) })}
    </span>
  </span>;
}

function ForestPanel({ rows, metric }: { rows: ForestRow[]; metric: "share" | "rise" }) {
  const { t, formatNumber } = useI18n();
  const label = useSpecLabel();
  const share = metric === "share";
  const reference = share ? 50 : 0;
  const values = rows.flatMap((row) => [row[metric].low, row[metric].high, row[metric].value]);
  const minimum = share ? 0 : Math.floor(Math.min(reference, ...values) / 10) * 10;
  const maximum = share ? 100 : Math.ceil(Math.max(reference, ...values) / 10) * 10;
  const domain = maximum - minimum || 1;
  const position = (value: number) => `${(value - minimum) / domain * 100}%`;
  const suffix = share ? "%" : "";
  const ticks = [...new Set([minimum, reference, maximum])].sort((a, b) => a - b);
  return <div className="min-w-0 space-y-2" data-forest-panel={metric}>
    <h4 className="text-sm font-semibold text-[var(--ink)]">{t(share ? "study.forest.shareTitle" : "study.forest.riseTitle")}</h4>
    <p className="text-xs text-[var(--muted)]">{t(share ? "study.forest.shareReference" : "study.forest.riseReference")}</p>
    <div className="space-y-1.5">
      {rows.map((row) => {
        const estimate = row[metric];
        return <div key={row.name} className="min-w-0" data-forest-row={row.name}>
          <div className="flex flex-wrap items-baseline justify-between gap-x-2 text-xs">
            <span className="font-medium text-[var(--ink)]">{label(row)}</span>
            <EstimateText estimate={estimate} suffix={suffix} />
          </div>
          <svg width="100%" height="16" className="block" aria-hidden="true">
            <line x1="0%" x2="100%" y1="8" y2="8" stroke="var(--hairline)" />
            <line x1={position(reference)} x2={position(reference)} y1="0" y2="16" stroke="var(--muted)" strokeDasharray="3 3" />
            <line x1={position(estimate.low)} x2={position(estimate.high)} y1="8" y2="8" stroke="var(--aqua-deep)" strokeWidth="2" />
            {[estimate.low, estimate.high].map((end, index) => <line key={index} x1={position(end)} x2={position(end)} y1="4" y2="12" stroke="var(--aqua-deep)" />)}
            <circle cx={position(estimate.value)} cy="8" r="4" fill="var(--aqua-deep)" />
          </svg>
        </div>;
      })}
    </div>
    <div className="relative h-5 text-xs text-[var(--muted)]" aria-hidden="true">
      {ticks.map((tick, index) => <span key={tick} className="num absolute whitespace-nowrap"
        style={{ left: position(tick), transform: index === 0 ? undefined : index === ticks.length - 1 ? "translateX(-100%)" : "translateX(-50%)" }}>
        {formatNumber(tick)}{suffix}
      </span>)}
    </div>
  </div>;
}

export function RobustnessForestChart({ study }: { study: PackageSizeStudy }) {
  const { t } = useI18n();
  const label = useSpecLabel();
  const [showTable, setShowTable] = useState(false);
  const rows = robustnessForestRows(study);
  if (!rows.length) return null;
  return <section className="panel min-w-0 space-y-3 p-3 sm:p-5" data-statistical-chart="robustness" aria-labelledby="robustness-heading">
    <header className="flex flex-wrap items-start justify-between gap-2">
      <h3 id="robustness-heading" className="font-serif text-lg font-semibold">{t("study.forest.title")}</h3>
      <button type="button" className="btn-flat text-xs" aria-expanded={showTable} onClick={() => setShowTable(!showTable)}>
        {t(showTable ? "study.forest.showChart" : "study.forest.showTable")}
      </button>
    </header>
    <p className="text-xs leading-5 text-[var(--muted)]">{t("study.forest.scope")}</p>
    {showTable ? <table className="w-full table-fixed text-left text-xs" data-chart-table="true">
      <caption className="sr-only">{t("study.forest.title")}</caption>
      <thead><tr className="border-b border-[var(--hairline-strong)] text-[var(--muted)]">
        <th className="w-[38%] p-1">{t("study.forest.specification")}</th>
        <th className="p-1">{t("study.forest.shareTitle")}</th>
        <th className="p-1">{t("study.forest.riseTitle")}</th>
      </tr></thead>
      <tbody>{rows.map((row) => <tr key={row.name} className="border-b border-[var(--hairline)] align-top">
        <th scope="row" className="break-words p-1 font-medium">{label(row)}{row.removedBrand && <span className="block font-normal text-[var(--muted)]">{row.removedBrand}</span>}</th>
        <td className="break-words p-1"><EstimateText estimate={row.share} suffix="%" /></td>
        <td className="break-words p-1"><EstimateText estimate={row.rise} suffix="" /></td>
      </tr>)}</tbody>
    </table> : <div className="grid min-w-0 items-start gap-4 lg:grid-cols-2" data-chart-content="true">
      <ForestPanel rows={rows} metric="share" />
      <ForestPanel rows={rows} metric="rise" />
    </div>}
    <p className="border-t border-[var(--hairline)] pt-2 text-xs leading-5 text-[var(--muted)]">{t("study.forest.note")}</p>
  </section>;
}
