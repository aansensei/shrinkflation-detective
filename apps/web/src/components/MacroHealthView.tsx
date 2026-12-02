"use client";

import type { EChartsOption } from "echarts";
import { EChartBox } from "@/components/charts/EChartBox";
import { FreshnessChip } from "@/components/FreshnessChip";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { Icon } from "@/components/Icon";
import type { MacroHealthResponse } from "@/lib/types";

interface MacroHealthViewProps {
  data: MacroHealthResponse;
}

export function MacroHealthView({ data }: MacroHealthViewProps) {
  const { series, mlops } = data;

  const option: EChartsOption = {
    backgroundColor: "transparent",
    animationDuration: 300,
    tooltip: {
      trigger: "axis",
      backgroundColor: "#070B0C",
      borderColor: "rgba(127, 255, 212, 0.25)",
      textStyle: { color: "#F0FDF9", fontSize: 12 },
    },
    legend: {
      top: 0,
      textStyle: { color: "#8CA39E", fontSize: 11 },
      data: ["Real Shelf Inflation (YoY %)", "Finished Goods PPI (YoY %)", "Food at Home CPI (YoY %)"],
    },
    grid: { left: 48, right: 20, top: 36, bottom: 28 },
    xAxis: {
      type: "category",
      data: series.map((s) => s.month),
      axisLine: { lineStyle: { color: "rgba(127, 255, 212, 0.16)" } },
      axisLabel: { color: "#8CA39E", fontSize: 11 },
    },
    yAxis: {
      type: "value",
      splitLine: { lineStyle: { color: "rgba(127, 255, 212, 0.08)" } },
      axisLabel: { color: "#8CA39E", fontSize: 11, formatter: "{value}%" },
    },
    series: [
      {
        name: "Real Shelf Inflation (YoY %)",
        type: "line",
        data: series.map((s) => s.real_shelf_inflation_yoy),
        lineStyle: { color: "#FF5A5F", width: 2.5 },
        itemStyle: { color: "#FF5A5F" },
      },
      {
        name: "Finished Goods PPI (YoY %)",
        type: "line",
        data: series.map((s) => s.ppi_finished_yoy),
        lineStyle: { color: "#38B2AC", width: 2, type: "dashed" },
        itemStyle: { color: "#38B2AC" },
      },
      {
        name: "Food at Home CPI (YoY %)",
        type: "line",
        data: series.map((s) => s.cpi_food_yoy),
        lineStyle: { color: "#7FFFD4", width: 2 },
        itemStyle: { color: "#7FFFD4" },
      },
    ],
  };

  const driftColor =
    mlops.drift_status === "stable"
      ? "text-[var(--accent)] border-[var(--border-strong)]"
      : mlops.drift_status === "watch"
        ? "text-[#F6AD55] border-[#F6AD55]/40"
        : "text-[var(--alert)] border-[var(--alert)]/40";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-[var(--text)]">
            Macro CPI vs Real Shelf Inflation and MLOps Health
          </h1>
          <p className="mt-1 text-xs text-[var(--text-muted)]">
            Compares point-in-time FRED CPI (<code className="num">CUSR0000SAF11</code>) and PPI (
            <code className="num">WPSFD49207</code>) from Macro Event Lab against unit-adjusted shelf
            inflation, alongside <GlossaryTerm term="CQR" /> coverage and drift checks.
          </p>
        </div>
        <FreshnessChip freshness={data.freshness} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <EChartBox
            title="Unit-adjusted shelf inflation outpaces official Food at Home CPI across the six-month sample window"
            source="Sample Macro Bridge series (FRED CUSR0000SAF11, WPSFD49207) and sample shelf index"
            option={option}
            height={310}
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

        <aside className="panel p-4 lg:col-span-4">
          <div className="flex items-center justify-between border-b border-[var(--border)] pb-3">
            <h2 className="text-sm font-semibold text-[var(--text)]">MLOps Model Health</h2>
            <span className={`inline-flex items-center gap-1 rounded-[2px] border px-2 py-0.5 text-xs ${driftColor}`}>
              <Icon name={mlops.drift_status === "stable" ? "check" : "alert"} size={16} />
              <span className="capitalize">{mlops.drift_status.replace("_", " ")}</span>
            </span>
          </div>

          <dl className="mt-4 space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-[var(--border)] pb-2">
              <dt className="text-[var(--text-muted)]">MLflow Model Version</dt>
              <dd className="num text-[var(--text)]">{mlops.model_version}</dd>
            </div>
            <div className="flex items-center justify-between border-b border-[var(--border)] pb-2">
              <dt className="text-[var(--text-muted)]">Mean Pinball Loss</dt>
              <dd className="num text-sm font-semibold text-[var(--accent)]">
                {mlops.pinball_loss_mean.toFixed(4)}
              </dd>
            </div>
            <div className="flex items-center justify-between border-b border-[var(--border)] pb-2">
              <dt className="text-[var(--text-muted)]">
                <GlossaryTerm term="CQR" /> Coverage (Target {mlops.target_coverage_pct.toFixed(0)}%)
              </dt>
              <dd className="num text-sm font-semibold text-[var(--accent)]">
                {mlops.cqr_coverage_pct.toFixed(1)}%
              </dd>
            </div>
            <div className="flex items-center justify-between border-b border-[var(--border)] pb-2">
              <dt className="text-[var(--text-muted)]">95% Wilson Interval</dt>
              <dd className="num text-[var(--text)]">
                [{mlops.wilson_ci_low_pct.toFixed(1)}%, {mlops.wilson_ci_high_pct.toFixed(1)}%]
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-[var(--text-muted)]">Last Trained (UTC)</dt>
              <dd className="num text-[var(--text-muted)]">
                {mlops.last_trained_utc.slice(0, 16).replace("T", " ")}
              </dd>
            </div>
          </dl>
        </aside>
      </div>
    </div>
  );
}
