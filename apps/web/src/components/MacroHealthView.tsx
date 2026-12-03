"use client";

import { useI18n } from "@/i18n/context";

import { LocalizedLink as Link } from "@/i18n/LocalizedLink";
import type { ReactNode } from "react";
import type { EChartsOption } from "echarts";
import { FreshnessChip } from "@/components/FreshnessChip";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { Icon } from "@/components/Icon";
import { type ChartThemeTokens, EChartBox } from "@/components/charts/EChartBox";
import type { MacroHealthResponse } from "@/lib/types";

interface MacroHealthViewProps {
  data: MacroHealthResponse;
  measured: ReactNode;
}

function getDriftMeta(status: MacroHealthResponse["mlops"]["drift_status"]) {
  if (status === "stable") {
    return {
      icon: "check" as const,
      label: "Stable",
      badgeClass: "border-[var(--hairline-strong)] bg-[var(--surface-2)] text-[var(--aqua-deep)]",
    };
  }
  if (status === "watch") {
    return {
      icon: "clock" as const,
      label: "Watch",
      badgeClass: "border-[var(--warn)]/40 bg-[var(--surface)] text-[var(--warn)]",
    };
  }
  return {
    icon: "alert" as const,
    label: "Drift detected",
    badgeClass: "border-[var(--alert)]/40 bg-[var(--surface)] text-[var(--alert)]",
  };
}

function clampPct(value: number): number {
  return Math.max(0, Math.min(100, value));
}

