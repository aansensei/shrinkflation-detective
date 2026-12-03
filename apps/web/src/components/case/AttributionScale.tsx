"use client";

import { useI18n } from "@/i18n/context";

import { useMemo, useState } from "react";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { Icon } from "@/components/Icon";
import { useTween } from "@/hooks/useTween";
import type { ShapBreakdown } from "@/lib/types";

interface AttributionScaleProps {
  productId: string;
  unitLabel: string;
  shap: ShapBreakdown;
}

type DriverKey = "package_shrinkage" | "macro_cost_push" | "retailer_repricing";

interface DriverRow {
  key: DriverKey;
  label: string;
  shortLabel: string;
  mechanism: string;
  value: number;
  fill: string;
  textClass: string;
}

function formatSignedPrice(value: number): string {
  const rounded = Number(value.toFixed(4));
  if (rounded < 0) return `-$${Math.abs(rounded).toFixed(4)}`;
  return `+$${rounded.toFixed(4)}`;
}

/**
 * Mechanical jeweller's balance scale visualizing exact TreeSHAP additivity:
 * macro_cost_push + package_shrinkage + retailer_repricing === predicted_unit_price - base_value.
 */
export function AttributionScale({ productId, unitLabel, shap }: AttributionScaleProps) {
  const { t: translate, tRich, formatUnitPrice: unitPrice, formatSignedUsd } = useI18n();
  const [selectedDriver, setSelectedDriver] = useState<DriverKey | null>(null);

  const drivers: DriverRow[] = useMemo(
    () => [
      {
        key: "package_shrinkage",
        label: translate("scale.driver.shrinkage.label"),
        shortLabel: translate("scale.driver.shrinkage.short"),
        mechanism: translate("scale.driver.shrinkage.mechanism"),
        value: shap.package_shrinkage,
        fill: "var(--alert-fill)",
        textClass: "text-[var(--alert)]",
      },
      {
        key: "macro_cost_push",
        label: translate("scale.driver.macro.label"),
        shortLabel: translate("scale.driver.macro.short"),
        mechanism: translate("scale.driver.macro.mechanism"),
        value: shap.macro_cost_push,
        fill: "var(--aqua-deep)",
        textClass: "text-[var(--aqua-deep)]",
      },
      {
        key: "retailer_repricing",
        label: translate("scale.driver.repricing.label"),
        shortLabel: translate("scale.driver.repricing.short"),
        mechanism: translate("scale.driver.repricing.mechanism"),
        value: shap.retailer_repricing,
        fill: "var(--sea)",
        textClass: "text-[var(--ink)]",
      },
    ],
    [shap, translate],
  );

  const driverSum = Number(
    (shap.macro_cost_push + shap.package_shrinkage + shap.retailer_repricing).toFixed(4),
  );
  const netDelta = Number((shap.predicted_unit_price - shap.base_value).toFixed(4));
  const isExactParity = Math.abs(driverSum - netDelta) < 0.0002;

  const targetTiltDeg = useMemo(() => {
    if (shap.base_value <= 0) return 0;
    const raw = (netDelta / shap.base_value) * 62;
    return Math.max(-14, Math.min(14, raw));
  }, [netDelta, shap.base_value]);

  const [animatedTilt] = useTween([targetTiltDeg], productId, 480);

  const absTotal = drivers.reduce((acc, d) => acc + Math.abs(d.value), 0);

  const fulcrumX = 180;
  const fulcrumY = 76;
  const armSpan = 104;
  const leftHookX = fulcrumX - armSpan;
  const rightHookX = fulcrumX + armSpan;

  const selectedMeta = drivers.find((d) => d.key === selectedDriver) ?? null;

  return (
    <section id="attribution" className="panel p-4 sm:p-6" aria-labelledby="attribution-scale-heading">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 basis-full sm:flex-1">
          <div className="flex flex-wrap items-center gap-2 text-xs font-medium uppercase tracking-wider text-[var(--aqua-deep)]">
            <Icon name="scale" size={16} />
            <span>{translate("scale.kicker")}</span>
          </div>
          <h2
            id="attribution-scale-heading"
            className="font-serif mt-1.5 text-lg font-medium leading-snug text-[var(--ink)] sm:text-xl"
          >
            {translate("scale.heading")}
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-[var(--muted)]">
            {tRich("scale.lead", {
              treeShap: <GlossaryTerm term="TreeSHAP" />,
              baseValue: unitPrice(shap.base_value, unitLabel),
              predictedPrice: unitPrice(shap.predicted_unit_price, unitLabel),
              netDelta: formatSignedUsd(netDelta),
            })}
          </p>
        </div>

        <span
          className={`num inline-flex min-h-[32px] items-center gap-1.5 rounded-[2px] border px-2.5 py-1 text-xs ${
            isExactParity
              ? "border-[var(--hairline-strong)] bg-[var(--surface-2)] text-[var(--aqua-deep)]"
              : "border-[var(--alert)] bg-[var(--surface)] text-[var(--alert)]"
          }`}
        >
          <Icon name={isExactParity ? "check" : "alert"} size={14} />
          <span>
            {formatSignedPrice(driverSum)} = {formatSignedPrice(netDelta)}
          </span>
        </span>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Mechanical Balance Scale SVG */}
        <div className="lg:col-span-5">
          <div className="rounded-[4px] border border-[var(--hairline)] bg-[var(--bg)] p-3 sm:p-4">
            <svg
              viewBox="0 0 360 242"
              className="block h-auto w-full"
              role="img"
              aria-label={`Balance scale showing baseline $${shap.base_value.toFixed(4)} on the left pan against predicted $${shap.predicted_unit_price.toFixed(4)} on the right pan, tilting ${animatedTilt.toFixed(1)} degrees toward the added drivers`}
            >
              {/* Base pedestal */}
              <rect
                x={124}
                y={214}
                width={112}
                height={10}
                rx={2}
                fill="var(--surface-2)"
                stroke="var(--hairline-strong)"
                strokeWidth={1.25}
              />
              <rect
                x={175}
                y={76}
                width={10}
                height={138}
                fill="var(--surface)"
                stroke="var(--ink)"
                strokeWidth={1.25}
              />

              {/* Degree dial behind fulcrum */}
              <path
                d="M 146 66 A 34 34 0 0 1 214 66"
                fill="none"
                stroke="var(--hairline-strong)"
                strokeWidth={1.25}
              />
              <line
                x1={fulcrumX}
                y1={36}
                x2={fulcrumX}
                y2={44}
                stroke="var(--muted)"
                strokeWidth={1.25}
              />

              {/* Tilting Beam + Plumb Pans */}
              <g transform={`rotate(${animatedTilt}, ${fulcrumX}, ${fulcrumY})`}>
                {/* Fulcrum needle */}
                <line
                  x1={fulcrumX}
                  y1={fulcrumY}
                  x2={fulcrumX}
                  y2={40}
                  stroke="var(--aqua-deep)"
                  strokeWidth={2}
                />
                {/* Main balance beam */}
                <line
                  x1={leftHookX}
                  y1={fulcrumY}
                  x2={rightHookX}
                  y2={fulcrumY}
                  stroke="var(--ink)"
                  strokeWidth={3.5}
                  strokeLinecap="round"
                />
                <circle
                  cx={fulcrumX}
                  cy={fulcrumY}
                  r={6}
                  fill="var(--surface)"
                  stroke="var(--ink)"
                  strokeWidth={2}
                />
                <circle cx={leftHookX} cy={fulcrumY} r={3.5} fill="var(--aqua-deep)" />
                <circle cx={rightHookX} cy={fulcrumY} r={3.5} fill="var(--aqua-deep)" />

                {/* Left Pan: Baseline (counter-rotated so it hangs vertically) */}
                <g transform={`rotate(${-animatedTilt}, ${leftHookX}, ${fulcrumY})`}>
                  <line
                    x1={leftHookX}
                    y1={fulcrumY}
                    x2={leftHookX - 30}
                    y2={fulcrumY + 78}
                    stroke="var(--muted)"
                    strokeWidth={1.25}
                  />
                  <line
                    x1={leftHookX}
                    y1={fulcrumY}
                    x2={leftHookX + 30}
                    y2={fulcrumY + 78}
                    stroke="var(--muted)"
                    strokeWidth={1.25}
                  />
                  <rect
                    x={leftHookX - 24}
                    y={fulcrumY + 52}
                    width={48}
                    height={26}
                    rx={2}
                    fill="var(--surface-2)"
                    stroke="var(--ink)"
                    strokeWidth={1.5}
                  />
                  <text
                    x={leftHookX}
                    y={fulcrumY + 69}
                    textAnchor="middle"
                    fontSize="10"
                    fontFamily="var(--font-mono), monospace"
                    fontWeight="600"
                    fill="var(--ink)"
                  >
                    {translate("scale.svgBase")}
                  </text>
                  <path
                    d={`M ${leftHookX - 38} ${fulcrumY + 78} Q ${leftHookX} ${fulcrumY + 89} ${leftHookX + 38} ${fulcrumY + 78} Z`}
                    fill="var(--surface)"
                    stroke="var(--ink)"
                    strokeWidth={1.5}
                  />
                  <text
                    x={leftHookX}
                    y={fulcrumY + 104}
                    textAnchor="middle"
                    fontSize="10.5"
                    fontFamily="var(--font-mono), monospace"
                    fill="var(--muted)"
                  >
                    ${shap.base_value.toFixed(4)}
                  </text>
                </g>

                {/* Right Pan: Baseline + 3 TreeSHAP Weights */}
                <g transform={`rotate(${-animatedTilt}, ${rightHookX}, ${fulcrumY})`}>
                  <line
                    x1={rightHookX}
                    y1={fulcrumY}
                    x2={rightHookX - 30}
                    y2={fulcrumY + 78}
                    stroke="var(--muted)"
                    strokeWidth={1.25}
                  />
                  <line
                    x1={rightHookX}
                    y1={fulcrumY}
                    x2={rightHookX + 30}
                    y2={fulcrumY + 78}
                    stroke="var(--muted)"
                    strokeWidth={1.25}
                  />

                  {/* Base reference block */}
                  <rect
                    x={rightHookX - 24}
                    y={fulcrumY + 60}
                    width={48}
                    height={18}
                    rx={1.5}
                    fill="var(--surface-2)"
                    stroke="var(--hairline-strong)"
                    strokeWidth={1.25}
                  />

                  {/* Stacked driver weights */}
                  {(() => {
                    let cursorY = fulcrumY + 60;
                    const maxStackPx = 42;
                    return drivers.map((driver) => {
                      const share = absTotal > 0 ? Math.abs(driver.value) / absTotal : 1 / 3;
                      const blockH = Math.max(8, Math.round(share * maxStackPx));
                      cursorY -= blockH + 1;
                      const isDimmed = selectedDriver !== null && selectedDriver !== driver.key;
                      return (
                        <g
                          key={driver.key}
                          onClick={() =>
                            setSelectedDriver((prev) => (prev === driver.key ? null : driver.key))
                          }
                          className="cursor-pointer"
                          opacity={isDimmed ? 0.35 : 1}
                        >
                          <rect
                            x={rightHookX - 22}
                            y={cursorY}
                            width={44}
                            height={blockH}
                            rx={1.5}
                            fill={driver.fill}
                            stroke="var(--ink)"
                            strokeWidth={selectedDriver === driver.key ? 1.75 : 0.9}
                          />
                        </g>
                      );
                    });
                  })()}

                  <path
                    d={`M ${rightHookX - 38} ${fulcrumY + 78} Q ${rightHookX} ${fulcrumY + 89} ${rightHookX + 38} ${fulcrumY + 78} Z`}
                    fill="var(--surface)"
                    stroke="var(--ink)"
                    strokeWidth={1.5}
                  />
                  <text
                    x={rightHookX}
                    y={fulcrumY + 104}
                    textAnchor="middle"
                    fontSize="10.5"
                    fontFamily="var(--font-mono), monospace"
                    fontWeight="600"
                    fill="var(--ink)"
                  >
                    ${shap.predicted_unit_price.toFixed(4)}
                  </text>
                </g>
              </g>
            </svg>

            <div className="mt-2 rounded-[2px] border border-[var(--hairline)] bg-[var(--surface)] px-3 py-2 text-xs">
              {selectedMeta ? (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className={`font-semibold ${selectedMeta.textClass}`}>
                      {selectedMeta.label}:{" "}
                    </span>
                    <span className="text-[var(--muted)]">{selectedMeta.mechanism}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedDriver(null)}
                    className="min-h-[32px] px-1 text-xs font-medium text-[var(--aqua-deep)] underline underline-offset-4"
                  >
                    {translate("scale.showAll")}
                  </button>
                </div>
              ) : (
                <p className="text-[var(--muted)]">
                  {translate("scale.hint")}
                </p>
              )}
            </div>
          </div>
        </div>

        {/* Exact Tabular Breakdown */}
        <div className="lg:col-span-7">
          <div className="overflow-x-auto rounded-[2px] border border-[var(--hairline)]">
            <table className="w-full border-collapse text-left text-xs sm:text-sm">
              <thead>
                <tr className="border-b border-[var(--hairline)] bg-[var(--surface-2)] text-[var(--muted)]">
                  <th scope="col" className="px-3 py-2.5 text-xs font-medium">
                    {translate("scale.col.component")}
                  </th>
                  <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-right text-xs font-medium">
                    {translate("scale.col.amount", { unit: unitLabel })}
                  </th>
                  <th scope="col" className="whitespace-nowrap px-3 py-2.5 text-right text-xs font-medium">
                    {translate("scale.col.share")}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-[var(--hairline)] bg-[var(--surface)]">
                  <td className="px-3 py-2.5 font-medium text-[var(--ink)]">
                    {tRich("scale.row.base", { code: <code className="num text-xs">base_value</code> })}
                  </td>
                  <td className="num whitespace-nowrap px-3 py-2.5 text-right text-[var(--ink)]">
                    ${shap.base_value.toFixed(4)}
                  </td>
                  <td className="num whitespace-nowrap px-3 py-2.5 text-right text-[var(--muted)]">
                    {translate("scale.row.anchor")}
                  </td>
                </tr>

                {drivers.map((driver) => {
                  const sharePct =
                    netDelta !== 0 ? (driver.value / netDelta) * 100 : 0;
                  const isSelected = selectedDriver === driver.key;
                  return (
                    <tr
                      key={driver.key}
                      className={`border-b border-[var(--hairline)] transition-colors ${
                        isSelected ? "bg-[var(--surface-2)]" : "bg-[var(--bg)]"
                      }`}
                    >
                      <td className="px-3 py-2">
                        <button
                          type="button"
                          onClick={() =>
                            setSelectedDriver((prev) => (prev === driver.key ? null : driver.key))
                          }
                          aria-pressed={isSelected}
                          className="flex min-h-[44px] w-full items-center gap-2.5 text-left text-[var(--ink)] hover:text-[var(--aqua-deep)]"
                        >
                          <span
                            className="inline-block h-3 w-3 shrink-0 rounded-[1px] border border-[var(--ink)]/30"
                            style={{ backgroundColor: driver.fill }}
                            aria-hidden="true"
                          />
                          <span>
                            <span className="block font-medium">{driver.label}</span>
                            <span className="block text-xs text-[var(--muted)]">
                              {driver.mechanism}
                            </span>
                          </span>
                        </button>
                      </td>
                      <td className={`num whitespace-nowrap px-3 py-2.5 text-right font-semibold ${driver.textClass}`}>
                        {formatSignedPrice(driver.value)}
                      </td>
                      <td className="num whitespace-nowrap px-3 py-2.5 text-right text-[var(--muted)]">
                        {sharePct.toFixed(1)}%
                      </td>
                    </tr>
                  );
                })}

                <tr className="border-b border-[var(--hairline)] bg-[var(--surface-2)]">
                  <td className="px-3 py-2.5 font-medium text-[var(--ink)]">
                    {tRich("scale.row.sum", { code: <code className="num text-xs">predicted - base</code> })}
                  </td>
                  <td className="num whitespace-nowrap px-3 py-2.5 text-right font-semibold text-[var(--aqua-deep)]">
                    {formatSignedPrice(driverSum)}
                  </td>
                  <td className="num whitespace-nowrap px-3 py-2.5 text-right font-semibold text-[var(--aqua-deep)]">
                    100.0%
                  </td>
                </tr>

                <tr className="bg-[var(--surface)]">
                  <td className="px-3 py-3 font-semibold text-[var(--ink)]">
                    {translate("scale.row.predicted")}
                  </td>
                  <td className="num whitespace-nowrap px-3 py-3 text-right text-base font-semibold text-[var(--ink)]">
                    ${shap.predicted_unit_price.toFixed(4)}
                  </td>
                  <td className="num whitespace-nowrap px-3 py-3 text-right text-xs text-[var(--muted)]">
                    {translate("scale.row.exactBalance")}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}
