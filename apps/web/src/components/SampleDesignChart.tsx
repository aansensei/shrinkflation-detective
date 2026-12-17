"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/i18n/context";
import { loadSampleDesign, type PackageSizeSampleDesign } from "@/lib/packageSizeSampleDesign";

export function SampleDesignChart() {
  const { t, formatNumber } = useI18n();
  const [design, setDesign] = useState<PackageSizeSampleDesign | null>(null);
  const [showTable, setShowTable] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    loadSampleDesign(controller.signal).then(data => {
      if (!controller.signal.aborted) setDesign(data);
    }).catch(() => { /* The optional aggregate does not affect the precision notice. */ });
    return () => controller.abort();
  }, []);
  if (!design) return null;
  const rows = design.strata;
  const scales = { population: Math.max(...rows.map(row => row.population)), sample: Math.max(...rows.map(row => row.sample)) };
  const stratum = (label: string) => {
    const [period, category, direction] = label.split("|");
    const periodLabel = period === "2021_or_earlier" ? t("methodStudy.sample.early") :
      period === "2022_2023" ? t("methodStudy.sample.middle") : t("methodStudy.sample.late");
    const categoryLabel = category === "top5_cat" ? t("methodStudy.sample.top") : t("methodStudy.sample.other");
    const directionLabel = direction === "reduction" ? t("methodStudy.sample.reduction") : t("methodStudy.sample.enlargement");
    return t("methodStudy.sample.stratumLabel", { period: periodLabel, category: categoryLabel, direction: directionLabel });
  };
  const metrics = ["population", "sample"] as const;
  return <section className="panel min-w-0 space-y-3 p-3 sm:p-5" data-statistical-chart="sample-design" aria-labelledby="sample-design-heading">
    <header className="flex flex-wrap items-start justify-between gap-2">
      <h3 id="sample-design-heading" className="font-serif text-lg font-semibold">{t("methodStudy.sample.title")}</h3>
      <button type="button" className="btn-flat text-xs" aria-expanded={showTable} onClick={() => setShowTable(!showTable)}>
        {t(showTable ? "study.forest.showChart" : "study.forest.showTable")}
      </button>
    </header>
    <p className="text-xs leading-5 text-[var(--muted)]">{t("methodStudy.sample.scope", {
      population: formatNumber(design.population_size), sample: formatNumber(design.sample_size),
    })}</p>
    {showTable ? <table className="w-full table-fixed text-left text-xs" data-chart-table="true">
      <caption className="sr-only">{t("methodStudy.sample.title")}</caption>
      <thead><tr className="border-b border-[var(--hairline-strong)]">
        <th className="w-[52%] p-1">{t("methodStudy.sample.stratum")}</th>
        {metrics.map(metric => <th key={metric} className="break-words p-1">{t(`methodStudy.sample.${metric}`)}</th>)}
      </tr></thead>
      <tbody>{rows.map(row => <tr key={row.label} className="border-b border-[var(--hairline)]">
        <th scope="row" className="break-words p-1 font-medium">{stratum(row.label)}</th>
        {metrics.map(metric => <td key={metric} className="num p-1">{formatNumber(row[metric])}</td>)}
      </tr>)}</tbody>
    </table> : <div className="min-w-0 space-y-2" data-chart-content="true">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1fr)] text-xs">
        <span className="hidden font-semibold sm:block">{t("methodStudy.sample.stratum")}</span>
        {metrics.map(metric => <div key={metric} className="min-w-0 border-b border-[var(--hairline)] pb-1">
          <h4 className="font-semibold">{t(`methodStudy.sample.${metric}`)}</h4>
          <span className="num text-[var(--muted)]">{t("methodStudy.sample.scale", { max: formatNumber(scales[metric]) })}</span>
        </div>)}
      </div>
      {rows.map(row => <div key={row.label} className="grid min-w-0 grid-cols-2 gap-x-3 gap-y-1 border-b border-[var(--hairline)] pb-1 sm:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1fr)]" data-sample-stratum={row.label}>
        <span className="col-span-2 text-xs font-medium sm:col-span-1">{stratum(row.label)}</span>
        {metrics.map(metric => <div key={metric} className="min-w-0" data-sample-metric={metric}>
          <span className="num block text-right text-xs font-semibold">{formatNumber(row[metric])}</span>
          <svg width="100%" height="11" className="block" aria-hidden="true">
            <rect width="100%" height="11" fill="var(--surface-2)" />
            <rect width={`${row[metric] / scales[metric] * 100}%`} height="11" fill="var(--aqua-deep)" />
            <line x1="0" x2="0" y1="0" y2="11" stroke="var(--muted)" />
          </svg>
        </div>)}
      </div>)}
    </div>}
    <p className="text-xs leading-5 text-[var(--muted)]">{t("methodStudy.sample.note")}</p>
  </section>;
}
