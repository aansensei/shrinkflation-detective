"use client";

import { useI18n } from "@/i18n/context";

import { LocalizedLink as Link } from "@/i18n/LocalizedLink";
import type { ReactNode } from "react";
import type { EChartsOption } from "echarts";
import { AttributionScale } from "@/components/case/AttributionScale";
import { CounterfactualAssay } from "@/components/case/CounterfactualAssay";
import { TapeMeasureScrubber } from "@/components/case/TapeMeasureScrubber";
import { type ChartThemeTokens, EChartBox } from "@/components/charts/EChartBox";
import { FreshnessChip } from "@/components/FreshnessChip";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { Icon } from "@/components/Icon";
import { formatUnitPrice } from "@/i18n/format";
import type { ProductInspectorResponse } from "@/lib/types";
import { DEFAULT_CASE_ORDER } from "@/mocks/sampleData";

interface ProductInspectorViewProps {
  data: ProductInspectorResponse;
  validated: ReactNode;
}

export function ProductInspectorView({ data, validated }: ProductInspectorViewProps) {
  const { t: translate, tRich, locale, formatUsd, formatPercent, translateCategory } = useI18n();
  const { product, history, forecast_14d, shap } = data;

  const skuIndex = DEFAULT_CASE_ORDER.findIndex((item) => item.id === product.id);
  const totalSkus = DEFAULT_CASE_ORDER.length;
  const prevProduct =
    skuIndex >= 0
      ? DEFAULT_CASE_ORDER[(skuIndex - 1 + totalSkus) % totalSkus]
      : null;
  const nextProduct =
    skuIndex >= 0 ? DEFAULT_CASE_ORDER[(skuIndex + 1) % totalSkus] : null;

  const allDates = [...history.map((h) => h.date), ...forecast_14d.map((f) => f.date)];
  const timestamps = allDates.map((date) => Date.parse(date));
  const pointAtDate = (values: Array<number | null>) =>
    timestamps.map((timestamp, index): [number, number | null] => [timestamp, values[index] ?? null]);
  const price = (value: number) => formatUnitPrice(value, product.unit_label, locale);
  const historySeries: Array<number | null> = [
    ...history.map((h) => h.unit_price),
    ...forecast_14d.map(() => null),
  ];
  const lastHistVal = history[history.length - 1]?.unit_price ?? null;
  const prefixNulls = history.slice(0, -1).map(() => null);

  const p50Series: Array<number | null> = [
    ...prefixNulls,
    ...(history.length ? [lastHistVal] : []),
    ...forecast_14d.map((f) => f.p50),
  ];
  const p10Series: Array<number | null> = [
    ...prefixNulls,
    ...(history.length ? [lastHistVal] : []),
    ...forecast_14d.map((f) => f.p10),
  ];
  const bandSpread: Array<number | null> = [
    ...prefixNulls,
    ...(history.length ? [0] : []),
    ...forecast_14d.map((f) => Number((f.p90 - f.p10).toFixed(4))),
  ];

  const buildForecastOption = (tokens: ChartThemeTokens): EChartsOption => ({
    backgroundColor: "transparent",
    useUTC: true,
    tooltip: {
      trigger: "axis",
      renderMode: "richText",
      backgroundColor: tokens.surface,
      borderColor: tokens.hairlineStrong,
      borderWidth: 1,
      textStyle: { color: tokens.ink, fontSize: 12 },
      formatter: (params: unknown) => {
        const list = Array.isArray(params) ? params : [];
        const first = list[0] as { dataIndex?: number } | undefined;
        const idx = typeof first?.dataIndex === "number" ? first.dataIndex : -1;
        if (idx < 0 || idx >= allDates.length) return "";
        const date = allDates[idx];
        const lines = [date];
        if (idx < history.length) {
          const h = history[idx];
          lines.push(`Observed: ${price(h.unit_price)}`);
          lines.push(`Pack size: ${h.size_label}`);
        } else {
          const f = forecast_14d[idx - history.length];
          if (f) {
            lines.push(`P90 Upper: ${price(f.p90)}`);
            lines.push(`P50 Median: ${price(f.p50)}`);
            lines.push(`P10 Floor: ${price(f.p10)}`);
          }
        }
        return lines.join("\n");
      },
    },
    legend: {
      top: 0,
      textStyle: { color: tokens.muted, fontSize: 12 },
      data: [
        "Observed",
        "P50 Forecast",
        { name: "P10 to P90 Band", icon: "rect", itemStyle: { color: tokens.bandFill } },
      ],
    },
    grid: { left: 12, right: 16, top: 42, bottom: 16, containLabel: true },
    xAxis: {
      type: "time",
      splitNumber: 4,
      axisLine: { lineStyle: { color: tokens.hairlineStrong } },
      axisLabel: { color: tokens.muted, fontSize: 11 },
    },
    yAxis: {
      type: "value",
      scale: true,
      splitLine: { lineStyle: { color: tokens.gridLine } },
      axisLabel: { color: tokens.muted, fontSize: 11, formatter: "${value}" },
    },
    series: [
      {
        name: "P10 Base",
        type: "line",
        stack: "cqrBand",
        data: pointAtDate(p10Series),
        lineStyle: { color: tokens.sea, width: 1, type: "dotted" },
        symbol: "none",
        silent: true,
      },
      {
        name: "P10 to P90 Band",
        type: "line",
        stack: "cqrBand",
        data: pointAtDate(bandSpread),
        lineStyle: { color: tokens.sea, width: 1, type: "dotted" },
        areaStyle: { color: tokens.bandFill, opacity: 1 },
        itemStyle: { color: tokens.bandFill },
        symbol: "none",
      },
      {
        name: "Observed",
        type: "line",
        data: pointAtDate(historySeries),
        lineStyle: { color: tokens.ink, width: 2.5 },
        itemStyle: { color: tokens.ink },
        symbolSize: 6,
      },
      {
        name: "P50 Forecast",
        type: "line",
        data: pointAtDate(p50Series),
        lineStyle: { color: tokens.aquaDeep, width: 2, type: "dashed" },
        itemStyle: { color: tokens.aquaDeep },
        symbolSize: 5,
      },
    ],
  });

  const isWait = data.verdict === "WAIT";

  return (
    <div className="space-y-8">
      {/* Breadcrumbs + SKU Stepper */}
      <header id="case-overview" className="space-y-4 border-b border-[var(--hairline)] pb-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <nav aria-label={translate("nav.breadcrumbAria")} className="flex flex-wrap items-center gap-1.5 text-xs">
            <Link
              href="/"
              className="inline-flex min-h-[44px] items-center px-1 text-[var(--muted)] underline-offset-4 hover:text-[var(--aqua-deep)] hover:underline"
            >
              {translate("nav.story")}
            </Link>
            <span aria-hidden="true" className="text-[var(--muted)]">
              /
            </span>
            <Link
              href="/wall"
              className="inline-flex min-h-[44px] items-center px-1 text-[var(--muted)] underline-offset-4 hover:text-[var(--aqua-deep)] hover:underline"
            >
              {translate("nav.wall")}
            </Link>
            <span aria-hidden="true" className="text-[var(--muted)]">
              /
            </span>
            <span aria-current="page" className="px-1 font-medium text-[var(--ink)]">
              {product.name}
            </span>
          </nav>

          <div className="flex flex-wrap items-center gap-2">
            {prevProduct ? (
              <Link
                href={`/products/${prevProduct.id}`}
                transitionTypes={["case-previous"]}
                className="btn-flat"
                aria-label={translate("case.prevSkuAria", { name: prevProduct.name })}
              >
                <Icon name="chevronLeft" size={16} />
                <span>{translate("case.prevSku")}</span>
              </Link>
            ) : null}
            {skuIndex >= 0 ? (
              <span className="num px-1.5 text-xs text-[var(--muted)]">
                {translate("case.counter", { current: skuIndex + 1, total: totalSkus })}
              </span>
            ) : null}
            {nextProduct ? (
              <Link
                href={`/products/${nextProduct.id}`}
                transitionTypes={["case-next"]}
                className="btn-flat"
                aria-label={translate("case.nextSkuAria", { name: nextProduct.name })}
              >
                <span>{translate("case.nextSku")}</span>
                <Icon name="chevronRight" size={16} />
              </Link>
            ) : null}
          </div>
        </div>

        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="num inline-flex items-center rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-2 py-0.5 text-xs font-medium text-[var(--aqua-deep)]">
                {translate("case.sampleBadge", { id: product.id })}
              </span>
              <span className="text-xs text-[var(--muted)]">
                {translate("case.brandRetailer", { brand: product.brand, retailer: product.retailer, category: translateCategory(product.category) })}
              </span>
            </div>

            <h1 className="font-serif mt-2.5 text-[24px] font-semibold leading-[30px] tracking-[-0.02em] text-[var(--ink)] sm:text-[30px] sm:leading-[36px]">
              {translate("case.heading", { name: product.name })}
            </h1>

            <p className="mt-2 max-w-[68ch] text-sm leading-relaxed text-[var(--muted)]">
              {tRich("case.lead", {
                oldSize: <span className="num">{product.old_size}</span>,
                newSize: <span className="num text-[var(--alert)]">{product.new_size}</span>,
                weightDelta: formatPercent(product.weight_delta_pct),
                shelfPrice: formatUsd(product.shelf_price),
                inflation: formatPercent(product.unit_price_inflation_pct, { decimals: 2, signed: true }),
                unitPrice: price(product.unit_price_display),
              })}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <FreshnessChip freshness={data.freshness} />
            <span
              className={`inline-flex min-h-[30px] items-center gap-1.5 rounded-[2px] border px-2.5 py-1 text-xs font-semibold ${
                isWait
                  ? "border-[var(--alert)] bg-[var(--surface)] text-[var(--alert)]"
                  : "border-[var(--aqua-deep)] bg-[var(--surface)] text-[var(--aqua-deep)]"
              }`}
            >
              <Icon name={isWait ? "clock" : "check"} size={14} />
              <span>{translate(isWait ? "case.verdict.WAIT" : "case.verdict.BUY")}</span>
            </span>
          </div>
        </div>
      </header>

      {/* Module 1: Tape Measure Scrubber */}
      <TapeMeasureScrubber product={product} history={history} />

      {/* Module 2: P10 to P90 Tide Forecast */}
      <section id="forecast" className="space-y-2">
        {validated}
        <div className="flex flex-wrap items-center justify-between gap-2 px-0.5 text-xs text-[var(--muted)]">
          <span>
            {tRich("case.forecast.caption", {
              cqr: <GlossaryTerm term="CQR" />, p10: <GlossaryTerm term="P10" />,
              p50: <GlossaryTerm term="P50" />, p90: <GlossaryTerm term="P90" />,
            })}
          </span>
          <span className="num">{translate("case.forecast.captionRight")}</span>
        </div>
        <EChartBox
          title={locale === "vi" ? "Giá mẫu và dự báo minh họa trong 14 ngày" : "Sample unit prices and an illustrative 14-day forecast"}
          source={translate("case.forecast.source")}
          option={buildForecastOption}
          height={300}
          tableColumns={[
            { key: "date", label: translate("case.forecast.colDate") },
            { key: "observed", label: translate("case.forecast.colObserved"), numeric: true },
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
      </section>

      {/* Module 3: Attribution Balance Scale */}
      <AttributionScale productId={product.id} unitLabel={product.unit_label} shap={shap} />

      {/* Module 4: Original Idea #7 (Counterfactual Honest-Weight Tag + 6-Purchase Strip + 14-Day Buy/Wait Horizon) */}
      <CounterfactualAssay
        product={product}
        verdict={data.verdict}
        dropProbability={data.drop_probability}
        expectedSavingsPct={data.expected_savings_pct}
        forecast14d={forecast_14d}
      />

      {/* One Clear Next Action */}
      <section
        aria-label="Next step in the guided tour"
        className="panel-tint flex flex-wrap items-center justify-between gap-4 p-5"
      >
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-[var(--aqua-deep)]">
            {translate("case.next.kicker")}
          </p>
          <p className="font-serif mt-1 text-lg font-medium text-[var(--ink)]">
            {translate("case.next.heading")}
          </p>
          <p className="mt-0.5 text-xs text-[var(--muted)]">
            {translate("case.next.desc")}
          </p>
        </div>
        <Link href="/play" className="btn-flat btn-accent shrink-0 px-4">
          <span>{translate("wall.next.tryPlay")}</span>
          <Icon name="arrowRight" size={16} />
        </Link>
      </section>
    </div>
  );
}
