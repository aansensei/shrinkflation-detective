"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/i18n/context";
import { withBasePath } from "@/lib/basePath";
import { fetchText } from "@/lib/fetchText";
import { isPublicPrecision, type PublicPrecision } from "@/lib/packageSizePrecision";
import type { PackageSizeStudy } from "@/lib/packageSizeStudy";
import sampleDesign from "../../public/data/package-size-sample-design.json";

export function PrecisionIntervalChart({ study }: { study: PackageSizeStudy }) {
  const { t, formatNumber } = useI18n();
  const [artifact, setArtifact] = useState<PublicPrecision | null>(null);
  const [showTable, setShowTable] = useState(false);
  const { zip_sha256: zip, verification_sample_size: sample } = study.provenance;
  const total = study.headline.total_reductions + study.headline.total_enlargements;
  useEffect(() => {
    const controller = new AbortController();
    fetchText(withBasePath("/data/package-size-precision.json"), { signal: controller.signal })
      .then(raw => JSON.parse(raw) as unknown)
      .then(payload => {
        if (!controller.signal.aborted && isPublicPrecision(payload, zip, sample, total)) setArtifact(payload);
      })
      .catch(() => { /* Missing or invalid measurement never draws a chart. */ });
    return () => controller.abort();
  }, [zip, sample, total]);
  if (!artifact || !isPublicPrecision(artifact, zip, sample, total)) return null;
  const scenarios = ["unsure_wrong", "unsure_correct"] as const;
  const pct = (value: number) => formatNumber(value, { maximumFractionDigits: 2 });
  const estimate = (key: typeof scenarios[number]) => {
    const row = artifact.scenarios[key];
    return <span className="num"><strong>{pct(row.precision_pct)}%</strong>{" "}
      <span className="text-[var(--muted)]">{t("study.forest.interval", { low: pct(row.ci_low), high: pct(row.ci_high) })}</span>
    </span>;
  };
  return <section className="panel min-w-0 space-y-3 p-3 sm:p-5" data-statistical-chart="precision-interval" aria-labelledby="precision-interval-heading">
    <header className="flex flex-wrap items-start justify-between gap-2">
      <h3 id="precision-interval-heading" className="font-serif text-lg font-semibold">{t("study.precisionChart.title")}</h3>
      <button type="button" className="btn-flat text-xs" aria-expanded={showTable} onClick={() => setShowTable(!showTable)}>
        {t(showTable ? "study.forest.showChart" : "study.forest.showTable")}
      </button>
    </header>
    <p className="text-xs leading-5 text-[var(--muted)]">{t("study.precisionChart.scope", { sample: formatNumber(artifact.sample_size) })}</p>
    {showTable ? <table className="w-full table-fixed text-left text-xs" data-chart-table="true">
      <caption className="sr-only">{t("study.precisionChart.title")}</caption>
      <thead><tr className="border-b border-[var(--hairline-strong)]">
        <th className="w-[55%] p-1">{t("study.precisionChart.scenario")}</th>
        <th className="p-1">{t("study.precisionChart.title")}</th>
      </tr></thead>
      <tbody>{scenarios.map(key => <tr key={key} className="border-b border-[var(--hairline)]">
        <th scope="row" className="break-words p-1 font-medium">{t(`study.precisionChart.${key}`)}</th>
        <td className="break-words p-1">{estimate(key)}</td>
      </tr>)}</tbody>
    </table> : <div className="min-w-0 space-y-2" data-chart-content="true">
      {scenarios.map(key => {
        const row = artifact.scenarios[key];
        return <div key={key} data-precision-scenario={key}>
          <div className="flex flex-wrap items-baseline justify-between gap-x-2 text-xs">
            <span className="font-medium">{t(`study.precisionChart.${key}`)}</span>{estimate(key)}
          </div>
          <svg width="100%" height="18" className="block" aria-hidden="true">
            <line x1="0%" x2="100%" y1="9" y2="9" stroke="var(--hairline)" />
            {[0, 100].map(end => <line key={end} x1={`${end}%`} x2={`${end}%`} y1="0" y2="18" stroke="var(--muted)" />)}
            <line x1={`${row.ci_low}%`} x2={`${row.ci_high}%`} y1="9" y2="9" stroke="var(--aqua-deep)" strokeWidth="2" />
            {[row.ci_low, row.ci_high].map((end, index) => <line key={index} x1={`${end}%`} x2={`${end}%`} y1="4" y2="14" stroke="var(--aqua-deep)" />)}
            <circle cx={`${row.precision_pct}%`} cy="9" r="4" fill="var(--aqua-deep)" />
          </svg>
        </div>;
      })}
      <div className="flex justify-between text-xs text-[var(--muted)]" aria-hidden="true">
        {[0, 50, 100].map(tick => <span key={tick} className="num">{formatNumber(tick)}%</span>)}
      </div>
    </div>}
    <p className="text-xs leading-5 text-[var(--muted)]">{t("study.precisionChart.note", { strata: formatNumber(sampleDesign.strata.length) })}</p>
  </section>;
}
