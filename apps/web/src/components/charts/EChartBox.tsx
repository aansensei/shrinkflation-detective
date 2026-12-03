"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { EChartsOption } from "echarts";
import type { EChartsType } from "echarts/core";
import { useI18n } from "@/i18n/context";
import { Icon } from "@/components/Icon";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import { type ThemeMode, useTheme } from "@/lib/theme";

export interface ChartTableColumn {
  key: string;
  label: string;
  numeric?: boolean;
}

export interface ChartThemeTokens {
  mode: ThemeMode;
  bg: string;
  surface: string;
  surface2: string;
  ink: string;
  muted: string;
  aqua: string;
  aquaDeep: string;
  sea: string;
  alert: string;
  alertFill: string;
  hairline: string;
  hairlineStrong: string;
  gridLine: string;
  bandFill: string;
}

export const LIGHT_CHART_THEME: ChartThemeTokens = {
  mode: "light",
  bg: "#F7FCFA",
  surface: "#FFFFFF",
  surface2: "#EAF7F3",
  ink: "#0B1F1C",
  muted: "#48635E",
  aqua: "#7FFFD4",
  aquaDeep: "#0A6F63",
  sea: "#38B2AC",
  alert: "#B4232F",
  alertFill: "#FF5A5F",
  hairline: "rgba(10, 111, 99, 0.16)",
  hairlineStrong: "rgba(10, 111, 99, 0.34)",
  gridLine: "rgba(10, 111, 99, 0.10)",
  bandFill: "rgba(56, 178, 172, 0.18)",
};

export const DARK_CHART_THEME: ChartThemeTokens = {
  mode: "dark",
  bg: "#070B0C",
  surface: "#0E1517",
  surface2: "#142023",
  ink: "#F0FDF9",
  muted: "#96B0AA",
  aqua: "#7FFFD4",
  aquaDeep: "#7FFFD4",
  sea: "#38B2AC",
  alert: "#FF7A7E",
  alertFill: "#FF5A5F",
  hairline: "rgba(127, 255, 212, 0.14)",
  hairlineStrong: "rgba(127, 255, 212, 0.30)",
  gridLine: "rgba(127, 255, 212, 0.10)",
  bandFill: "rgba(127, 255, 212, 0.15)",
};

export function getChartThemeTokens(mode: ThemeMode): ChartThemeTokens {
  return mode === "dark" ? DARK_CHART_THEME : LIGHT_CHART_THEME;
}

let chartRuntime: Promise<typeof import("echarts/core")> | undefined;

function loadChartRuntime() {
  chartRuntime ??= Promise.all([
    import("echarts/core"),
    import("echarts/charts"),
    import("echarts/components"),
    import("echarts/renderers"),
  ]).then(([core, { LineChart }, components, { CanvasRenderer }]) => {
    const { GridComponent, LegendComponent, TooltipComponent } = components;
    core.use([LineChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);
    return core;
  }).catch((error: unknown) => {
    chartRuntime = undefined;
    throw error;
  });
  return chartRuntime;
}

interface EChartBoxProps {
  title: string;
  source: string;
  option: EChartsOption | ((theme: ChartThemeTokens) => EChartsOption);
  height?: number;
  tableColumns: ChartTableColumn[];
  tableRows: Array<Record<string, string | number>>;
}

function mapLegacyDarkColor(value: unknown, tokens: ChartThemeTokens): unknown {
  if (typeof value !== "string" || tokens.mode === "dark") return value;
  const normalized = value.trim().toLowerCase();
  if (normalized === "#070b0c" || normalized === "#0e1517") return tokens.surface;
  if (normalized === "#f0fdf9") return tokens.ink;
  if (normalized === "#8ca39e" || normalized === "#96b0aa") return tokens.muted;
  if (normalized === "#7fffd4") return tokens.aquaDeep;
  if (normalized === "rgba(127, 255, 212, 0.25)") return tokens.hairlineStrong;
  if (normalized === "rgba(127, 255, 212, 0.16)") return tokens.hairline;
  if (normalized === "rgba(127, 255, 212, 0.08)") return tokens.gridLine;
  return value;
}

function normalizeStaticOption(value: unknown, tokens: ChartThemeTokens): unknown {
  if (Array.isArray(value)) {
    return value.map((item) => normalizeStaticOption(item, tokens));
  }
  if (value !== null && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      out[k] = normalizeStaticOption(v, tokens);
    }
    return out;
  }
  return mapLegacyDarkColor(value, tokens);
}

