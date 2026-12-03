"use client";

import { useI18n } from "@/i18n/context";

import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { Icon } from "@/components/Icon";
import { formatUnitPrice } from "@/i18n/format";
import { useTween } from "@/hooks/useTween";
import type { HistoryPoint, WallOfShameItem } from "@/lib/types";

export interface ParsedPackageSize {
  value: number;
  unit: string;
}

export function parsePackageSize(sizeLabel: string): ParsedPackageSize {
  const match = sizeLabel.trim().match(/^([\d.]+)\s*(.*)$/);
  if (!match) {
    return { value: 1, unit: "" };
  }
  const value = Number.parseFloat(match[1]);
  return {
    value: Number.isFinite(value) && value > 0 ? value : 1,
    unit: match[2].trim(),
  };
}

interface TapeMeasureScrubberProps {
  product: WallOfShameItem;
  history: HistoryPoint[];
}

const REFERENCE_MM = 120;
const SVG_WIDTH = 360;
const PACKAGE_LEFT = 72;
const PACKAGE_FULL_WIDTH = 216;
const PACKAGE_TOP = 24;
const PACKAGE_HEIGHT = 112;

function PackageSilhouette({
  category,
  x,
  y,
  width,
  height,
  sizeLabel,
  brand,
}: {
  category: string;
  x: number;
  y: number;
  width: number;
  height: number;
  sizeLabel: string;
  brand: string;
}) {
  const midX = x + width / 2;
  const labelWidth = Math.max(40, width - 22);
  const labelX = x + (width - labelWidth) / 2;

  if (category === "dairy" || category === "beverages") {
    const roofH = 18;
    const bodyY = y + roofH;
    const bodyH = height - roofH;
    return (
      <g>
        <path
          d={`M ${x + 6} ${bodyY} L ${x + 18} ${y + 6} L ${x + width - 18} ${y + 6} L ${x + width - 6} ${bodyY} Z`}
          fill="var(--surface-2)"
          stroke="var(--ink)"
          strokeWidth={1.5}
        />
        <rect
          x={x + Math.max(8, width * 0.14)}
          y={y}
          width={Math.min(26, width * 0.2)}
          height={6}
          rx={1}
          fill="var(--aqua-deep)"
        />
        <rect
          x={x}
          y={bodyY}
          width={width}
          height={bodyH}
          rx={2}
          fill="var(--surface)"
          stroke="var(--ink)"
          strokeWidth={1.75}
        />
        <rect
          x={labelX}
          y={bodyY + 14}
          width={labelWidth}
          height={Math.max(26, bodyH - 34)}
          rx={2}
          fill="var(--surface-2)"
          stroke="var(--hairline-strong)"
          strokeWidth={1}
        />
        <text
          x={midX}
          y={bodyY + 34}
          textAnchor="middle"
          fontSize="10"
          fontWeight="600"
          fill="var(--ink)"
        >
          {brand.split(" ")[0]}
        </text>
        <text
          x={midX}
          y={bodyY + 52}
          textAnchor="middle"
          fontSize="11"
          fontFamily="var(--font-mono), monospace"
          fill="var(--aqua-deep)"
        >
          {sizeLabel}
        </text>
      </g>
    );
  }

  if (category === "personal care") {
    const capH = 14;
    const capW = Math.min(34, width * 0.24);
    const tubeBodyH = height - capH;
    return (
      <g>
        <rect
          x={x}
          y={y}
          width={width}
          height={10}
          rx={1}
          fill="var(--surface-2)"
          stroke="var(--ink)"
          strokeWidth={1.5}
        />
        <path
          d={`M ${x + 2} ${y + 10} L ${x + width - 2} ${y + 10} L ${midX + capW / 2 + 6} ${y + tubeBodyH} L ${midX - capW / 2 - 6} ${y + tubeBodyH} Z`}
          fill="var(--surface)"
          stroke="var(--ink)"
          strokeWidth={1.75}
        />
        <rect
          x={midX - capW / 2}
          y={y + tubeBodyH}
          width={capW}
          height={capH}
          rx={1.5}
          fill="var(--surface-2)"
          stroke="var(--ink)"
          strokeWidth={1.5}
        />
        <text
          x={midX}
          y={y + 42}
          textAnchor="middle"
          fontSize="10"
          fontWeight="600"
          fill="var(--ink)"
        >
          {brand.split(" ")[0]}
        </text>
        <text
          x={midX}
          y={y + 60}
          textAnchor="middle"
          fontSize="11"
          fontFamily="var(--font-mono), monospace"
          fill="var(--aqua-deep)"
        >
          {sizeLabel}
        </text>
      </g>
    );
  }

  return (
    <g>
      <rect
        x={x}
        y={y}
        width={width}
        height={height}
        rx={3}
        fill="var(--surface)"
        stroke="var(--ink)"
        strokeWidth={1.75}
      />
      <line
        x1={x}
        y1={y + 10}
        x2={x + width}
        y2={y + 10}
        stroke="var(--hairline-strong)"
        strokeWidth={1}
      />
      <line
        x1={x}
        y1={y + height - 8}
        x2={x + width}
        y2={y + height - 8}
        stroke="var(--hairline-strong)"
        strokeWidth={1}
      />
      <rect
        x={labelX}
        y={y + 22}
        width={labelWidth}
        height={height - 42}
        rx={2}
        fill="var(--surface-2)"
        stroke="var(--hairline-strong)"
        strokeWidth={1}
      />
      <text
        x={midX}
        y={y + 48}
        textAnchor="middle"
        fontSize="10"
        fontWeight="600"
        fill="var(--ink)"
      >
        {brand.split(" ")[0]}
      </text>
      <text
        x={midX}
        y={y + 66}
        textAnchor="middle"
        fontSize="11"
        fontFamily="var(--font-mono), monospace"
        fill="var(--aqua-deep)"
      >
        {sizeLabel}
      </text>
    </g>
  );
}

