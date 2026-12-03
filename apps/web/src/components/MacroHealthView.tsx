"use client";

import Link from "next/link";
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
          "Real Shelf Inflation (YoY %)",
          "Finished Goods PPI (YoY %)",
          "Food at Home CPI (YoY %)",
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
          name: "Real Shelf Inflation (YoY %)",
          type: "line",
          data: series.map((s) => s.real_shelf_inflation_yoy),
          lineStyle: { color: theme.alert, width: 2.5 },
          itemStyle: { color: theme.alert },
          symbolSize: 6,
        },
        {
          name: "Finished Goods PPI (YoY %)",
          type: "line",
          data: series.map((s) => s.ppi_finished_yoy),
          lineStyle: { color: ppiColor, width: 2, type: "dashed" },
          itemStyle: { color: ppiColor },
          symbolSize: 5,
        },
        {
          name: "Food at Home CPI (YoY %)",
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
  const formattedTrainTime = mlops.last_trained_utc.slice(0, 16).replace("T", " ") + " UTC";

  const chartTitle = data.is_sample
    ? "Sample unit-adjusted shelf inflation climbs faster than Food at Home CPI over six months"
    : "Unit-adjusted shelf inflation outpaces official Food at Home CPI over the observed window";

  const chartSource = data.is_sample
    ? "Deterministic sample Macro Bridge series (modeled after FRED CUSR0000SAF11 and WPSFD49207)"
    : "FRED CUSR0000SAF11 (Food at Home CPI), WPSFD49207 (Finished Goods PPI), and observed shelf index";

  const calibrationRows = [
    { metric: "Model version", value: mlops.model_version },
    { metric: "Mean pinball loss", value: mlops.pinball_loss_mean.toFixed(4) },
    {
      metric: `Observed coverage (target ${mlops.target_coverage_pct.toFixed(0)}%)`,
      value: `${mlops.cqr_coverage_pct.toFixed(1)}%`,
    },
    {
      metric: "95% Wilson coverage interval",
      value: `[${mlops.wilson_ci_low_pct.toFixed(1)}%, ${mlops.wilson_ci_high_pct.toFixed(1)}%]`,
    },
    { metric: "Drift status", value: driftMeta.label },
    { metric: "Last trained", value: formattedTrainTime },
  ];

  return (
    <div className="space-y-6">
      <header id="macro-overview" className="border-b border-[var(--hairline)] pb-6">
        <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-1.5 text-xs text-[var(--muted)]">
          <Link
            href="/"
            className="inline-flex min-h-[44px] -my-3 items-center px-1 text-[var(--aqua-deep)] underline-offset-4 hover:underline"
          >
            Story
          </Link>
          <span aria-hidden="true">/</span>
          <span className="text-[var(--ink)]">Macro and MLOps</span>
        </nav>

        <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <h1 className="font-serif text-2xl font-semibold leading-tight text-[var(--ink)] sm:text-3xl">
              How does shelf unit inflation compare with CPI, and is the model calibrated?
            </h1>
            <p className="mt-3 max-w-[68ch] text-sm leading-6 text-[var(--muted)] sm:text-base">
              Compares point-in-time FRED Food at Home CPI (
              <code className="num text-xs text-[var(--ink)]">CUSR0000SAF11</code>) and Finished
              Goods PPI (<code className="num text-xs text-[var(--ink)]">WPSFD49207</code>)
              against unit-adjusted shelf inflation, alongside <GlossaryTerm term="CQR" />{" "}
              forecast coverage and drift checks.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {data.is_sample ? (
              <span className="inline-flex items-center gap-1.5 rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-2.5 py-1 text-xs font-medium text-[var(--aqua-deep)]">
                <Icon name="info" size={14} />
                <span>Sample data</span>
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
            <strong className="font-semibold text-[var(--aqua-deep)]">Sample preview:</strong>{" "}
            The Macro Bridge series and model calibration numbers below are deterministic sample
            data for illustration, not live retail or FRED measurements.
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
              { key: "month", label: "Month" },
              { key: "cpi", label: "Food CPI YoY", numeric: true },
              { key: "ppi", label: "Finished PPI YoY", numeric: true },
              { key: "shelf", label: "Real Shelf YoY", numeric: true },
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
            <h2 className="text-base font-medium text-[var(--ink)]">Model calibration and drift</h2>
            <span
              className={`inline-flex items-center gap-1.5 rounded-[2px] border px-2 py-0.5 text-xs font-medium ${driftMeta.badgeClass}`}
            >
              <Icon name={driftMeta.icon} size={14} />
              <span>{driftMeta.label}</span>
            </span>
          </div>

          <p className="mt-3 text-xs leading-5 text-[var(--muted)]">
            Holdout check verifying whether the <GlossaryTerm term="P10" /> to{" "}
            <GlossaryTerm term="P90" /> forecast band captures{" "}
            <span className="num text-[var(--ink)]">{mlops.target_coverage_pct.toFixed(0)}%</span>{" "}
            of future unit prices within a 95% Wilson score interval.
          </p>

          <div className="mt-4 rounded-[2px] border border-[var(--hairline)] bg-[var(--bg)] p-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs">
              <span className="font-medium text-[var(--ink)]">
                Observed <GlossaryTerm term="CQR" /> coverage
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
              <span>Target {mlops.target_coverage_pct.toFixed(0)}%</span>
              <span>100%</span>
            </div>
          </div>

          <div className="mt-4 overflow-x-auto rounded-[2px] border border-[var(--hairline)]">
            <table className="w-full border-collapse text-left text-xs">
              <caption className="sr-only">Model calibration and drift summary</caption>
              <thead>
                <tr className="border-b border-[var(--hairline)] bg-[var(--surface-2)] text-[var(--muted)]">
                  <th scope="col" className="px-3 py-2 font-medium">
                    Metric
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">
                    Value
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
        aria-label="Next step"
        className="flex flex-wrap items-center gap-3 border-t border-[var(--hairline)] pt-6"
      >
        <Link href="/history" className="btn-flat btn-accent">
          <span>Check collection history</span>
          <Icon name="arrowRight" size={16} />
        </Link>
        <Link href="/about" className="btn-flat">
          <span>Read the method</span>
          <Icon name="arrowRight" size={16} />
        </Link>
      </nav>
    </div>
  );
}