/**
 * Theme-aware ECharts wrapper with a built-in accessible Chart / Table toggle.
 * Accepts either a static EChartsOption or a theme callback receiving ChartThemeTokens.
 */
export function EChartBox({
  title,
  source,
  option,
  height = 300,
  tableColumns,
  tableRows,
}: EChartBoxProps) {
  const [showTable, setShowTable] = useState(false);
  const { t, locale } = useI18n();
  const [theme] = useTheme();
  const reducedMotion = useReducedMotion();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<EChartsType | null>(null);
  const optionRef = useRef<EChartsOption | null>(null);
  const [failed, setFailed] = useState(false);

  const tokens = useMemo(() => getChartThemeTokens(theme), [theme]);

  const resolvedOption = useMemo<EChartsOption>(() => {
    const base =
      typeof option === "function"
        ? option(tokens)
        : (normalizeStaticOption(option, tokens) as EChartsOption);
    return {
      ...base,
      animation: !reducedMotion,
      animationDuration: reducedMotion ? 0 : (base.animationDuration ?? 220),
    };
  }, [option, tokens, reducedMotion]);

  useEffect(() => {
    optionRef.current = resolvedOption;
    chartRef.current?.setOption(resolvedOption, true);
  }, [resolvedOption]);

  useEffect(() => {
    const container = containerRef.current;
    if (showTable || !container) return;

    let active = true;
    let loading = false;
    let chart: EChartsType | undefined;
    let resize: ResizeObserver | undefined;

    const start = () => {
      if (loading) return;
      loading = true;
      void loadChartRuntime().then((runtime) => {
        if (!active || !optionRef.current) return;
        chart = runtime.init(container, undefined, { renderer: "canvas" });
        chartRef.current = chart;
        chart.setOption(optionRef.current, true);
        resize = new ResizeObserver(() => chart?.resize());
        resize.observe(container);
      }).catch(() => {
        if (active) setFailed(true);
      });
    };

    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        start();
        observer.disconnect();
      }
    }, { rootMargin: "240px" });
    observer.observe(container);

    return () => {
      active = false;
      observer.disconnect();
      resize?.disconnect();
      chart?.dispose();
      chartRef.current = null;
    };
  }, [showTable]);

  return (
    <section className="panel p-4 sm:p-5">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 basis-full sm:flex-1">
          <h2 className="text-sm font-medium leading-snug text-[var(--ink)] sm:text-base">
            {title}
          </h2>
          <p className="mt-1 text-xs text-[var(--muted)]">{t("chart.sourcePrefix", { source })}</p>
        </div>
        <button
          type="button"
          onClick={() => setShowTable((prev) => !prev)}
          className="btn-flat shrink-0"
          aria-pressed={showTable}
        >
          <Icon name={showTable ? "lineChart" : "table"} size={16} />
          <span>{t(showTable ? "chart.showChart" : "chart.showTable")}</span>
        </button>
      </div>

      {showTable ? (
        <div className="overflow-x-auto rounded-[2px] border border-[var(--hairline)]">
          <table className="w-full border-collapse text-left text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-[var(--hairline)] bg-[var(--surface-2)] text-[var(--muted)]">
                {tableColumns.map((col) => (
                  <th
                    key={col.key}
                    scope="col"
                    className={`whitespace-nowrap px-3 py-2.5 text-xs font-medium ${
                      col.numeric ? "text-right" : "text-left"
                    }`}
                  >
                    {col.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tableRows.map((row, idx) => (
                <tr
                  key={idx}
                  className="border-b border-[var(--hairline)] odd:bg-[var(--surface)] even:bg-[var(--bg)] last:border-b-0"
                >
                  {tableColumns.map((col) => (
                    <td
                      key={col.key}
                      className={`whitespace-nowrap px-3 py-2 text-[var(--ink)] ${
                        col.numeric ? "num text-right" : "text-left"
                      }`}
                    >
                      {row[col.key]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div
          ref={containerRef}
          style={{ height }}
          className="w-full"
          role="img"
          aria-label={title}
        >
          {failed ? <p role="status">{locale === "vi" ? "Không tải được biểu đồ. Hãy chọn Bảng để xem số liệu." : "The chart is unavailable. Switch to Table to see the values."}</p> : null}
        </div>
      )}
    </section>
  );
}