/**
 * Calibrated millimeter/unit tape measure scrubber over historical SCD2 package snapshots.
 * Supports pointer drag, range input, preset buttons, table fallback, and ?t=<index> URL sync.
 */
export function TapeMeasureScrubber({ product, history }: TapeMeasureScrubberProps) {
  const { t: translate, tRich, locale } = useI18n();
  const sliderId = useId();
  const patternId = useId();
  const rulerRef = useRef<SVGSVGElement | null>(null);
  const draggingRef = useRef(false);
  const pointerFrame = useRef(0);
  const pointerX = useRef(0);

  useEffect(() => () => cancelAnimationFrame(pointerFrame.current), []);

  const maxIdx = Math.max(0, history.length - 1);

  const [activeIndex, setActiveIndex] = useState(maxIdx);
  const [showTable, setShowTable] = useState(false);

  useEffect(() => {
    function syncFromUrl() {
      const rawIndex = new URL(window.location.href).searchParams.get("t");
      const index = rawIndex === null ? maxIdx : Number(rawIndex);
      setActiveIndex(Number.isInteger(index) ? Math.min(maxIdx, Math.max(0, index)) : maxIdx);
    }

    syncFromUrl();
    window.addEventListener("popstate", syncFromUrl);
    return () => window.removeEventListener("popstate", syncFromUrl);
  }, [maxIdx]);

  const selectIndex = useCallback(
    (nextIndex: number) => {
      const index = Math.min(maxIdx, Math.max(0, nextIndex));
      setActiveIndex(index);
      const address = new URL(window.location.href);
      if (address.searchParams.get("t") === String(index)) return;
      address.searchParams.set("t", String(index));
      window.history.replaceState(null, "", address);
    },
    [maxIdx],
  );

  const scd2Index = useMemo(() => {
    if (history.length === 0) return -1;
    const initialSize = history[0].size_label;
    return history.findIndex((point) => point.size_label !== initialSize);
  }, [history]);

  const activePoint = history[activeIndex] ?? {
    date: product.observed_at,
    unit_price: product.unit_price_display,
    shelf_price: product.shelf_price,
    size_label: product.new_size,
  };
  const baselinePoint = history[0] ?? activePoint;

  const oldParsed = useMemo(() => parsePackageSize(product.old_size), [product.old_size]);
  const currentParsed = useMemo(
    () => parsePackageSize(activePoint.size_label),
    [activePoint.size_label],
  );

  const targetRatio =
    oldParsed.value > 0
      ? Math.min(1, Math.max(0.25, currentParsed.value / oldParsed.value))
      : 1;
  const [animatedRatio] = useTween([targetRatio], product.id, 420);

  const currentPxWidth = PACKAGE_FULL_WIDTH * animatedRatio;
  const vanishedPxWidth = Math.max(0, PACKAGE_FULL_WIDTH - currentPxWidth);
  const calibratedMm = REFERENCE_MM * animatedRatio;

  const hasScd2Shift = scd2Index >= 0 && activeIndex >= scd2Index;
  const hasFlatShelfTag =
    hasScd2Shift && Math.abs(activePoint.shelf_price - baselinePoint.shelf_price) < 0.01;
  const hasP90Breach =
    product.p90_anomaly &&
    hasScd2Shift &&
    (activeIndex === maxIdx || activePoint.unit_price >= product.unit_price_display * 0.995);

  const updateFromPointer = useCallback(
    (clientX: number) => {
      if (!rulerRef.current || history.length <= 1) return;
      const rect = rulerRef.current.getBoundingClientRect();
      if (rect.width <= 0) return;
      const startX = rect.left + (PACKAGE_LEFT / SVG_WIDTH) * rect.width;
      const spanPx = (PACKAGE_FULL_WIDTH / SVG_WIDTH) * rect.width;
      const frac = Math.min(1, Math.max(0, (clientX - startX) / spanPx));
      const idx = Math.round(frac * maxIdx);
      selectIndex(idx);
    },
    [history.length, maxIdx, selectIndex],
  );

  const majorTicks = [0, 20, 40, 60, 80, 100, 120];
  const minorTicks = Array.from({ length: 61 }, (_, i) => i * 2);

  return (
    <section id="package-timeline" className="panel p-4 sm:p-6" aria-labelledby="tape-measure-heading">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 basis-full sm:flex-1">
          <div className="flex flex-wrap items-center gap-2 text-xs font-medium uppercase tracking-wider text-[var(--aqua-deep)]">
            <Icon name="ruler" size={16} />
            <span>{translate("tape.kicker")}</span>
          </div>
          <h2
            id="tape-measure-heading"
            className="font-serif mt-1.5 text-lg font-medium leading-snug text-[var(--ink)] sm:text-xl"
          >
            {translate("tape.heading", { oldSize: product.old_size, newSize: product.new_size })}
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-[var(--muted)]">
            {tRich("tape.lead", { scd2: <GlossaryTerm term="SCD2" /> })}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowTable((prev) => !prev)}
          className="btn-flat shrink-0"
          aria-pressed={showTable}
        >
          <Icon name={showTable ? "ruler" : "table"} size={16} />
          <span>{translate(showTable ? "tape.toggleTape" : "tape.toggleTable")}</span>
        </button>
      </div>

      {showTable ? (
        <div className="mt-4 overflow-x-auto rounded-[2px] border border-[var(--hairline)]">
          <table className="w-full border-collapse text-left text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-[var(--hairline)] bg-[var(--surface-2)] text-[var(--muted)]">
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-xs font-medium">
                  {translate("case.forecast.colDate")}
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-xs font-medium">
                  {translate("tape.col.netSize")}
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-right text-xs font-medium">
                  {translate("tape.col.shelfPrice")}
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-right text-xs font-medium">
                  {translate("tape.col.unitPrice", { unit: product.unit_label })}
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-xs font-medium">
                  {translate("tape.col.event")}
                </th>
                <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-right text-xs font-medium">
                  {translate("tape.col.inspect")}
                </th>
              </tr>
            </thead>
            <tbody>
              {history.map((point, idx) => {
                const isSelected = idx === activeIndex;
                const isShift = idx === scd2Index;
                const isPostShift = scd2Index >= 0 && idx >= scd2Index;
                const eventLabel = isShift
                  ? "SCD2 SHIFT + FLAT SHELF TAG"
                  : product.p90_anomaly && idx === maxIdx
                    ? "P90 BREACH"
                    : isPostShift
                      ? "Shrunk state"
                      : "Pre-shrink baseline";
                return (
                  <tr
                    key={point.date}
                    className={`border-b border-[var(--hairline)] last:border-b-0 ${
                      isSelected ? "bg-[var(--surface-2)]" : "bg-[var(--surface)]"
                    }`}
                  >
                    <td className="num whitespace-nowrap px-3 py-2 text-[var(--ink)]">
                      {point.date}
                    </td>
                    <td
                      className={`num whitespace-nowrap px-3 py-2 ${
                        isPostShift ? "font-semibold text-[var(--alert)]" : "text-[var(--ink)]"
                      }`}
                    >
                      {point.size_label}
                    </td>
                    <td className="num whitespace-nowrap px-3 py-2 text-right text-[var(--ink)]">
                      ${point.shelf_price.toFixed(2)}
                    </td>
                    <td className="num whitespace-nowrap px-3 py-2 text-right text-[var(--ink)]">
                      ${point.unit_price.toFixed(4)}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2 text-xs text-[var(--muted)]">
                      {eventLabel}
                    </td>
                    <td className="whitespace-nowrap px-3 py-1.5 text-right">
                      <button
                        type="button"
                        onClick={() => {
                          selectIndex(idx);
                          setShowTable(false);
                        }}
                        className="btn-flat min-h-[44px] px-3 text-xs"
                      >
                        {isSelected ? "Selected" : "Inspect"}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-12">
          <div className="lg:col-span-8">
            <div className="rounded-[4px] border border-[var(--hairline)] bg-[var(--bg)] p-3 sm:p-4">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="num font-medium text-[var(--ink)]">
                  {translate("tape.snapshot", { date: activePoint.date, current: activeIndex + 1, total: history.length })}
                </span>
                <span className="num text-[var(--muted)]">
                  {translate("tape.caliperWidth", { mm: calibratedMm.toFixed(1), refMm: REFERENCE_MM })}
                </span>
              </div>

              <svg
                ref={rulerRef}
                viewBox={`0 0 ${SVG_WIDTH} 214`}
                className="block h-auto w-full touch-pan-y select-none"
                role="img"
                aria-label={translate("tape.svgAria", { date: activePoint.date, size: activePoint.size_label, mm: calibratedMm.toFixed(1), refMm: REFERENCE_MM })}
                onPointerDown={(event) => {
                  draggingRef.current = true;
                  event.currentTarget.setPointerCapture(event.pointerId);
                  updateFromPointer(event.clientX);
                }}
                onPointerCancel={() => {
                  draggingRef.current = false;
                  cancelAnimationFrame(pointerFrame.current);
                  pointerFrame.current = 0;
                }}
                onPointerMove={(event) => {
                  if (!draggingRef.current) return;
                  pointerX.current = event.clientX;
                  if (pointerFrame.current) return;
                  pointerFrame.current = requestAnimationFrame(() => {
                    pointerFrame.current = 0;
                    updateFromPointer(pointerX.current);
                  });
                }}
                onPointerUp={(event) => {
                  draggingRef.current = false;
                  cancelAnimationFrame(pointerFrame.current);
                  pointerFrame.current = 0;
                  updateFromPointer(event.clientX);
                  if (event.currentTarget.hasPointerCapture(event.pointerId)) {
                    event.currentTarget.releasePointerCapture(event.pointerId);
                  }
                }}
              >
                <defs>
                  <pattern
                    id={patternId}
                    width="6"
                    height="6"
                    patternTransform="rotate(45 0 0)"
                    patternUnits="userSpaceOnUse"
                  >
                    <line
                      x1="0"
                      y1="0"
                      x2="0"
                      y2="6"
                      stroke="var(--alert-fill)"
                      strokeWidth="1.5"
                      strokeOpacity="0.45"
                    />
                  </pattern>
                </defs>

                {/* Baseline old_size ghost perimeter */}
                <rect
                  x={PACKAGE_LEFT}
                  y={PACKAGE_TOP}
                  width={PACKAGE_FULL_WIDTH}
                  height={PACKAGE_HEIGHT}
                  rx={3}
                  fill="none"
                  stroke="var(--hairline-strong)"
                  strokeWidth={1.25}
                  strokeDasharray="5 4"
                />

                {/* Vanished volume coral overlay when contracted */}
                {vanishedPxWidth > 1 ? (
                  <g>
                    <rect
                      x={PACKAGE_LEFT + currentPxWidth}
                      y={PACKAGE_TOP}
                      width={vanishedPxWidth}
                      height={PACKAGE_HEIGHT}
                      fill="var(--alert-fill)"
                      fillOpacity={0.14}
                    />
                    <rect
                      x={PACKAGE_LEFT + currentPxWidth}
                      y={PACKAGE_TOP}
                      width={vanishedPxWidth}
                      height={PACKAGE_HEIGHT}
                      fill={`url(#${patternId})`}
                    />
                    <line
                      x1={PACKAGE_LEFT + currentPxWidth}
                      y1={PACKAGE_TOP - 8}
                      x2={PACKAGE_LEFT + PACKAGE_FULL_WIDTH}
                      y2={PACKAGE_TOP - 8}
                      stroke="var(--alert)"
                      strokeWidth={1.5}
                    />
                    <text
                      x={PACKAGE_LEFT + currentPxWidth + vanishedPxWidth / 2}
                      y={PACKAGE_TOP - 12}
                      textAnchor="middle"
                      fontSize="10"
                      fontWeight="600"
                      fontFamily="var(--font-mono), monospace"
                      fill="var(--alert)"
                    >
                      {product.weight_delta_pct.toFixed(1)}%
                    </text>
                  </g>
                ) : null}

                <PackageSilhouette
                  category={product.category}
                  x={PACKAGE_LEFT}
                  y={PACKAGE_TOP}
                  width={currentPxWidth}
                  height={PACKAGE_HEIGHT}
                  sizeLabel={activePoint.size_label}
                  brand={product.brand}
                />

                {/* Calibrated steel tape measure bar */}
                <g transform="translate(0, 152)">
                  <rect
                    x={PACKAGE_LEFT - 12}
                    y={0}
                    width={PACKAGE_FULL_WIDTH + 24}
                    height={36}
                    rx={2}
                    fill="var(--surface)"
                    stroke="var(--hairline-strong)"
                    strokeWidth={1}
                  />
                  {minorTicks.map((mm) => {
                    const tickX = PACKAGE_LEFT + (mm / REFERENCE_MM) * PACKAGE_FULL_WIDTH;
                    const isMajor = mm % 20 === 0;
                    const isMid = mm % 10 === 0;
                    const tickLen = isMajor ? 14 : isMid ? 10 : 6;
                    return (
                      <line
                        key={mm}
                        x1={tickX}
                        y1={0}
                        x2={tickX}
                        y2={tickLen}
                        stroke={isMajor ? "var(--ink)" : "var(--muted)"}
                        strokeWidth={isMajor ? 1.25 : 0.8}
                      />
                    );
                  })}
                  {majorTicks.map((mm) => {
                    const tickX = PACKAGE_LEFT + (mm / REFERENCE_MM) * PACKAGE_FULL_WIDTH;
                    return (
                      <text
                        key={`lbl-${mm}`}
                        x={tickX}
                        y={28}
                        textAnchor="middle"
                        fontSize="9.5"
                        fontFamily="var(--font-mono), monospace"
                        fill="var(--muted)"
                      >
                        {mm}
                      </text>
                    );
                  })}
                  <text
                    x={PACKAGE_LEFT + PACKAGE_FULL_WIDTH + 16}
                    y={28}
                    fontSize="9.5"
                    fontFamily="var(--font-mono), monospace"
                    fill="var(--muted)"
                  >
                    mm
                  </text>

                  {/* Sliding aqua caliper needle */}
                  <line
                    x1={PACKAGE_LEFT + currentPxWidth}
                    y1={-16}
                    x2={PACKAGE_LEFT + currentPxWidth}
                    y2={36}
                    stroke="var(--aqua-deep)"
                    strokeWidth={2}
                  />
                  <polygon
                    points={`${PACKAGE_LEFT + currentPxWidth - 5},-2 ${PACKAGE_LEFT + currentPxWidth + 5},-2 ${PACKAGE_LEFT + currentPxWidth},6`}
                    fill="var(--aqua-deep)"
                  />
                </g>

                <text
                  x={PACKAGE_LEFT}
                  y={12}
                  textAnchor="start"
                  fontSize="10"
                  fontFamily="var(--font-mono), monospace"
                  fill="var(--muted)"
                >
                  {translate("tape.svgOldLabel", { size: product.old_size })}
                </text>
              </svg>

              {/* Accessible timeline slider */}
              <div className="mt-3 border-t border-[var(--hairline)] pt-3">
                <label
                  htmlFor={sliderId}
                  className="flex items-center justify-between text-xs text-[var(--muted)]"
                >
                  <span>{translate("tape.sliderLabel", { startDate: baselinePoint.date, endDate: history[maxIdx]?.date ?? baselinePoint.date })}</span>
                  <span className="num text-[var(--ink)]">
                    {formatUnitPrice(activePoint.unit_price, product.unit_label, locale)}
                  </span>
                </label>
                <input
                  id={sliderId}
                  type="range"
                  min={0}
                  max={maxIdx}
                  step={1}
                  value={activeIndex}
                  onChange={(event) => selectIndex(Number(event.target.value))}
                  aria-label={translate("tape.sliderAria")}
                  className="mt-1 h-11 w-full cursor-pointer accent-[var(--aqua-deep)]"
                />

                {/* Ordinary snapshot preset buttons */}
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => selectIndex(activeIndex - 1)}
                    disabled={activeIndex <= 0}
                    className="btn-flat disabled:cursor-not-allowed disabled:opacity-45"
                    aria-label={translate("tape.btn.prevAria")}
                  >
                    <Icon name="chevronLeft" size={16} />
                    <span>{translate("tape.btn.prev")}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => selectIndex(0)}
                    aria-pressed={activeIndex === 0}
                    className={`btn-flat ${
                      activeIndex === 0 ? "border-[var(--aqua-deep)] bg-[var(--surface-2)] text-[var(--aqua-deep)]" : ""
                    }`}
                  >
                    {translate("tape.btn.beforeShrink", { date: baselinePoint.date.slice(5) })}
                  </button>
                  {scd2Index >= 0 ? (
                    <button
                      type="button"
                      onClick={() => selectIndex(scd2Index)}
                      aria-pressed={activeIndex === scd2Index}
                      className={`btn-flat ${
                        activeIndex === scd2Index
                          ? "border-[var(--alert)] bg-[var(--surface-2)] text-[var(--alert)]"
                          : ""
                      }`}
                    >
                      {translate("tape.btn.scd2Shift", { date: history[scd2Index].date.slice(5) })}
                    </button>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => selectIndex(maxIdx)}
                    aria-pressed={activeIndex === maxIdx}
                    className={`btn-flat ${
                      activeIndex === maxIdx
                        ? "border-[var(--aqua-deep)] bg-[var(--surface-2)] text-[var(--aqua-deep)]"
                        : ""
                    }`}
                  >
                    {translate("tape.btn.latest", { date: history[maxIdx]?.date.slice(5) ?? "" })}
                  </button>
                  <button
                    type="button"
                    onClick={() => selectIndex(activeIndex + 1)}
                    disabled={activeIndex >= maxIdx}
                    className="btn-flat disabled:cursor-not-allowed disabled:opacity-45"
                    aria-label={translate("tape.btn.nextAria")}
                  >
                    <span>{translate("tape.btn.next")}</span>
                    <Icon name="chevronRight" size={16} />
                  </button>
                </div>
              </div>
            </div>
          </div>

          {/* Evidence Stamps & Readout Tray */}
          <div className="flex flex-col justify-between gap-4 lg:col-span-4">
            <div className="rounded-[4px] border border-[var(--hairline)] bg-[var(--surface-2)] p-4">
              <p className="text-xs font-medium uppercase tracking-wider text-[var(--muted)]">
                {translate("tape.assayHeading")}
              </p>
              <dl className="mt-3 space-y-2.5 text-xs">
                <div className="flex items-center justify-between border-b border-[var(--hairline)] pb-2">
                  <dt className="text-[var(--muted)]">{translate("tape.assay.packageSize")}</dt>
                  <dd
                    className={`num text-sm font-semibold ${
                      hasScd2Shift ? "text-[var(--alert)]" : "text-[var(--ink)]"
                    }`}
                  >
                    {activePoint.size_label}
                  </dd>
                </div>
                <div className="flex items-center justify-between border-b border-[var(--hairline)] pb-2">
                  <dt className="text-[var(--muted)]">{translate("tape.assay.shelfSticker")}</dt>
                  <dd className="num text-sm font-semibold text-[var(--ink)]">
                    ${activePoint.shelf_price.toFixed(2)}
                  </dd>
                </div>
                <div className="flex items-center justify-between">
                  <dt className="text-[var(--muted)]">{translate("tape.assay.unitPrice")}</dt>
                  <dd className="num text-sm font-semibold text-[var(--aqua-deep)]">
                    {formatUnitPrice(activePoint.unit_price, product.unit_label, locale)}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="space-y-2.5">
              <p className="text-xs font-medium uppercase tracking-wider text-[var(--muted)]">
                {translate("tape.stampsHeading")}
              </p>

              <div
                className={`rounded-[2px] border px-3 py-2.5 transition-opacity duration-[var(--dur-ui)] ${
                  hasScd2Shift
                    ? "border-[var(--alert)] bg-[var(--surface)]"
                    : "border-dashed border-[var(--hairline)] bg-[var(--bg)] opacity-55"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`num -rotate-1 inline-block border px-1.5 py-0.5 text-[11px] font-semibold tracking-wider ${
                      hasScd2Shift
                        ? "border-[var(--alert)] text-[var(--alert)]"
                        : "border-[var(--hairline-strong)] text-[var(--muted)]"
                    }`}
                  >
                    {translate("tape.stamp.scd2Title")}
                  </span>
                  <span className="num text-xs text-[var(--muted)]">
                    {scd2Index >= 0 ? history[scd2Index].date : translate("tape.stamp.none")}
                  </span>
                </div>
                <p className="mt-1.5 text-xs text-[var(--muted)]">
                  {hasScd2Shift
                    ? translate("tape.stamp.scd2Active", { oldSize: product.old_size, newSize: product.new_size })
                    : translate("tape.stamp.scd2Pending")}
                </p>
              </div>

              <div
                className={`rounded-[2px] border px-3 py-2.5 transition-opacity duration-[var(--dur-ui)] ${
                  hasFlatShelfTag
                    ? "border-[var(--aqua-deep)] bg-[var(--surface)]"
                    : "border-dashed border-[var(--hairline)] bg-[var(--bg)] opacity-55"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`num rotate-1 inline-block border px-1.5 py-0.5 text-[11px] font-semibold tracking-wider ${
                      hasFlatShelfTag
                        ? "border-[var(--aqua-deep)] text-[var(--aqua-deep)]"
                        : "border-[var(--hairline-strong)] text-[var(--muted)]"
                    }`}
                  >
                    {translate("tape.stamp.flatTitle")}
                  </span>
                  <span className="num text-xs text-[var(--muted)]">
                    ${activePoint.shelf_price.toFixed(2)}
                  </span>
                </div>
                <p className="mt-1.5 text-xs text-[var(--muted)]">
                  {hasFlatShelfTag
                    ? translate("tape.stamp.flatActive", { price: `$${baselinePoint.shelf_price.toFixed(2)}` })
                    : translate("tape.stamp.flatPending")}
                </p>
              </div>

              <div
                className={`rounded-[2px] border px-3 py-2.5 transition-opacity duration-[var(--dur-ui)] ${
                  hasP90Breach
                    ? "border-[var(--alert)] bg-[var(--surface)]"
                    : "border-dashed border-[var(--hairline)] bg-[var(--bg)] opacity-55"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`num -rotate-1 inline-block border px-1.5 py-0.5 text-[11px] font-semibold tracking-wider ${
                      hasP90Breach
                        ? "border-[var(--alert)] text-[var(--alert)]"
                        : "border-[var(--hairline-strong)] text-[var(--muted)]"
                    }`}
                  >
                    {translate("tape.event.p90Breach")}
                  </span>
                  <span className="num text-xs text-[var(--muted)]">
                    {product.p90_anomaly ? "Flagged" : "Within band"}
                  </span>
                </div>
                <p className="mt-1.5 text-xs text-[var(--muted)]">
                  {hasP90Breach
                    ? "Observed unit price exceeded conformal 90th percentile upper bound."
                    : product.p90_anomaly
                      ? "Flagged at latest date; scrub to end to view breach."
                      : "Observed unit price remains inside the conformal P90 bound."}
                </p>
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
