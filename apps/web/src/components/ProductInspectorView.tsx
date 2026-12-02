"use client";

import Link from "next/link";
import type { EChartsOption } from "echarts";
import { EChartBox } from "@/components/charts/EChartBox";
import { FreshnessChip } from "@/components/FreshnessChip";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { Icon } from "@/components/Icon";
import type { ProductInspectorResponse } from "@/lib/types";

interface ProductInspectorViewProps {
  data: ProductInspectorResponse;
}

export function ProductInspectorView({ data }: ProductInspectorViewProps) {
  const { product, history, forecast_14d, shap } = data;

  const allDates = [...history.map((h) => h.date), ...forecast_14d.map((f) => f.date)];
  const historySeries: Array<number | null> = [
    ...history.map((h) => h.unit_price),
    ...forecast_14d.map(() => null),
  ];
  const lastHistVal = history[history.length - 1]?.unit_price ?? null;
  const p50Series: Array<number | null> = [
    ...history.slice(0, -1).map(() => null),
    lastHistVal,
    ...forecast_14d.map((f) => f.p50),
  ];
  const p10Series: Array<number | null> = [
    ...history.map(() => null),
    ...forecast_14d.map((f) => f.p10),
  ];
  const bandSpread: Array<number | null> = [
    ...history.map(() => null),
    ...forecast_14d.map((f) => Number((f.p90 - f.p10).toFixed(4))),
  ];

  const fanOption: EChartsOption = {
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
      data: ["Observed", "P50 Forecast", "P10 to P90 Band"],
    },
    grid: { left: 56, right: 20, top: 34, bottom: 28 },
    xAxis: {
      type: "category",
      data: allDates,
      axisLine: { lineStyle: { color: "rgba(127, 255, 212, 0.16)" } },
      axisLabel: { color: "#8CA39E", fontSize: 11 },
    },
    yAxis: {
      type: "value",
      scale: true,
      splitLine: { lineStyle: { color: "rgba(127, 255, 212, 0.08)" } },
      axisLabel: { color: "#8CA39E", fontSize: 11, formatter: "${value}" },
    },
    series: [
      {
        name: "P10 Base",
        type: "line",
        stack: "cqrBand",
        data: p10Series,
        lineStyle: { opacity: 0 },
        symbol: "none",
        silent: true,
      },
      {
        name: "P10 to P90 Band",
        type: "line",
        stack: "cqrBand",
        data: bandSpread,
        lineStyle: { opacity: 0 },
        areaStyle: { color: "rgba(56, 178, 172, 0.15)" },
        symbol: "none",
      },
      {
        name: "Observed",
        type: "line",
        data: historySeries,
        lineStyle: { color: "#F0FDF9", width: 2 },
        itemStyle: { color: "#F0FDF9" },
        symbolSize: 5,
      },
      {
        name: "P50 Forecast",
        type: "line",
        data: p50Series,
        lineStyle: { color: "#7FFFD4", width: 2, type: "dashed" },
        itemStyle: { color: "#7FFFD4" },
        symbolSize: 5,
      },
    ],
  };

  const shapOption: EChartsOption = {
    backgroundColor: "transparent",
    animationDuration: 300,
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      backgroundColor: "#070B0C",
      borderColor: "rgba(127, 255, 212, 0.25)",
      textStyle: { color: "#F0FDF9", fontSize: 12 },
    },
    grid: { left: 168, right: 28, top: 12, bottom: 28 },
    xAxis: {
      type: "value",
      splitLine: { lineStyle: { color: "rgba(127, 255, 212, 0.08)" } },
      axisLabel: { color: "#8CA39E", fontSize: 11, formatter: "${value}" },
    },
    yAxis: {
      type: "category",
      data: ["Retailer Repricing", "Macro Cost Push", "Package Shrinkage"],
      axisLine: { lineStyle: { color: "rgba(127, 255, 212, 0.16)" } },
      axisLabel: { color: "#F0FDF9", fontSize: 11 },
    },
    series: [
      {
        type: "bar",
        barWidth: 20,
        data: [
          { value: shap.retailer_repricing, itemStyle: { color: "#38B2AC" } },
          { value: shap.macro_cost_push, itemStyle: { color: "#7FFFD4" } },
          { value: shap.package_shrinkage, itemStyle: { color: "#FF5A5F" } },
        ],
      },
    ],
  };

  const isWait = data.verdict === "WAIT";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            href="/"
            className="inline-flex items-center gap-1 text-xs text-[var(--text-muted)] hover:text-[var(--accent)]"
          >
            <Icon name="arrowLeft" size={16} />
            <span>Back to Wall of Shame</span>
          </Link>
          <h1 className="mt-1 text-lg font-semibold text-[var(--text)]">{product.name}</h1>
          <p className="text-xs text-[var(--text-muted)]">
            {product.brand} at {product.retailer} ({product.category}). Size shifted from{" "}
            <span className="num text-[var(--text)]">{product.old_size}</span> to{" "}
            <span className="num text-[var(--alert)]">{product.new_size}</span>.
          </p>
        </div>
        <FreshnessChip freshness={data.freshness} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="panel p-4 lg:col-span-4">
          <div className="flex items-center justify-between">
            <span className="text-xs uppercase tracking-wider text-[var(--text-muted)]">
              14-Day Guidance
            </span>
            <span
              className={`inline-flex items-center gap-1 rounded-[2px] border px-2 py-0.5 text-xs font-semibold ${
                isWait
                  ? "border-[var(--alert)]/50 text-[var(--alert)]"
                  : "border-[var(--accent)]/60 text-[var(--accent)]"
              }`}
            >
              <Icon name={isWait ? "clock" : "check"} size={16} />
              <span>{data.verdict}</span>
            </span>
          </div>

          <dl className="mt-4 space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-[var(--border)] pb-2">
              <dt className="text-[var(--text-muted)]">Current Unit Price</dt>
              <dd className="num text-sm font-semibold text-[var(--text)]">
                ${product.unit_price_display.toFixed(4)} {product.unit_label}
              </dd>
            </div>
            <div className="flex items-center justify-between border-b border-[var(--border)] pb-2">
              <dt className="text-[var(--text-muted)]">14-Day Drop Probability</dt>
              <dd className="num text-sm font-semibold text-[var(--accent)]">
                {(data.drop_probability * 100).toFixed(0)}%
              </dd>
            </div>
            <div className="flex items-center justify-between border-b border-[var(--border)] pb-2">
              <dt className="text-[var(--text-muted)]">Expected Savings if Waiting</dt>
              <dd className="num text-sm font-semibold text-[var(--accent)]">
                {data.expected_savings_pct.toFixed(1)}%
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-[var(--text-muted)]">
                Calibration Method (<GlossaryTerm term="CQR" />)
              </dt>
              <dd className="num text-xs text-[var(--text)]">
                <GlossaryTerm term="P10" /> / <GlossaryTerm term="P50" /> / <GlossaryTerm term="P90" />
              </dd>
            </div>
          </dl>
        </div>

        <div className="lg:col-span-8">
          <EChartBox
            title={`Unit price stepped up after package shrinkage and sits near the top of its 14-day conformal band (${product.unit_label})`}
            source="Fictional seeded sample series (mirrors Cassandra + Conformalized Quantile LightGBM contract)"
            option={fanOption}
            height={280}
            tableColumns={[
              { key: "date", label: "Date" },
              { key: "observed", label: "Observed", numeric: true },
              { key: "p10", label: "P10", numeric: true },
              { key: "p50", label: "P50", numeric: true },
              { key: "p90", label: "P90", numeric: true },
            ]}
            tableRows={[
              ...history.map((h) => ({
                date: h.date,
                observed: `$${h.unit_price.toFixed(4)}`,
                p10: "n/a",
                p50: "n/a",
                p90: "n/a",
              })),
              ...forecast_14d.map((f) => ({
                date: f.date,
                observed: "n/a",
                p10: `$${f.p10.toFixed(4)}`,
                p50: `$${f.p50.toFixed(4)}`,
                p90: `$${f.p90.toFixed(4)}`,
              })),
            ]}
          />
        </div>
      </div>

      <EChartBox
        title={`Package shrinkage accounts for the largest positive TreeSHAP contribution above the $${shap.base_value.toFixed(4)} baseline`}
        source="Sample TreeSHAP decomposition (Macro Cost Push, Package Shrinkage, Retailer Repricing)"
        option={shapOption}
        height={220}
        tableColumns={[
          { key: "driver", label: "Driver Group" },
          { key: "impact", label: `SHAP Impact (${product.unit_label})`, numeric: true },
        ]}
        tableRows={[
          { driver: "Baseline Value", impact: `$${shap.base_value.toFixed(4)}` },
          { driver: "Macro Cost Push (CPI/PPI)", impact: `+$${shap.macro_cost_push.toFixed(4)}` },
          { driver: "Package Shrinkage (SCD2)", impact: `+$${shap.package_shrinkage.toFixed(4)}` },
          {
            driver: "Retailer Repricing and Seasonality",
            impact: `${shap.retailer_repricing >= 0 ? "+" : ""}$${shap.retailer_repricing.toFixed(4)}`,
          },
          { driver: "Predicted Unit Price", impact: `$${shap.predicted_unit_price.toFixed(4)}` },
        ]}
      />
    </div>
  );
}
