"use client";

import { useId, useMemo } from "react";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { Icon } from "@/components/Icon";
import { parsePackageSize } from "@/components/case/TapeMeasureScrubber";
import type { ForecastPoint, WallOfShameItem } from "@/lib/types";

interface CounterfactualAssayProps {
  product: WallOfShameItem;
  verdict: "BUY" | "WAIT";
  dropProbability: number;
  expectedSavingsPct: number;
  forecast14d: ForecastPoint[];
}

/**
 * Original Idea #7: Counterfactual "Honest Price" Tag, Six-Purchase Specimen Strip,
 * and 14-Day Conformal Buy/Wait Timing Horizon.
 */
export function CounterfactualAssay({
  product,
  verdict,
  dropProbability,
  expectedSavingsPct,
  forecast14d,
}: CounterfactualAssayProps) {
  const hatchId = useId();
  const isWait = verdict === "WAIT";

  const assay = useMemo(() => {
    const oldSize = parsePackageSize(product.old_size);
    const newSize = parsePackageSize(product.new_size);
    const ratio = oldSize.value > 0 ? Math.min(1, newSize.value / oldSize.value) : 1;
    const honestPrice = product.shelf_price * ratio;
    const silentMarkup = Math.max(0, product.shelf_price - honestPrice);
    const deliveredOldPacks = 6 * ratio;
    const missingUnitsSixTrips = 6 * Math.max(0, oldSize.value - newSize.value);
    const missingSpendSixTrips = silentMarkup * 6;
    return {
      unit: oldSize.unit || newSize.unit,
      ratio,
      honestPrice,
      silentMarkup,
      deliveredOldPacks,
      missingUnitsSixTrips,
      missingSpendSixTrips,
    };
  }, [product.new_size, product.old_size, product.shelf_price]);

  const horizon = useMemo(() => {
    if (forecast14d.length === 0) {
      return {
        minP10: product.unit_price_display * 0.9,
        endP50: product.unit_price_display,
        maxP90: product.unit_price_display * 1.1,
        domainMin: product.unit_price_display * 0.88,
        domainMax: product.unit_price_display * 1.12,
      };
    }
    const minP10 = Math.min(...forecast14d.map((f) => f.p10));
    const endP50 = forecast14d[forecast14d.length - 1].p50;
    const maxP90 = Math.max(...forecast14d.map((f) => f.p90));
    const rawMin = Math.min(minP10, product.unit_price_display);
    const rawMax = Math.max(maxP90, product.unit_price_display);
    const pad = Math.max(0.0005, (rawMax - rawMin) * 0.14);
    return {
      minP10,
      endP50,
      maxP90,
      domainMin: Math.max(0, rawMin - pad),
      domainMax: rawMax + pad,
    };
  }, [forecast14d, product.unit_price_display]);

  const toPct = (val: number) => {
    const span = horizon.domainMax - horizon.domainMin;
    if (span <= 0) return 50;
    return Math.min(97, Math.max(3, ((val - horizon.domainMin) / span) * 100));
  };

  const p10Pct = toPct(horizon.minP10);
  const p50Pct = toPct(horizon.endP50);
  const p90Pct = toPct(horizon.maxP90);
  const currentPct = toPct(product.unit_price_display);

  return (
    <section id="basket-assay" className="panel p-4 sm:p-6" aria-labelledby="counterfactual-heading">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 basis-full sm:flex-1">
          <div className="flex flex-wrap items-center gap-2 text-xs font-medium uppercase tracking-wider text-[var(--aqua-deep)]">
            <Icon name="receipt" size={16} />
            <span>Counterfactual Price Tag and 14-Day Timing Horizon</span>
          </div>
          <h2
            id="counterfactual-heading"
            className="font-serif mt-1.5 text-lg font-medium leading-snug text-[var(--ink)] sm:text-xl"
          >
            What this smaller pack would cost at the old unit rate, and whether to buy now or wait
          </h2>
        </div>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left: Honest Price Tag + Six-Purchase Specimen Strip */}
        <div className="rounded-[4px] border border-[var(--hairline)] bg-[var(--bg)] p-4 lg:col-span-7">
          <p className="text-xs font-medium uppercase tracking-wider text-[var(--muted)]">
            1. Counterfactual Honest-Weight Tag
          </p>

          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-[2px] border border-dashed border-[var(--hairline-strong)] bg-[var(--surface)] p-3.5">
              <span className="block text-xs text-[var(--muted)]">
                If unit price stayed flat ({product.new_size})
              </span>
              <span className="num mt-1 block text-2xl font-semibold text-[var(--muted)] line-through decoration-[var(--alert)]/70">
                ${assay.honestPrice.toFixed(2)}
              </span>
              <span className="mt-1 block text-xs text-[var(--muted)]">
                Fair parity for {product.new_size} at original rate
              </span>
            </div>

            <div className="rounded-[2px] border border-[var(--alert)] bg-[var(--surface)] p-3.5">
              <span className="block text-xs font-medium text-[var(--alert)]">
                Actual shelf sticker ({product.new_size})
              </span>
              <span className="num mt-1 block text-2xl font-semibold text-[var(--ink)]">
                ${product.shelf_price.toFixed(2)}
              </span>
              <span className="num mt-1 block text-xs font-medium text-[var(--alert)]">
                +${assay.silentMarkup.toFixed(2)} hidden markup per pack (
                +{product.unit_price_inflation_pct.toFixed(2)}%)
              </span>
            </div>
          </div>

          <div className="mt-5 border-t border-[var(--hairline)] pt-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="text-xs font-medium uppercase tracking-wider text-[var(--muted)]">
                2. Six-Purchase Specimen Strip
              </p>
              <p className="num text-xs font-semibold text-[var(--ink)]">
                {assay.deliveredOldPacks.toFixed(2)} of 6.00 old packs received
              </p>
            </div>
            <p className="mt-1 text-xs text-[var(--muted)]">
              Across 6 routine trips at {product.new_size}, you pay for 6 full packs but take home{" "}
              <span className="num text-[var(--alert)]">
                {assay.missingUnitsSixTrips.toFixed(1)} {assay.unit}
              </span>{" "}
              less (<span className="num text-[var(--alert)]">${assay.missingSpendSixTrips.toFixed(2)}</span>{" "}
              silent surcharge).
            </p>

            <svg
              viewBox="0 0 360 92"
              className="mt-3 block h-auto w-full"
              role="img"
              aria-label={`Six purchase specimen strip showing ${assay.deliveredOldPacks.toFixed(2)} of 6.00 old packages delivered across six trips`}
            >
              <defs>
                <pattern
                  id={hatchId}
                  width="5"
                  height="5"
                  patternTransform="rotate(45 0 0)"
                  patternUnits="userSpaceOnUse"
                >
                  <line
                    x1="0"
                    y1="0"
                    x2="0"
                    y2="5"
                    stroke="var(--alert-fill)"
                    strokeWidth="1.4"
                    strokeOpacity="0.6"
                  />
                </pattern>
              </defs>

              {Array.from({ length: 6 }, (_, idx) => {
                const slotX = 12 + idx * 57;
                const slotW = 46;
                const slotH = 44;
                const slotY = 8;
                const fillFrac = Math.max(0, Math.min(1, assay.deliveredOldPacks - idx));
                const filledW = slotW * fillFrac;
                const missingW = slotW - filledW;
                return (
                  <g key={idx}>
                    <rect
                      x={slotX}
                      y={slotY}
                      width={slotW}
                      height={slotH}
                      rx={2}
                      fill="var(--surface)"
                      stroke="var(--hairline-strong)"
                      strokeWidth={1.25}
                    />
                    {filledW > 0.5 ? (
                      <rect
                        x={slotX}
                        y={slotY}
                        width={filledW}
                        height={slotH}
                        rx={1.5}
                        fill="var(--surface-2)"
                        stroke="var(--aqua-deep)"
                        strokeWidth={1.25}
                      />
                    ) : null}
                    {missingW > 0.5 ? (
                      <g>
                        <rect
                          x={slotX + filledW}
                          y={slotY}
                          width={missingW}
                          height={slotH}
                          fill="var(--alert-fill)"
                          fillOpacity={0.2}
                        />
                        <rect
                          x={slotX + filledW}
                          y={slotY}
                          width={missingW}
                          height={slotH}
                          fill={`url(#${hatchId})`}
                          stroke="var(--alert-fill)"
                          strokeWidth={1}
                        />
                      </g>
                    ) : null}
                    <text
                      x={slotX + slotW / 2}
                      y={slotY + 26}
                      textAnchor="middle"
                      fontSize="10"
                      fontFamily="var(--font-mono), monospace"
                      fontWeight="600"
                      fill={fillFrac < 0.99 ? "var(--alert)" : "var(--ink)"}
                    >
                      #{idx + 1}
                    </text>
                  </g>
                );
              })}

              {/* Caliper summary line underneath the 6 specimens */}
              <line
                x1={12}
                y1={68}
                x2={343}
                y2={68}
                stroke="var(--hairline-strong)"
                strokeWidth={1.5}
              />
              <line
                x1={12}
                y1={68}
                x2={12 + 331 * (assay.deliveredOldPacks / 6)}
                y2={68}
                stroke="var(--aqua-deep)"
                strokeWidth={3}
              />
              <circle
                cx={12 + 331 * (assay.deliveredOldPacks / 6)}
                cy={68}
                r={3.5}
                fill="var(--alert-fill)"
              />
              <text
                x={12}
                y={84}
                fontSize="9.5"
                fontFamily="var(--font-mono), monospace"
                fill="var(--muted)"
              >
                0.00 packs
              </text>
              <text
                x={178}
                y={84}
                textAnchor="middle"
                fontSize="10"
                fontFamily="var(--font-mono), monospace"
                fontWeight="600"
                fill="var(--ink)"
              >
                Delivered: {assay.deliveredOldPacks.toFixed(2)} / 6.00
              </text>
              <text
                x={343}
                y={84}
                textAnchor="end"
                fontSize="9.5"
                fontFamily="var(--font-mono), monospace"
                fill="var(--alert)"
              >
                6.00 paid
              </text>
            </svg>
          </div>
        </div>

        {/* Right: 14-Day Conformal Buy/Wait Timing Horizon */}
        <div className="flex flex-col justify-between rounded-[4px] border border-[var(--hairline)] bg-[var(--surface)] p-4 lg:col-span-5">
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-medium uppercase tracking-wider text-[var(--muted)]">
                3. 14-Day Buy / Wait Horizon
              </p>
              <span
                className={`inline-flex min-h-[32px] items-center gap-1.5 rounded-[2px] border px-2.5 py-1 text-xs font-semibold ${
                  isWait
                    ? "border-[var(--alert)] bg-[var(--surface-2)] text-[var(--alert)]"
                    : "border-[var(--aqua-deep)] bg-[var(--surface-2)] text-[var(--aqua-deep)]"
                }`}
              >
                <Icon name={isWait ? "clock" : "check"} size={16} />
                <span>Verdict: {verdict}</span>
              </span>
            </div>

            <p className="mt-2 text-xs leading-relaxed text-[var(--muted)]">
              {isWait
                ? "Current unit price sits near the upper edge of the 14-day conformal band. Waiting for a promotional cycle is favored."
                : "Current unit price tracks close to its 14-day conformal floor, leaving limited expected savings from waiting."}
            </p>

            {/* Horizontal P10 / P50 / P90 Conformal Ruler */}
            <div className="mt-5 rounded-[2px] border border-[var(--hairline)] bg-[var(--bg)] p-3.5">
              <div className="flex items-center justify-between text-xs text-[var(--muted)]">
                <span>
                  <GlossaryTerm term="P10" /> / <GlossaryTerm term="P50" /> /{" "}
                  <GlossaryTerm term="P90" /> Ruler
                </span>
                <span className="num text-[var(--ink)]">{product.unit_label}</span>
              </div>

              <div className="relative mt-6 mb-5 h-7">
                {/* Full scale track */}
                <div className="absolute inset-x-0 top-3 h-1.5 rounded-[1px] bg-[var(--hairline)]" />

                {/* Conformal P10 to P90 band */}
                <div
                  className="absolute top-2 h-3.5 rounded-[1px] border border-[var(--sea)] bg-[var(--aqua)]/35"
                  style={{
                    left: `${Math.min(p10Pct, p90Pct)}%`,
                    width: `${Math.max(4, Math.abs(p90Pct - p10Pct))}%`,
                  }}
                />

                {/* P50 median tick */}
                <div
                  className="absolute top-0.5 h-6 w-0.5 bg-[var(--aqua-deep)]"
                  style={{ left: `${p50Pct}%` }}
                  title={`P50 median: $${horizon.endP50.toFixed(4)}`}
                />

                {/* Current unit price pin */}
                <div
                  className="absolute -top-2 flex -translate-x-1/2 flex-col items-center"
                  style={{ left: `${currentPct}%` }}
                >
                  <span className="h-3 w-3 rounded-full border-2 border-[var(--surface)] bg-[var(--alert-fill)]" />
                  <span className="mt-5 h-2 w-0.5 bg-[var(--alert)]" />
                </div>
              </div>

              <dl className="grid grid-cols-3 gap-2 border-t border-[var(--hairline)] pt-2.5 text-xs">
                <div>
                  <dt className="text-[var(--muted)]">P10 Floor</dt>
                  <dd className="num mt-0.5 font-semibold text-[var(--aqua-deep)]">
                    ${horizon.minP10.toFixed(4)}
                  </dd>
                </div>
                <div className="text-center">
                  <dt className="text-[var(--muted)]">P50 Median</dt>
                  <dd className="num mt-0.5 font-semibold text-[var(--ink)]">
                    ${horizon.endP50.toFixed(4)}
                  </dd>
                </div>
                <div className="text-right">
                  <dt className="text-[var(--muted)]">P90 Upper</dt>
                  <dd className="num mt-0.5 font-semibold text-[var(--alert)]">
                    ${horizon.maxP90.toFixed(4)}
                  </dd>
                </div>
              </dl>
            </div>
          </div>

          <dl className="mt-4 space-y-2.5 border-t border-[var(--hairline)] pt-3 text-xs">
            <div className="flex items-center justify-between">
              <dt className="text-[var(--muted)]">14-Day Drop Probability</dt>
              <dd className="num text-sm font-semibold text-[var(--aqua-deep)]">
                {(dropProbability * 100).toFixed(0)}%
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-[var(--muted)]">Expected Savings if Waiting</dt>
              <dd className="num text-sm font-semibold text-[var(--aqua-deep)]">
                {expectedSavingsPct.toFixed(1)}%
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-[var(--muted)]">
                Interval Calibration (<GlossaryTerm term="CQR" />)
              </dt>
              <dd className="num text-xs text-[var(--ink)]">80% nominal target</dd>
            </div>
          </dl>
        </div>
      </div>
    </section>
  );
}
