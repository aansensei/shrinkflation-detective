"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/i18n/context";
import { loadForecastDistribution, type DistributionBin, type ForecastDistribution } from "@/lib/forecastDistribution";
import type { HistoryCatalog } from "@/lib/priceHistory";

function BinPanel({ bins, marker, family }: {
  bins: DistributionBin[]; marker: number | null; family: "run" | "gap";
}) {
  const { t, formatNumber } = useI18n();
  const max = Math.max(...bins.map(bin => bin.count), 1);
  const ceiling = Math.ceil(Math.log10(1 + max));
  const ticks = [0, ...Array.from({ length: ceiling }, (_, index) => 10 ** (index + 1) - 1)];
  const scale = (count: number) => Math.log10(1 + count) / ceiling * 100;
  const label = (bin: DistributionBin) => bin.max_days === null
    ? t("real.distribution.more", { count: formatNumber(bin.min_days) })
    : bin.min_days === bin.max_days ? formatNumber(bin.min_days)
      : t("real.distribution.range", { low: formatNumber(bin.min_days), high: formatNumber(bin.max_days) });
  return <div className="min-w-0 space-y-2" data-distribution-panel={family}>
    <h4 className="text-sm font-semibold">{t(family === "run" ? "real.distribution.run" : "real.distribution.gap")}</h4>
    <p className="text-xs text-[var(--muted)]">{t(family === "run" ? "real.distribution.runUnit" : "real.distribution.gapUnit")}</p>
    {bins.map(bin => {
      const marked = marker !== null && marker >= bin.min_days && (bin.max_days === null || marker <= bin.max_days);
      return <div key={bin.min_days} className="space-y-0.5" data-distribution-bin={bin.min_days}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-2 text-xs">
          <span>{label(bin)} {marked && <strong className="text-[var(--aqua-deep)]">{t(family === "run" ? "real.distribution.maximum" : "real.distribution.median")}</strong>}</span>
          <span className="num font-semibold">{formatNumber(bin.count)}</span>
        </div>
        <svg width="100%" height="12" className="block" aria-hidden="true">
          <rect width="100%" height="12" fill="var(--surface-2)" />
          <rect width={scale(bin.count) + "%"} height="12" fill="var(--aqua-deep)" />
          {ticks.slice(1, -1).map(tick => <line key={tick} x1={scale(tick) + "%"} x2={scale(tick) + "%"} y1="0" y2="12" stroke="var(--muted)" strokeOpacity=".45" />)}
        </svg>
      </div>;
    })}
    <div className="relative h-5 text-xs text-[var(--muted)]">
      {[ticks[0], ticks[Math.floor(ticks.length / 2)], ticks.at(-1)!].filter((v, i, all) => all.indexOf(v) === i)
        .map(tick => <span key={tick} className="num absolute whitespace-nowrap"
          style={{ left: scale(tick) + "%", transform: tick === 0 ? undefined : tick === ticks.at(-1) ? "translateX(-100%)" : "translateX(-50%)" }}>
          {formatNumber(tick)}
        </span>)}
    </div>
    <p className="text-xs text-[var(--muted)]">{t("real.distribution.logScale")}</p>
  </div>;
}

export function ForecastDistributionChart({ catalog }: { catalog: HistoryCatalog }) {
  const { t, formatNumber } = useI18n();
  const [data, setData] = useState<ForecastDistribution | null>(null);
  const [failed, setFailed] = useState(false);
  const [showTable, setShowTable] = useState(false);
  useEffect(() => {
    let active = true;
    loadForecastDistribution(catalog).then(value => { if (active) setData(value); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [catalog]);
  if (!data) return failed ? <p role="status" className="text-xs text-[var(--muted)]">{t("real.distribution.unavailable")}</p> : null;
  const display = (value: number | null) => value === null ? t("study.notAvailable") : formatNumber(value, { maximumFractionDigits: 1 });
  const runScale = Math.max(data.required_run_days, data.observed_max_run_days ?? 0);
  const runMarker = data.observed_max_run_days === null ? null : data.observed_max_run_days / runScale * 100;
  return <section className="panel min-w-0 space-y-3 p-3 sm:p-5" data-statistical-chart="distribution" aria-labelledby="distribution-heading">
    <header className="flex flex-wrap items-start justify-between gap-2">
      <h3 id="distribution-heading" className="font-serif text-lg font-semibold">{t("real.distribution.title")}</h3>
      <button type="button" className="btn-flat text-xs" aria-expanded={showTable} onClick={() => setShowTable(!showTable)}>
        {t(showTable ? "study.forest.showChart" : "study.forest.showTable")}
      </button>
    </header>
    <p className="text-xs leading-5 text-[var(--muted)]">{t("real.distribution.scope")}</p>
    <div className="space-y-1">
      <p className="text-xs font-medium">{t("real.distribution.threshold", { observed: display(data.observed_max_run_days), required: formatNumber(data.required_run_days) })}</p>
      <svg width="100%" height="20" className="block" aria-hidden="true" data-run-threshold="true">
        <rect y="8" width="100%" height="4" fill="var(--hairline-strong)" />
        {runMarker !== null && <circle cx={runMarker + "%"} cy="10" r="4" fill="var(--aqua-deep)" />}
        <line x1={Math.min(99.7, data.required_run_days / runScale * 100) + "%"} x2={Math.min(99.7, data.required_run_days / runScale * 100) + "%"} y1="0" y2="20" stroke="var(--warn)" strokeWidth="3" />
      </svg>
      <p className="text-xs text-[var(--muted)]">{t("real.distribution.medianValue", { days: display(data.median_gap_days) })}</p>
    </div>
    {showTable ? <table className="w-full table-fixed text-left text-xs" data-chart-table="true">
      <caption className="sr-only">{t("real.distribution.title")}</caption>
      <thead><tr><th className="w-[42%] p-1">{t("real.distribution.measure")}</th><th className="p-1">{t("real.distribution.days")}</th><th className="p-1">{t("study.coverage.count")}</th></tr></thead>
      <tbody>{(["run", "gap"] as const).flatMap(family => (family === "run" ? data.longest_run_bins : data.gap_bins).map(bin =>
        <tr key={family + bin.min_days} className="border-t border-[var(--hairline)]" align-top>
          <th scope="row" className="break-words p-1 font-medium">{t(family === "run" ? "real.distribution.run" : "real.distribution.gap")}</th>
          <td className="num break-words p-1">{bin.max_days === null ? t("real.distribution.more", { count: formatNumber(bin.min_days) })
            : bin.min_days === bin.max_days ? formatNumber(bin.min_days)
              : t("real.distribution.range", { low: formatNumber(bin.min_days), high: formatNumber(bin.max_days) })}</td>
          <td className="num p-1">{formatNumber(bin.count)}</td>
        </tr>))}</tbody>
    </table> : <div className="grid min-w-0 items-start gap-4 lg:grid-cols-2" data-chart-content="true">
      <BinPanel bins={data.longest_run_bins} marker={data.observed_max_run_days} family="run" />
      <BinPanel bins={data.gap_bins} marker={data.median_gap_days} family="gap" />
    </div>}
    <p className="border-t border-[var(--hairline)] pt-2 text-xs leading-5 text-[var(--muted)]">{t("real.distribution.note")}</p>
  </section>;
}