export function MacroHealthView({ data, measured }: MacroHealthViewProps) {
  const { t: translate, tRich, formatUtcTimestamp } = useI18n();
  const { series, mlops } = data;
  const driftMeta = getDriftMeta(mlops.drift_status);

  const buildChartOption = (theme: ChartThemeTokens): EChartsOption => {
    const ppiColor = theme.mode === "light" ? "#1D7872" : theme.sea;

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: theme.surface,
        borderColor: theme.hairlineStrong,
        borderWidth: 1,
        textStyle: { color: theme.ink, fontSize: 12 },
      },
      legend: {
        top: 0,
        left: 0,
        type: "scroll",
        itemGap: 14,
        textStyle: { color: theme.muted, fontSize: 11 },
        data: [
          translate("macro.legend.realShelf"),
          translate("macro.legend.ppi"),
          translate("macro.legend.cpi"),
        ],
      },
      grid: { left: 44, right: 16, top: 40, bottom: 28 },
      xAxis: {
        type: "category",
        data: series.map((s) => s.month),
        axisLine: { lineStyle: { color: theme.hairline } },
        axisLabel: { color: theme.muted, fontSize: 11 },
      },
      yAxis: {
        type: "value",
        splitLine: { lineStyle: { color: theme.gridLine } },
        axisLabel: { color: theme.muted, fontSize: 11, formatter: "{value}%" },
      },
      series: [
        {
          name: translate("macro.legend.realShelf"),
          type: "line",
          data: series.map((s) => s.real_shelf_inflation_yoy),
          lineStyle: { color: theme.alert, width: 2.5 },
          itemStyle: { color: theme.alert },
          symbolSize: 6,
        },
        {
          name: translate("macro.legend.ppi"),
          type: "line",
          data: series.map((s) => s.ppi_finished_yoy),
          lineStyle: { color: ppiColor, width: 2, type: "dashed" },
          itemStyle: { color: ppiColor },
          symbolSize: 5,
        },
        {
          name: translate("macro.legend.cpi"),
          type: "line",
          data: series.map((s) => s.cpi_food_yoy),
          lineStyle: { color: theme.aquaDeep, width: 2 },
          itemStyle: { color: theme.aquaDeep },
          symbolSize: 6,
        },
      ],
    };
  };

  const lowPct = clampPct(mlops.wilson_ci_low_pct);
  const highPct = clampPct(mlops.wilson_ci_high_pct);
  const observedPct = clampPct(mlops.cqr_coverage_pct);
  const targetPct = clampPct(mlops.target_coverage_pct);
  const formattedTrainTime = formatUtcTimestamp(mlops.last_trained_utc);

  const chartTitle = data.is_sample
    ? translate("macro.chartTitleSample")
    : translate("macro.chartTitleLive");

  const chartSource = data.is_sample
    ? translate("macro.chartSourceSample")
    : translate("macro.chartSourceLive");

  const calibrationRows = [
    { metric: translate("macro.metric.modelVersion"), value: mlops.model_version },
    { metric: translate("macro.metric.pinballLoss"), value: mlops.pinball_loss_mean.toFixed(4) },
    {
      metric: `Observed coverage (target ${mlops.target_coverage_pct.toFixed(0)}%)`,
      value: `${mlops.cqr_coverage_pct.toFixed(1)}%`,
    },
    {
      metric: translate("macro.metric.wilsonCi"),
      value: `[${mlops.wilson_ci_low_pct.toFixed(1)}%, ${mlops.wilson_ci_high_pct.toFixed(1)}%]`,
    },
    { metric: translate("macro.metric.driftStatus"), value: translate(mlops.drift_status === "stable" ? "macro.drift.stable" : mlops.drift_status === "watch" ? "macro.drift.watch" : "macro.drift.drift_detected") },
    { metric: translate("macro.metric.lastTrained"), value: formattedTrainTime },
  ];

  return (
    <div className="space-y-6">
      <header id="macro-overview" className="border-b border-[var(--hairline)] pb-6">
        <nav aria-label={translate("nav.breadcrumbAria")} className="flex flex-wrap items-center gap-1.5 text-xs text-[var(--muted)]">
          <Link
            href="/"
            className="inline-flex min-h-[44px] -my-3 items-center px-1 text-[var(--aqua-deep)] underline-offset-4 hover:underline"
          >
            {translate("nav.story")}
          </Link>
          <span aria-hidden="true">/</span>
          <span className="text-[var(--ink)]">{translate("macro.breadcrumb")}</span>
        </nav>

        <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <h1 className="font-serif text-2xl font-semibold leading-tight text-[var(--ink)] sm:text-3xl">
              {translate("macro.heading")}
            </h1>
            <p className="mt-3 max-w-[68ch] text-sm leading-6 text-[var(--muted)] sm:text-base">
              {tRich("macro.lead", {cpiCode: "CUSR0000SAF11", ppiCode: "WPSFD49207", cqr: <GlossaryTerm term="CQR" />})}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {data.is_sample ? (
              <span className="inline-flex items-center gap-1.5 rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-2.5 py-1 text-xs font-medium text-[var(--aqua-deep)]">
                <Icon name="info" size={14} />
                <span>{translate("sampleBanner.collapsedLabel")}</span>
              </span>
            ) : null}
            <FreshnessChip freshness={data.freshness} />
          </div>
        </div>

        {data.is_sample ? (
          <p
            role="status"
            className="panel-tint mt-4 px-3.5 py-2.5 text-xs leading-5 text-[var(--ink)]"
          >
            {translate("macro.sampleBanner")}
          </p>
        ) : null}
      </header>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div id="macro-chart" className="min-w-0 lg:col-span-8">
          <EChartBox
            title={chartTitle}
            source={chartSource}
            option={buildChartOption}
            height={320}
            tableColumns={[
              { key: "month", label: translate("macro.table.month") },
              { key: "cpi", label: translate("macro.table.cpi"), numeric: true },
              { key: "ppi", label: translate("macro.table.ppi"), numeric: true },
              { key: "shelf", label: translate("macro.table.shelf"), numeric: true },
            ]}
            tableRows={series.map((row) => ({
              month: row.month,
              cpi: `${row.cpi_food_yoy.toFixed(1)}%`,
              ppi: `${row.ppi_finished_yoy.toFixed(1)}%`,
              shelf: `${row.real_shelf_inflation_yoy.toFixed(1)}%`,
            }))}
          />
        </div>

        <aside id="macro-calibration" className="panel min-w-0 p-4 sm:p-5 lg:col-span-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--hairline)] pb-3">
            <h2 className="text-base font-medium text-[var(--ink)]">{translate("macro.asideHeading")}</h2>
            <span
              className={`inline-flex items-center gap-1.5 rounded-[2px] border px-2 py-0.5 text-xs font-medium ${driftMeta.badgeClass}`}
            >
              <Icon name={driftMeta.icon} size={14} />
              <span>{translate(mlops.drift_status === "stable" ? "macro.drift.stable" : mlops.drift_status === "watch" ? "macro.drift.watch" : "macro.drift.drift_detected")}</span>
            </span>
          </div>

          <p className="mt-3 text-xs leading-5 text-[var(--muted)]">
            {tRich("macro.asideLead", {p10: <GlossaryTerm term="P10" />, p90: <GlossaryTerm term="P90" />, targetPct: mlops.target_coverage_pct.toFixed(0) + "%"})}
          </p>

          <div className="mt-4 rounded-[2px] border border-[var(--hairline)] bg-[var(--bg)] p-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs">
              <span className="font-medium text-[var(--ink)]">
                {tRich("macro.observedCoverage", {cqr: <GlossaryTerm term="CQR" />})}
              </span>
              <span className="num text-base font-semibold text-[var(--aqua-deep)]">
                {mlops.cqr_coverage_pct.toFixed(1)}%
              </span>
            </div>

            <div
              className="relative mt-3 h-5 w-full rounded-[2px] border border-[var(--hairline)] bg-[var(--surface)]"
              role="img"
              aria-label={`Observed coverage ${mlops.cqr_coverage_pct.toFixed(1)}%, target ${mlops.target_coverage_pct.toFixed(0)}%, 95% Wilson interval ${mlops.wilson_ci_low_pct.toFixed(1)}% to ${mlops.wilson_ci_high_pct.toFixed(1)}%`}
            >
              <div
                className="absolute inset-y-0 border-x border-[var(--aqua-deep)] bg-[var(--surface-2)]"
                style={{
                  left: `${lowPct}%`,
                  width: `${Math.max(2, highPct - lowPct)}%`,
                }}
              />
              <div
                className="absolute inset-y-0 w-0.5 bg-[var(--muted)]"
                style={{ left: `${targetPct}%` }}
                title={`Target ${mlops.target_coverage_pct.toFixed(0)}%`}
              />
              <div
                className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-[var(--surface)] bg-[var(--aqua-deep)]"
                style={{ left: `${observedPct}%` }}
                title={`Observed ${mlops.cqr_coverage_pct.toFixed(1)}%`}
              />
            </div>

            <div className="num mt-1.5 flex items-center justify-between text-xs text-[var(--muted)]">
              <span>0%</span>
              <span>{translate("macro.targetLabel", { target: mlops.target_coverage_pct.toFixed(0) })}</span>
              <span>100%</span>
            </div>
          </div>

          <div className="mt-4 overflow-x-auto rounded-[2px] border border-[var(--hairline)]">
            <table className="w-full border-collapse text-left text-xs">
              <caption className="sr-only">{translate("macro.tableCaption")}</caption>
              <thead>
                <tr className="border-b border-[var(--hairline)] bg-[var(--surface-2)] text-[var(--muted)]">
                  <th scope="col" className="px-3 py-2 font-medium">
                    {translate("macro.col.metric")}
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    {translate("macro.col.value")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {calibrationRows.map((row) => (
                  <tr
                    key={row.metric}
                    className="border-b border-[var(--hairline)] odd:bg-[var(--surface)] even:bg-[var(--bg)] last:border-b-0"
                  >
                    <td className="px-3 py-2 text-[var(--muted)]">{row.metric}</td>
                    <td className="num px-3 py-2 text-right text-[var(--ink)]">{row.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </aside>
      </div>

      {measured}

      <nav
        aria-label={translate("nav.nextStepAria")}
        className="flex flex-wrap items-center gap-3 border-t border-[var(--hairline)] pt-6"
      >
        <Link href="/history" className="btn-flat btn-accent">
          <span>{translate("macro.ctaHistory")}</span>
          <Icon name="arrowRight" size={16} />
        </Link>
        <Link href="/about" className="btn-flat">
          <span>{translate("play.ctaMethod")}</span>
          <Icon name="arrowRight" size={16} />
        </Link>
      </nav>
    </div>
  );
}
