"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Icon } from "@/components/Icon";
import { MobileDisclosure } from "@/components/MobileDisclosure";
import { usePackageSizeStudy } from "@/hooks/usePackageSizeStudy";
import { useScrollReveal } from "@/hooks/useScrollReveal";
import { ChangeDistributionChart } from "@/components/ChangeDistributionChart";
import { ProviderShareChart } from "@/components/ProviderShareChart";
import { CoverageFunnelChart } from "@/components/CoverageFunnelChart";
import { RobustnessForestChart } from "@/components/RobustnessForestChart";
import { PrecisionIntervalChart } from "@/components/PrecisionIntervalChart";
import { PrecisionNotice } from "@/components/PrecisionNotice";
import { StudyTrendLimit } from "@/components/StudyTrendLimit";
import { useI18n } from "@/i18n/context";
import {
  computeChartLayout,
  extractCaseCategories,
  filterStudyCases,
  findSourcePeriod,
  formatStudyCategory,
  type ChangeDirection,
  type PackageSizeStudy,
  type YearlyStat,
} from "@/lib/packageSizeStudy";

const INITIAL_CASE_LIMIT = 6;
const CASE_STEP = 12;

const fieldClass =
  "min-h-[44px] w-full min-w-0 rounded-[4px] border border-[var(--hairline-strong)] bg-[var(--surface)] px-3 py-2 text-base text-[var(--ink)]";

function formatSignedPct(
  value: number,
  formatNumber: (n: number, options?: Intl.NumberFormatOptions) => string,
): string {
  const absFormatted = formatNumber(Math.abs(value), {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });
  if (value > 0) return `+${absFormatted}%`;
  if (value < 0) return `-${absFormatted}%`;
  return "0%";
}

export function StudyShortAnswer() {
  const { t, formatNumber } = useI18n();
  const state = usePackageSizeStudy();
  if (state.status !== "ready") return null;
  const { headline } = state.data;
  return (
    <span className="mt-1 block font-semibold text-[var(--aqua-deep)]">
      {t("study.answer.line", {
        share: formatNumber(headline.overall_reduction_share_pct, { maximumFractionDigits: 1 }),
        total: formatNumber(headline.total_reductions + headline.total_enlargements),
        median: formatNumber(headline.median_reduction_pct, { maximumFractionDigits: 1 }),
      })}
    </span>
  );
}

function YearlyTrendChart({
  yearly,
  selectedYear,
  onSelectYear,
}: {
  yearly: readonly YearlyStat[];
  selectedYear: number;
  onSelectYear: (year: number) => void;
}) {
  const { t, formatNumber } = useI18n();
  const [showTable, setShowTable] = useState(false);
  const chartRevealRef = useRef<HTMLDivElement>(null);
  const chartBoxRef = useRef<HTMLDivElement>(null);
  const [containerWidth, setContainerWidth] = useState(344);
  const charted = yearly.filter((row) => row.reductions + row.enlargements > 0);
  useScrollReveal(chartRevealRef, "[data-chart-reveal]");

  useEffect(() => {
    const el = chartBoxRef.current;
    if (!el) return;
    const measure = () => {
      const next = Math.round(el.getBoundingClientRect().width);
      if (next > 0) setContainerWidth(next);
    };
    measure();
    if (typeof ResizeObserver === "undefined") {
      window.addEventListener("resize", measure);
      return () => window.removeEventListener("resize", measure);
    }
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const maxCount = Math.max(
    1,
    ...charted.map((row) => Math.max(row.reductions, row.enlargements)),
  );
  const layout = computeChartLayout(containerWidth, charted.length);
  const {
    width: svgWidth,
    height: svgHeight,
    padLeft,
    padRight,
    padTop,
    plotHeight,
    slotWidth,
    barWidth,
    barGap,
    fontSize,
  } = layout;
  const yTicks = [0, Math.round(maxCount / 2), maxCount];

  const activeYear =
    charted.find((row) => row.year === selectedYear) ??
    charted.find((row) => row.year === 2023) ??
    charted[charted.length - 1];

  const yFor = (val: number) => padTop + plotHeight - (val / maxCount) * plotHeight;

  const y2023 = yearly.find((row) => row.year === 2023);
  const y2024 = yearly.find((row) => row.year === 2024);
  const y2025 = yearly.find((row) => row.year === 2025);

  const firstThinPostIdx = charted.findIndex((row) => row.year >= 2024);

  return (
    <div ref={chartRevealRef} className="panel space-y-2.5 p-3 sm:space-y-3 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-serif text-lg font-semibold text-[var(--ink)]">
          {t("study.chart.title")}
        </h3>
        <div className="flex flex-wrap items-center gap-3 text-xs text-[var(--muted)]">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-[2px] bg-[var(--study-cut)]" aria-hidden="true" />
            {t("study.chart.legendReductions")}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span
              className="inline-block h-2.5 w-2.5 rounded-[2px] border border-[var(--study-rise-edge)] bg-[var(--study-rise)]"
              aria-hidden="true"
            />
            {t("study.chart.legendEnlargements")}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span
              className="inline-block h-2.5 w-2.5 rounded-[2px] border border-dashed border-[var(--hairline-strong)] bg-[var(--surface-2)]"
              aria-hidden="true"
            />
            {t("study.chart.legendThin")}
          </span>
        </div>
      </div>

      <div ref={chartBoxRef} data-chart-reveal="true" className="w-full overflow-hidden">
        <svg
          data-yearly-chart="true"
          viewBox={`0 0 ${svgWidth} ${svgHeight}`}
          className="block h-auto w-full"
          role="img"
          aria-label={t("study.chart.ariaLabel", {
            first: charted[0]?.year ?? activeYear.year,
            last: charted[charted.length - 1]?.year ?? activeYear.year,
          })}
        >
          <defs>
            <pattern
              id="thin-year-stripes"
              width="6"
              height="6"
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <line x1="0" y1="0" x2="0" y2="6" stroke="var(--hairline-strong)" strokeWidth="1.5" />
            </pattern>
          </defs>

          {firstThinPostIdx >= 0 && (
            <rect
              x={padLeft + firstThinPostIdx * slotWidth}
              y={padTop}
              width={(charted.length - firstThinPostIdx) * slotWidth}
              height={plotHeight}
              fill="url(#thin-year-stripes)"
              opacity={0.45}
            />
          )}

          {yTicks.map((tick) => {
            const y = yFor(tick);
            return (
              <g key={tick}>
                <line
                  x1={padLeft}
                  y1={y}
                  x2={svgWidth - padRight}
                  y2={y}
                  stroke="var(--hairline)"
                  strokeDasharray={tick === 0 ? undefined : "3 3"}
                />
                <text
                  x={padLeft - 6}
                  y={y + 4}
                  textAnchor="end"
                  fill="var(--muted)"
                  fontSize={fontSize}
                  fontFamily="var(--font-mono), monospace"
                >
                  {tick}
                </text>
              </g>
            );
          })}

          {charted.map((row, idx) => {
            const centerX = padLeft + idx * slotWidth + slotWidth / 2;
            const redX = centerX - barWidth - barGap / 2;
            const enlX = centerX + barGap / 2;
            const redH = (row.reductions / maxCount) * plotHeight;
            const enlH = (row.enlargements / maxCount) * plotHeight;
            const isSelected = row.year === activeYear.year;
            const isThinOrSupp = row.is_thin || row.is_suppressed;

            return (
              <g
                key={row.year}
                onClick={() => onSelectYear(row.year)}
                className="cursor-pointer"
              >
                {isSelected && (
                  <rect
                    x={padLeft + idx * slotWidth + 2}
                    y={padTop}
                    width={slotWidth - 4}
                    height={plotHeight}
                    rx="3"
                    fill="var(--surface-2)"
                    opacity={0.75}
                  />
                )}
                <rect
                  x={redX}
                  y={yFor(row.reductions)}
                  width={barWidth}
                  height={Math.max(row.reductions > 0 ? 2 : 0, redH)}
                  rx="2"
                  fill="var(--study-cut)"
                  opacity={isThinOrSupp ? 0.52 : 0.95}
                  stroke={isThinOrSupp ? "var(--study-cut)" : undefined}
                  strokeDasharray={isThinOrSupp ? "2 2" : undefined}
                  className="yearly-chart-bar"
                />
                <rect
                  x={enlX}
                  y={yFor(row.enlargements)}
                  width={barWidth}
                  height={Math.max(row.enlargements > 0 ? 2 : 0, enlH)}
                  rx="2"
                  fill="var(--study-rise)"
                  opacity={isThinOrSupp ? 0.6 : 1}
                  stroke="var(--study-rise-edge)"
                  strokeWidth={1}
                  strokeDasharray={isThinOrSupp ? "2 2" : undefined}
                  className="yearly-chart-bar"
                />
                <text
                  x={centerX}
                  y={svgHeight - 8}
                  textAnchor="middle"
                  fill={isSelected ? "var(--ink)" : "var(--muted)"}
                  fontSize={fontSize}
                  fontWeight={isSelected ? "700" : "500"}
                  fontFamily="var(--font-mono), monospace"
                >
                  {row.year}
                  {isThinOrSupp ? "*" : ""}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      <div className="grid grid-cols-5 gap-1 sm:flex sm:flex-wrap sm:gap-1.5" role="group" aria-label={t("study.chart.title")}>
        {charted.map((row) => {
          const active = row.year === activeYear.year;
          const sparse = row.is_thin || row.is_suppressed;
          return (
            <button
              key={row.year}
              type="button"
              onClick={() => onSelectYear(row.year)}
              aria-pressed={active}
              className={`interactive-card num min-h-[44px] rounded-[3px] border px-1.5 py-0.5 text-xs font-medium transition-colors sm:px-2.5 sm:py-1 sm:text-xs ${
                active
                  ? "border-[var(--aqua-deep)] bg-[var(--surface-2)] text-[var(--aqua-deep)] font-semibold"
                  : "border-[var(--hairline)] bg-[var(--surface)] text-[var(--muted)] hover:border-[var(--hairline-strong)]"
              }`}
            >
              {row.year}
              {sparse ? "*" : ""}
            </button>
          );
        })}
      </div>

      <div
        role="status"
        aria-live="polite"
        className="rounded-[4px] border border-[var(--hairline)] bg-[var(--surface-2)] px-3 py-2.5 text-xs leading-5 text-[var(--ink)] sm:text-sm"
      >
        <div className="flex flex-wrap items-center gap-2">
          <strong className="font-semibold">
            {t("study.chart.yearDetailTitle", { year: activeYear.year })}
          </strong>
          {activeYear.is_thin && (
            <span className="rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface)] px-1.5 py-0.5 text-xs font-medium text-[var(--warn)]">
              {t("study.chart.yearThinBadge")}
            </span>
          )}
          {activeYear.is_suppressed && (
            <span className="rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface)] px-1.5 py-0.5 text-xs font-medium text-[var(--muted)]">
              {t("study.chart.yearSuppressedBadge")}
            </span>
          )}
        </div>
        <p className="mt-1">
          {t("study.chart.yearCounts", {
            reductions: formatNumber(activeYear.reductions),
            enlargements: formatNumber(activeYear.enlargements),
            pairs: formatNumber(activeYear.updated_pairs),
            rate: formatNumber(activeYear.reductions_per_1000, { maximumFractionDigits: 2 }),
          })}{" "}
          {!activeYear.is_suppressed &&
          activeYear.reduction_share_pct !== null &&
          activeYear.ci_low !== null &&
          activeYear.ci_high !== null
            ? t("study.chart.yearShare", {
                share: formatNumber(activeYear.reduction_share_pct, { maximumFractionDigits: 1 }),
                low: formatNumber(activeYear.ci_low, { maximumFractionDigits: 1 }),
                high: formatNumber(activeYear.ci_high, { maximumFractionDigits: 1 }),
              })
            : t("study.chart.yearShareNa")}
        </p>
      </div>

      {y2023 && y2024 && y2025 && (
        <p className="rounded-[4px] border border-[var(--hairline-strong)] bg-[var(--surface)] px-3 py-2 text-xs leading-5 text-[var(--warn)]">
          {t("study.chart.thinWarning", {
            pairs2023: formatNumber(y2023.updated_pairs),
            pairs2024: formatNumber(y2024.updated_pairs),
            pairs2025: formatNumber(y2025.updated_pairs),
          })}
        </p>
      )}

      <div>
        <button
          type="button"
          className="btn-flat text-xs"
          onClick={() => setShowTable((prev) => !prev)}
          aria-expanded={showTable}
        >
          <Icon name="table" size={14} />
          <span>{t(showTable ? "study.chart.toggleChart" : "study.chart.toggleTable")}</span>
        </button>

        {showTable && (
          <div className="mt-3">
            <table className="block w-full text-left text-xs sm:table">
              <thead className="sr-only sm:table-header-group">
                <tr className="border-b border-[var(--hairline-strong)] text-[var(--muted)]">
                  <th className="py-1.5 pr-3">{t("study.chart.colYear")}</th>
                  <th className="py-1.5 pr-3">{t("study.chart.colPairs")}</th>
                  <th className="py-1.5 pr-3">{t("study.chart.colReductions")}</th>
                  <th className="py-1.5 pr-3">{t("study.chart.colEnlargements")}</th>
                  <th className="py-1.5 pr-3">{t("study.chart.colRate")}</th>
                  <th className="py-1.5">{t("study.chart.colShare")}</th>
                </tr>
              </thead>
              <tbody className="block divide-y divide-[var(--hairline)] sm:table-row-group">
                {yearly.map((row) => (
                  <tr
                    key={row.year}
                    className="block space-y-0.5 py-2 first:pt-0 last:pb-0 sm:table-row sm:space-y-0 sm:border-b sm:border-[var(--hairline)] sm:py-0"
                  >
                    <td className="num block font-semibold text-[var(--ink)] sm:table-cell sm:py-1.5 sm:pr-3 sm:font-medium">
                      {row.year}
                      {row.is_thin || row.is_suppressed ? "*" : ""}
                    </td>
                    <td className="flex items-baseline justify-between gap-3 sm:table-cell sm:py-1.5 sm:pr-3">
                      <span className="text-xs text-[var(--muted)] sm:hidden">
                        {t("study.chart.colPairs")}
                      </span>
                      <span className="num">{formatNumber(row.updated_pairs)}</span>
                    </td>
                    <td className="flex items-baseline justify-between gap-3 sm:table-cell sm:py-1.5 sm:pr-3">
                      <span className="text-xs text-[var(--muted)] sm:hidden">
                        {t("study.chart.colReductions")}
                      </span>
                      <span className="num">{formatNumber(row.reductions)}</span>
                    </td>
                    <td className="flex items-baseline justify-between gap-3 sm:table-cell sm:py-1.5 sm:pr-3">
                      <span className="text-xs text-[var(--muted)] sm:hidden">
                        {t("study.chart.colEnlargements")}
                      </span>
                      <span className="num">{formatNumber(row.enlargements)}</span>
                    </td>
                    <td className="flex items-baseline justify-between gap-3 sm:table-cell sm:py-1.5 sm:pr-3">
                      <span className="text-xs text-[var(--muted)] sm:hidden">
                        {t("study.chart.colRate")}
                      </span>
                      <span className="num">
                        {formatNumber(row.reductions_per_1000, { maximumFractionDigits: 2 })}
                      </span>
                    </td>
                    <td className="flex items-baseline justify-between gap-3 sm:table-cell sm:py-1.5">
                      <span className="text-xs text-[var(--muted)] sm:hidden">
                        {t("study.chart.colShare")}
                      </span>
                      <span className="num">
                        {!row.is_suppressed && row.reduction_share_pct !== null
                          ? `${formatNumber(row.reduction_share_pct, { maximumFractionDigits: 2 })}%`
                          : t("study.chart.suppressedCell")}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

function StudyBody({ study }: { study: PackageSizeStudy }) {
  const { locale, t, href, formatNumber } = useI18n();
  const [selectedYear, setSelectedYear] = useState(2023);
  const [query, setQuery] = useState("");
  const [direction, setDirection] = useState<"all" | ChangeDirection>("all");
  const [category, setCategory] = useState("");
  const [visibleCases, setVisibleCases] = useState(INITIAL_CASE_LIMIT);

  const rise = study.source_rise;
  const riseFrom = rise ? findSourcePeriod(study, rise.source, rise.from_label) : undefined;
  const riseTo = rise ? findSourcePeriod(study, rise.source, rise.to_label) : undefined;
  const laterGdsn = findSourcePeriod(study, "GDSN", "2024-2025");
  const sortedCategories = useMemo(
    () => [...study.categories].sort((a, b) => b.reductions_per_1000 - a.reductions_per_1000),
    [study.categories],
  );
  const maxCategoryRate = Math.max(
    1,
    ...sortedCategories.map((c) => c.reductions_per_1000),
  );
  const caseCategories = useMemo(() => extractCaseCategories(study.cases), [study.cases]);
  const filteredCases = useMemo(
    () => filterStudyCases(study.cases, { query, direction, category }),
    [study.cases, query, direction, category],
  );
  const dedup = study.headline.brand_size_deduplicated;

  return (
    <div className="space-y-5 sm:space-y-9">
      <section
        id="headline-sizes"
        aria-labelledby="headline-sizes-heading"
        className="scroll-mt-20 space-y-3 border-t border-[var(--hairline)] pt-4 sm:space-y-4 sm:pt-6"
      >
        <div className="space-y-1">
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
            {t("study.headline.kicker")}
          </p>
          <h2 id="headline-sizes-heading" className="font-serif text-xl font-semibold sm:text-3xl">
            {t("study.headline.title")}
          </h2>
          <p className="max-w-[70ch] text-xs leading-5 text-[var(--muted)] sm:text-sm sm:leading-6">
            {t("study.headline.subtitle", {
              date: study.provenance.release_date,
            })}{" "}
            {t("study.headline.pairsNote", {
              pairs: formatNumber(study.provenance.updated_pairs_total),
              barcodes: formatNumber(study.provenance.barcodes_with_2plus_revisions),
            })}
          </p>
        </div>

        <div className="grid gap-2 sm:grid-cols-3 sm:gap-3">
          <div className="panel p-3 sm:p-4">
            <p className="text-xs font-medium text-[var(--muted)]">
              {t("study.headline.totalCardLabel")}
            </p>
            <p className="num mt-0.5 text-lg font-semibold text-[var(--ink)] sm:text-xl">
              {t("study.headline.totalCounts", {
                reductions: formatNumber(study.headline.total_reductions),
                enlargements: formatNumber(study.headline.total_enlargements),
              })}
            </p>
            <p className="mt-0.5 text-xs leading-4 text-[var(--aqua-deep)] sm:leading-5">
              {t("study.headline.shareSummary", {
                share: formatNumber(study.headline.overall_reduction_share_pct, {
                  maximumFractionDigits: 1,
                }),
                low: formatNumber(study.headline.overall_ci_low, { maximumFractionDigits: 1 }),
                high: formatNumber(study.headline.overall_ci_high, { maximumFractionDigits: 1 }),
              })}
            </p>
          </div>

          {rise &&
            riseFrom?.reduction_share_pct != null &&
            riseTo?.reduction_share_pct != null && (
              <div className="panel p-3 sm:p-4">
                <p className="text-xs font-medium text-[var(--muted)]">
                  {t("study.headline.providerCardLabel")}
                </p>
                <p className="num mt-0.5 text-lg font-semibold text-[var(--ink)] sm:text-xl">
                  {t("study.headline.providerShares", {
                    before: formatNumber(riseFrom.reduction_share_pct, { maximumFractionDigits: 1 }),
                    after: formatNumber(riseTo.reduction_share_pct, { maximumFractionDigits: 1 }),
                  })}
                </p>
                <p className="mt-0.5 text-xs leading-4 text-[var(--aqua-deep)] sm:leading-5">
                  {t("study.headline.providerRise", {
                    points: formatNumber(rise.points, { maximumFractionDigits: 1 }),
                    low: formatNumber(rise.ci_low, { maximumFractionDigits: 1 }),
                    high: formatNumber(rise.ci_high, { maximumFractionDigits: 1 }),
                  })}
                </p>
                <StudyTrendLimit study={study} />
              </div>
            )}

          <div className="panel p-3 sm:p-4">
            <p className="text-xs font-medium text-[var(--muted)]">
              {t("study.headline.medianCardLabel")}
            </p>
            <p className="num mt-0.5 text-lg font-semibold text-[var(--ink)] sm:text-xl">
              {t("study.headline.medianValue", {
                red: formatNumber(study.headline.median_reduction_pct, { maximumFractionDigits: 1 }),
                enl: formatNumber(study.headline.median_enlargement_pct, { maximumFractionDigits: 1 }),
              })}
            </p>
            <p className="mt-0.5 text-xs leading-4 text-[var(--muted)] sm:leading-5">
              {t("study.headline.medianSummary")}
            </p>
          </div>
        </div>

        <div
          role="note"
          className="space-y-1 rounded-[4px] border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-3 py-2 text-xs leading-4 sm:leading-5"
        >
          {laterGdsn?.reduction_share_pct != null && (
            <p className="font-medium text-[var(--warn)]">
              {t("study.headline.providerNote", {
                share: formatNumber(laterGdsn.reduction_share_pct, { maximumFractionDigits: 1 }),
              })}
            </p>
          )}
          <p className="text-[var(--muted)]">
            <PrecisionNotice study={study} />
          </p>
        </div>

        <p className="text-xs leading-5 text-[var(--muted)]">
          <Link
            href={href("/method#barcode-experiment")}
            className="font-semibold text-[var(--aqua-deep)] underline underline-offset-4"
          >
            {t("study.headline.barcodeExperimentLink")}
          </Link>
        </p>

        <PrecisionIntervalChart study={study} />
        <YearlyTrendChart
          yearly={study.yearly}
          selectedYear={selectedYear}
          onSelectYear={setSelectedYear}
        />
        <RobustnessForestChart study={study} />
        <MobileDisclosure label={t("study.disclosure.coverageAndProvider")}>
          <div className="space-y-4">
            <CoverageFunnelChart study={study} />
            <ProviderShareChart study={study} />
          </div>
        </MobileDisclosure>
      </section>

      <MobileDisclosure label={t("study.disclosure.changeDistribution")}>
        <ChangeDistributionChart study={study} />
      </MobileDisclosure>

      <section
        id="size-categories"
        aria-labelledby="size-categories-heading"
        className="scroll-mt-20 space-y-3 border-t border-[var(--hairline)] pt-4 sm:space-y-4 sm:pt-6"
      >
        <div className="space-y-1">
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
            {t("study.categories.kicker")}
          </p>
          <h2 id="size-categories-heading" className="font-serif text-xl font-semibold sm:text-3xl">
            {t("study.categories.title")}
          </h2>
        </div>

        <div className="panel-tint p-3 text-xs leading-4 sm:p-4 sm:text-sm sm:leading-6">
          <p className="font-semibold text-[var(--ink)]">{t("study.categories.dedupLabel")}</p>
          <p className="mt-0.5 text-[var(--muted)]">
            {t("study.categories.dedupSummary", {
              reductions: formatNumber(dedup.reductions),
              enlargements: formatNumber(dedup.enlargements),
              share: formatNumber(dedup.reduction_share_pct, { maximumFractionDigits: 1 }),
              low: formatNumber(dedup.ci_low, { maximumFractionDigits: 1 }),
              high: formatNumber(dedup.ci_high, { maximumFractionDigits: 1 }),
              share2223: formatNumber(dedup.share_2022_2023_pct, { maximumFractionDigits: 1 }),
              median: formatNumber(dedup.median_reduction_pct, { maximumFractionDigits: 1 }),
            })}
          </p>
        </div>

        <div className="panel space-y-2 p-3 sm:space-y-3 sm:p-5">
          <h3 className="text-xs font-semibold text-[var(--ink)] sm:text-sm">
            {t("study.categories.listHeading")}
          </h3>
          <ol className="space-y-2 sm:space-y-2.5">
            {sortedCategories.map((cat) => {
              const barPct = Math.max(4, (cat.reductions_per_1000 / maxCategoryRate) * 100);
              const displayCat = formatStudyCategory(cat.category, locale);
              return (
                <li key={cat.category} className="space-y-0.5">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5 text-xs sm:text-sm">
                    <span className="font-medium text-[var(--ink)]">
                      {displayCat}
                      {locale === "vi" && displayCat !== cat.category && (
                        <span className="text-xs font-normal text-[var(--muted)]">
                          {" "}({cat.category})
                        </span>
                      )}
                    </span>
                    <span className="num text-xs font-semibold text-[var(--aqua-deep)] sm:text-xs">
                      {t("study.categories.rateLabel", {
                        rate: formatNumber(cat.reductions_per_1000, { maximumFractionDigits: 2 }),
                      })}
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-[2px] bg-[var(--surface-2)] sm:h-2">
                    <div
                      className="h-full rounded-[2px] bg-[var(--study-cut)]"
                      style={{ width: `${barPct}%` }}
                    />
                  </div>
                  <p className="num text-xs leading-4 text-[var(--muted)]">
                    {cat.median_reduction_pct !== null
                      ? t("study.categories.rowCountsMedian", {
                          reductions: formatNumber(cat.reductions),
                          enlargements: formatNumber(cat.enlargements),
                          median: formatNumber(cat.median_reduction_pct, {
                            maximumFractionDigits: 1,
                          }),
                        })
                      : t("study.categories.rowCountsNoMedian", {
                          reductions: formatNumber(cat.reductions),
                          enlargements: formatNumber(cat.enlargements),
                          na: t("study.notAvailable"),
                        })}
                  </p>
                </li>
              );
            })}
          </ol>
          <p className="border-t border-[var(--hairline)] pt-2 text-xs leading-4 text-[var(--muted)] sm:pt-2.5 sm:text-xs sm:leading-5">
            {t("study.categories.suppressionNote", {
              suppressed: formatNumber(study.category_suppression.suppressed_count),
              minChanges: formatNumber(study.category_suppression.min_total_changes),
              minPairs: formatNumber(study.category_suppression.min_updated_pairs),
              eligible: formatNumber(study.category_suppression.eligible_count),
            })}
          </p>
        </div>
      </section>

      <section
        id="case-browser"
        aria-labelledby="case-browser-heading"
        className="scroll-mt-20 space-y-3 border-t border-[var(--hairline)] pt-4 sm:space-y-4 sm:pt-6"
      >
        <div className="space-y-1">
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
            {t("study.cases.kicker")}
          </p>
          <h2 id="case-browser-heading" className="font-serif text-xl font-semibold sm:text-3xl">
            {t("study.cases.title")}
          </h2>
          <p className="max-w-[70ch] text-xs leading-5 text-[var(--muted)] sm:text-sm sm:leading-6">
            {t("study.cases.lead")}
          </p>
        </div>

        <MobileDisclosure label={t("study.disclosure.caseBrowser")} anchorIds={["case-browser"]}>
          <div className="space-y-3">
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 sm:gap-3">
          <label className="col-span-2 text-xs font-medium text-[var(--muted)] sm:col-span-1">
            {t("study.cases.searchLabel")}
            <input
              type="search"
              className={`${fieldClass} mt-1`}
              value={query}
              maxLength={100}
              placeholder={t("study.cases.searchPlaceholder")}
              onChange={(event) => {
                setQuery(event.target.value);
                setVisibleCases(INITIAL_CASE_LIMIT);
              }}
            />
          </label>
          <label className="text-xs font-medium text-[var(--muted)]">
            {t("study.cases.directionLabel")}
            <select
              className={`${fieldClass} mt-1`}
              value={direction}
              onChange={(event) => {
                setDirection(event.target.value as "all" | ChangeDirection);
                setVisibleCases(INITIAL_CASE_LIMIT);
              }}
            >
              <option value="all">{t("study.cases.directionAll")}</option>
              <option value="reduction">{t("study.cases.directionReduction")}</option>
              <option value="enlargement">{t("study.cases.directionEnlargement")}</option>
            </select>
          </label>
          <label className="text-xs font-medium text-[var(--muted)]">
            {t("study.cases.categoryLabel")}
            <select
              className={`${fieldClass} mt-1`}
              value={category}
              onChange={(event) => {
                setCategory(event.target.value);
                setVisibleCases(INITIAL_CASE_LIMIT);
              }}
            >
              <option value="">{t("study.cases.categoryAll")}</option>
              {caseCategories.map((cat) => (
                <option key={cat} value={cat}>
                  {formatStudyCategory(cat, locale)}
                </option>
              ))}
            </select>
          </label>
        </div>

        <p role="status" className="text-xs font-medium text-[var(--muted)]">
          {t("study.cases.matchCount", { count: formatNumber(filteredCases.length) })}
        </p>

        {!filteredCases.length ? (
          <p className="panel p-4 text-sm text-[var(--muted)]">{t("study.cases.noMatches")}</p>
        ) : (
          <div className="grid gap-2.5 sm:gap-3 md:grid-cols-2 lg:grid-cols-3">
            {filteredCases.slice(0, visibleCases).map((item) => {
              const isReduction = item.direction === "reduction";
              return (
                <article
                  key={item.id}
                  className="panel flex min-w-0 flex-col gap-1.5 p-3 text-xs leading-4 sm:gap-2 sm:p-3.5 sm:leading-5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`num rounded-[2px] border px-1.5 py-0.5 text-xs font-semibold ${
                        isReduction
                          ? "border-[var(--study-cut)] bg-[var(--study-cut)] text-[var(--bg)]"
                          : "border-[var(--study-rise-edge)] bg-[var(--study-rise)] text-[var(--ink)]"
                      }`}
                    >
                      {t(
                        isReduction
                          ? "study.cases.directionReductionBadge"
                          : "study.cases.directionEnlargementBadge",
                      )}{" "}
                      {formatSignedPct(item.change_pct, formatNumber)}
                    </span>
                    <span className="num text-xs text-[var(--muted)]">
                      {item.gtin}
                    </span>
                  </div>

                  <h3 className="break-words text-xs font-semibold leading-4 text-[var(--ink)] sm:text-sm sm:leading-5">
                    {item.description}
                  </h3>

                  <p className="truncate text-xs text-[var(--muted)]">
                    {item.brand_owner || formatStudyCategory(item.category, locale)}
                    {item.brand_owner && item.category
                      ? ` (${formatStudyCategory(item.category, locale)})`
                      : ""}
                  </p>

                  <div className="rounded-[3px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-1.5 text-xs text-[var(--ink)] sm:text-xs">
                    <p className="font-medium">
                      {t("study.cases.declaredChanged", {
                        before: `${item.raw_before} (${item.parsed_before_display})`,
                        after: `${item.raw_after} (${item.parsed_after_display})`,
                      })}
                    </p>
                    <p className="num mt-0.5 text-xs text-[var(--muted)]">
                      {t("study.cases.datesLabel", {
                        before: item.modified_date_before || t("study.notAvailable"),
                        after: item.modified_date_after,
                      })}
                    </p>
                  </div>

                  <div className="mt-auto flex items-center justify-between gap-2 pt-0.5">
                    <p className="text-xs font-medium leading-4 text-[var(--warn)]">
                      {t("study.cases.notVerifiedNotice")}
                    </p>
                    <a
                      href={item.fdc_url_after}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn-flat shrink-0 px-2.5 py-1.5 text-xs"
                    >
                      <span>{t("study.cases.fdcLink")}</span>
                      <Icon name="externalLink" size={14} />
                    </a>
                  </div>
                </article>
              );
            })}
          </div>
        )}

        {filteredCases.length > visibleCases && (
          <button
            type="button"
            className="btn-flat"
            onClick={() => setVisibleCases((prev) => prev + CASE_STEP)}
          >
            {t("study.cases.showMore", {
              remaining: formatNumber(filteredCases.length - visibleCases),
            })}
          </button>
        )}
          </div>
        </MobileDisclosure>
      </section>

      <section
        id="shop-cta"
        aria-labelledby="shop-cta-heading"
        className="scroll-mt-20 border-t border-[var(--hairline)] pt-4 sm:pt-6"
      >
        <div className="panel-tint flex flex-col items-start justify-between gap-3 p-4 sm:flex-row sm:items-center sm:p-5">
          <div className="space-y-1">
            <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
              {t("study.shopCta.kicker")}
            </p>
            <h2 id="shop-cta-heading" className="font-serif text-xl font-semibold sm:text-2xl">
              {t("study.shopCta.title")}
            </h2>
            <p className="max-w-[58ch] text-sm leading-6 text-[var(--muted)]">
              {t("study.shopCta.body")}
            </p>
          </div>
          <Link href={href("/shop")} className="btn-flat btn-accent shrink-0">
            <span>{t("study.shopCta.button")}</span>
            <Icon name="arrowRight" size={16} />
          </Link>
        </div>
      </section>
    </div>
  );
}

export function PackageSizeStudySections() {
  const { t } = useI18n();
  const state = usePackageSizeStudy();

  if (state.status !== "ready") {
    return (
      <section
        id="headline-sizes"
        aria-labelledby="headline-sizes-status-heading"
        className="min-h-[70vh] scroll-mt-20 border-t border-[var(--hairline)] pt-6"
      >
        <div
          role="status"
          className="panel space-y-2 p-5"
        >
          <h2 id="headline-sizes-status-heading" className="font-serif text-xl font-semibold">
            {t(state.status === "loading" ? "study.loading" : "study.unavailableTitle")}
          </h2>
          {state.status === "unavailable" && (
            <div><p className="text-sm leading-6 text-[var(--muted)]">{t("study.unavailableBody")}</p>
              <button className="btn-flat mt-3" type="button" onClick={() => window.location.reload()}>{t("data.retry")}</button></div>
          )}
        </div>
      </section>
    );
  }

  return <StudyBody study={state.data} />;
}
