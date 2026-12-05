"use client";

import { useId } from "react";
import type { PackageShape } from "@/lib/packageIllustration";

export interface PackageSpecimenSvgProps {
  productId: string;
  brand: string;
  sizeLabel: string;
  weightDeltaPct: number | null;
  shape?: PackageShape;
  revealBadge?: string;
  revealed: boolean;
  unshrunkSpecimen?: boolean;
  subtleClue?: boolean;
  className?: string;
}

interface BoxGeometry {
  x: number;
  y: number;
  w: number;
  h: number;
  kind: PackageShape;
  accent: string;
}

function getPackageGeometry(productId: string): BoxGeometry {
  switch (productId) {
    case "sku-nv-001":
      return { x: 42, y: 16, w: 76, h: 98, kind: "pouch", accent: "#D99B38" };
    case "sku-hl-002":
      return { x: 46, y: 16, w: 68, h: 98, kind: "carton", accent: "#2D8A7B" };
    case "sku-cf-003":
      return { x: 32, y: 22, w: 96, h: 88, kind: "tissue", accent: "#4A7C8C" };
    case "sku-br-004":
      return { x: 52, y: 14, w: 56, h: 100, kind: "bottle", accent: "#8A542E" };
    case "sku-sr-006":
      return { x: 24, y: 40, w: 112, h: 52, kind: "box", accent: "#1F8A70" };
    case "sku-cr-008":
    default:
      return { x: 38, y: 26, w: 84, h: 86, kind: "tub", accent: "#2E6F8E" };
  }
}

export function PackageSpecimenSvg({
  productId,
  brand,
  sizeLabel,
  weightDeltaPct,
  revealed,
  unshrunkSpecimen = false,
  subtleClue = false,
  className,
  shape,
  revealBadge,
}: PackageSpecimenSvgProps) {
  const uid = useId().replace(/:/g, "");
  const hatchId = `coral-hatch-${uid}`;
  const shapes: Record<PackageShape, BoxGeometry> = {
    pouch: { x: 42, y: 16, w: 76, h: 98, kind: "pouch", accent: "#D99B38" },
    carton: { x: 46, y: 16, w: 68, h: 98, kind: "carton", accent: "#2D8A7B" },
    tissue: { x: 32, y: 22, w: 96, h: 88, kind: "tissue", accent: "#4A7C8C" },
    bottle: { x: 52, y: 14, w: 56, h: 100, kind: "bottle", accent: "#8A542E" },
    box: { x: 24, y: 40, w: 112, h: 52, kind: "box", accent: "#1F8A70" },
    tub: { x: 38, y: 26, w: 84, h: 86, kind: "tub", accent: "#2E6F8E" },
    jar: { x: 45, y: 15, w: 70, h: 98, kind: "jar", accent: "#AE5F3A" },
    tray: { x: 22, y: 35, w: 116, h: 70, kind: "tray", accent: "#526C98" },
  };
  const geo = shape ? shapes[shape] : getPackageGeometry(productId);
  const lostRatio = weightDeltaPct === null ? 0 : Math.min(0.95, Math.max(0, -weightDeltaPct / 100));
  const lostH = geo.kind === "box" ? 0 : Math.round(geo.h * lostRatio);
  const lostW = geo.kind === "box" ? Math.round(geo.w * lostRatio) : 0;

  const drawX = geo.x;
  const drawY = revealed ? geo.y + lostH : geo.y;
  const drawW = revealed ? geo.w - lostW : geo.w;
  const drawH = revealed ? geo.h - lostH : geo.h;
  const shortBrand = brand.split(" ")[0]?.toUpperCase() || "SAMPLE";
  const bodyTopOffset = geo.kind === "carton" || geo.kind === "tub" ? 15 : geo.kind === "bottle" ? 26 : 10;
  const subtleFillY =
    geo.kind === "box"
      ? geo.y + 8
      : unshrunkSpecimen
        ? geo.y + bodyTopOffset
        : geo.y + bodyTopOffset + Math.max(5, Math.round((geo.h - bodyTopOffset) * lostRatio * 0.55));

  return (
    <svg
      viewBox="0 0 160 128"
      className={className ?? "mx-auto block h-[96px] w-full max-w-[180px] sm:h-[134px]"}
      aria-hidden="true"
    >
      <defs>
        <pattern
          id={hatchId}
          width="6"
          height="6"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(45)"
        >
          <rect width="6" height="6" fill="#FF5A5F" fillOpacity="0.24" />
          <line x1="0" y1="0" x2="0" y2="6" stroke="#FF5A5F" strokeWidth="1.6" strokeOpacity="0.65" />
        </pattern>
      </defs>

      <ellipse cx="80" cy="118" rx="46" ry="5" fill="#0B1F1C" opacity="0.10" />

      {geo.kind === "jar" && <g>
        <rect x={drawX} y={drawY + 8} width={drawW} height={drawH - 8} rx="9"
          fill="var(--surface)" stroke="var(--ink)" strokeWidth="1.5" />
        <rect x={drawX - 2} y={drawY} width={drawW + 4} height="12" rx="3"
          fill="var(--surface-2)" stroke="var(--ink)" strokeWidth="1.5" />
        <path d={`M${drawX + 9} ${drawY + 28} Q80 ${drawY + 40} ${drawX + drawW - 9} ${drawY + 28}`}
          fill="none" stroke={geo.accent} strokeWidth="2" />
        <rect x={drawX + 7} y={drawY + 37} width={drawW - 14} height="36" rx="3"
          fill={geo.accent} fillOpacity="0.18" stroke={geo.accent} />
      </g>}

      {geo.kind === "tray" && <g>
        <rect x={drawX} y={drawY} width={drawW} height={drawH} rx="9"
          fill="var(--surface)" stroke="var(--ink)" strokeWidth="1.5" />
        <rect x={drawX + 5} y={drawY + 5} width={drawW - 10} height={drawH - 10} rx="6"
          fill={geo.accent} fillOpacity="0.12" stroke={geo.accent} />
        {[0, 1, 2, 3, 4, 5].map((index) => <circle key={index}
          cx={drawX + 17 + (index % 3) * 40} cy={drawY + 17 + Math.floor(index / 3) * 35}
          r="7" fill={geo.accent} fillOpacity="0.25" />)}
        <rect x="48" y={drawY + 23} width="64" height="24" rx="2"
          fill="var(--surface)" stroke={geo.accent} />
      </g>}

      {geo.kind === "pouch" && (
        <g>
          <path
            d={`M${drawX + 4} ${drawY} L${drawX + drawW - 4} ${drawY} L${drawX + drawW} ${drawY + drawH - 4} Q${drawX + drawW * 0.5} ${drawY + drawH + 3} ${drawX} ${drawY + drawH - 4} Z`}
            fill="var(--surface)"
            stroke="var(--ink)"
            strokeWidth="1.5"
          />
          <line
            x1={drawX + 4}
            y1={drawY + 9}
            x2={drawX + drawW - 4}
            y2={drawY + 9}
            stroke="var(--hairline-strong)"
            strokeWidth="1"
          />
          <rect
            x={drawX + 8}
            y={drawY + Math.round(drawH * 0.28)}
            width={drawW - 16}
            height={Math.round(drawH * 0.42)}
            rx="2"
            fill={geo.accent}
            fillOpacity="0.18"
            stroke={geo.accent}
            strokeWidth="1"
          />
          <circle cx={drawX + drawW / 2} cy={drawY + Math.round(drawH * 0.49)} r="9" fill={geo.accent} fillOpacity="0.35" />
        </g>
      )}

      {geo.kind === "carton" && (
        <g>
          <polygon
            points={`${drawX},${drawY + 14} ${drawX + 12},${drawY} ${drawX + drawW - 12},${drawY} ${drawX + drawW},${drawY + 14}`}
            fill="var(--surface-2)"
            stroke="var(--ink)"
            strokeWidth="1.5"
          />
          <rect
            x={drawX + drawW - 22}
            y={drawY + 2}
            width="10"
            height="6"
            rx="1"
            fill="var(--aqua-deep)"
          />
          <rect
            x={drawX}
            y={drawY + 14}
            width={drawW}
            height={drawH - 14}
            rx="1"
            fill="var(--surface)"
            stroke="var(--ink)"
            strokeWidth="1.5"
          />
          <rect
            x={drawX + 8}
            y={drawY + 24}
            width={drawW - 16}
            height={Math.max(20, drawH - 42)}
            rx="2"
            fill={geo.accent}
            fillOpacity="0.15"
            stroke={geo.accent}
            strokeWidth="1"
          />
          <path
            d={`M${drawX + drawW / 2} ${drawY + 34} C${drawX + drawW / 2 - 8} ${drawY + 42}, ${drawX + drawW / 2 - 4} ${drawY + 52}, ${drawX + drawW / 2} ${drawY + 54} C${drawX + drawW / 2 + 4} ${drawY + 52}, ${drawX + drawW / 2 + 8} ${drawY + 42}, ${drawX + drawW / 2} ${drawY + 34} Z`}
            fill={geo.accent}
            fillOpacity="0.45"
          />
        </g>
      )}

      {geo.kind === "tissue" && (
        <g>
          <rect
            x={drawX}
            y={drawY}
            width={drawW}
            height={drawH}
            rx="6"
            fill="var(--surface)"
            stroke="var(--ink)"
            strokeWidth="1.5"
          />
          <line
            x1={drawX + drawW / 2}
            y1={drawY + 6}
            x2={drawX + drawW / 2}
            y2={drawY + drawH - 6}
            stroke="var(--hairline-strong)"
            strokeDasharray="3 3"
            strokeWidth="1"
          />
          <ellipse cx={drawX + drawW * 0.26} cy={drawY + 14} rx="14" ry="5" fill="var(--surface-2)" stroke="var(--ink)" strokeWidth="1" />
          <ellipse cx={drawX + drawW * 0.26} cy={drawY + 14} rx="4" ry="1.8" fill="var(--muted)" />
          <ellipse cx={drawX + drawW * 0.74} cy={drawY + 14} rx="14" ry="5" fill="var(--surface-2)" stroke="var(--ink)" strokeWidth="1" />
          <ellipse cx={drawX + drawW * 0.74} cy={drawY + 14} rx="4" ry="1.8" fill="var(--muted)" />
          <rect
            x={drawX + 10}
            y={drawY + Math.round(drawH * 0.36)}
            width={drawW - 20}
            height={Math.round(drawH * 0.34)}
            rx="2"
            fill={geo.accent}
            fillOpacity="0.16"
            stroke={geo.accent}
            strokeWidth="1"
          />
        </g>
      )}

      {geo.kind === "bottle" && (
        <g>
          <rect
            x={drawX + drawW / 2 - 10}
            y={drawY}
            width="20"
            height="10"
            rx="2"
            fill="var(--ink)"
          />
          <path
            d={`M${drawX + drawW / 2 - 8} ${drawY + 10} L${drawX + drawW / 2 + 8} ${drawY + 10} L${drawX + drawW / 2 + 10} ${drawY + 22} Q${drawX + drawW} ${drawY + 30} ${drawX + drawW} ${drawY + 40} L${drawX + drawW} ${drawY + drawH - 4} Q${drawX + drawW} ${drawY + drawH} ${drawX + drawW - 4} ${drawY + drawH} L${drawX + 4} ${drawY + drawH} Q${drawX} ${drawY + drawH} ${drawX} ${drawY + drawH - 4} L${drawX} ${drawY + 40} Q${drawX} ${drawY + 30} ${drawX + drawW / 2 - 10} ${drawY + 22} Z`}
            fill="var(--surface)"
            stroke="var(--ink)"
            strokeWidth="1.5"
          />
          <rect
            x={drawX + 5}
            y={drawY + 36}
            width={drawW - 10}
            height={Math.max(22, drawH - 48)}
            rx="2"
            fill={geo.accent}
            fillOpacity="0.18"
            stroke={geo.accent}
            strokeWidth="1"
          />
        </g>
      )}

      {geo.kind === "box" && (
        <g>
          <rect
            x={drawX}
            y={drawY}
            width={drawW}
            height={drawH}
            rx="3"
            fill="var(--surface)"
            stroke="var(--ink)"
            strokeWidth="1.5"
          />
          <rect
            x={drawX + 8}
            y={drawY + 8}
            width={Math.max(30, drawW - 16)}
            height={drawH - 16}
            rx="2"
            fill={geo.accent}
            fillOpacity="0.16"
            stroke={geo.accent}
            strokeWidth="1"
          />
          <path
            d={`M${drawX + 14} ${drawY + drawH * 0.56} Q${drawX + drawW * 0.45} ${drawY + 18} ${drawX + drawW - 16} ${drawY + drawH * 0.46}`}
            fill="none"
            stroke={geo.accent}
            strokeWidth="2"
          />
        </g>
      )}

      {geo.kind === "tub" && (
        <g>
          <path
            d={`M${drawX + 4} ${drawY + 12} L${drawX + drawW - 4} ${drawY + 12} L${drawX + drawW - 10} ${drawY + drawH} L${drawX + 10} ${drawY + drawH} Z`}
            fill="var(--surface)"
            stroke="var(--ink)"
            strokeWidth="1.5"
          />
          <rect
            x={drawX}
            y={drawY}
            width={drawW}
            height="13"
            rx="3"
            fill="var(--surface-2)"
            stroke="var(--ink)"
            strokeWidth="1.5"
          />
          <rect
            x={drawX + 12}
            y={drawY + 24}
            width={drawW - 24}
            height={Math.max(20, drawH - 36)}
            rx="2"
            fill={geo.accent}
            fillOpacity="0.16"
            stroke={geo.accent}
            strokeWidth="1"
          />
        </g>
      )}

      <text
        x={drawX + drawW / 2}
        y={geo.kind === "box" ? drawY + 25 : drawY + Math.round(drawH * 0.52)}
        textAnchor="middle"
        fill="var(--ink)"
        fontSize={shortBrand.length >= 10 ? 7 : 8.5}
        fontWeight="600"
        fontFamily="var(--font-mono), monospace"
        letterSpacing="0.06em"
      >
        {shortBrand}
      </text>

      {subtleClue && !revealed ? (
        <g>
          {geo.kind !== "box" ? (
            <line
              x1={drawX + 10}
              y1={subtleFillY}
              x2={drawX + drawW - 10}
              y2={subtleFillY}
              stroke="var(--muted)"
              strokeWidth="0.9"
              strokeDasharray="2 2"
              opacity="0.34"
            />
          ) : (
            <line
              x1={unshrunkSpecimen ? drawX + drawW - 12 : drawX + drawW - Math.max(18, Math.round(lostW * 0.75))}
              y1={drawY + 10}
              x2={unshrunkSpecimen ? drawX + drawW - 12 : drawX + drawW - Math.max(18, Math.round(lostW * 0.75))}
              y2={drawY + drawH - 10}
              stroke="var(--muted)"
              strokeWidth="0.9"
              strokeDasharray="2 2"
              opacity="0.34"
            />
          )}
        </g>
      ) : null}

      {revealed ? (
        <text
          x={drawX + drawW / 2}
          y={geo.kind === "box" ? drawY + drawH - 12 : drawY + drawH - 9}
          textAnchor="middle"
          fill="var(--muted)"
          fontSize="8"
          fontFamily="var(--font-mono), monospace"
        >
          {sizeLabel}
        </text>
      ) : null}

      {revealed && weightDeltaPct !== null && weightDeltaPct < 0 && (
        <g>
          <rect
            x={geo.x}
            y={geo.y}
            width={geo.w}
            height={geo.h}
            rx="3"
            fill="none"
            stroke="var(--aqua-deep)"
            strokeWidth="1.35"
            strokeDasharray="4 3"
          />
          {geo.kind === "box" ? (
            <rect
              x={geo.x + drawW}
              y={geo.y}
              width={lostW}
              height={geo.h}
              fill={`url(#${hatchId})`}
              stroke="#FF5A5F"
              strokeWidth="1.25"
            />
          ) : (
            <rect
              x={geo.x}
              y={geo.y}
              width={geo.w}
              height={lostH}
              fill={`url(#${hatchId})`}
              stroke="#FF5A5F"
              strokeWidth="1.25"
            />
          )}
          <g transform={`translate(${Math.min(geo.x + geo.w + 4, 118)} ${geo.y + 12})`}>
            <rect
              x="0"
              y="-10"
              width="38"
              height="16"
              rx="2"
              fill="var(--surface)"
              stroke="var(--alert)"
              strokeWidth="1"
            />
            <text
              x="19"
              y="1"
              textAnchor="middle"
              fill="var(--alert)"
              fontSize="8.5"
              fontWeight="600"
              fontFamily="var(--font-mono), monospace"
            >
              {weightDeltaPct?.toFixed(0)}%
            </text>
          </g>
        </g>
      )}
      {revealed && revealBadge && <g>
        <rect x="32" y="2" width="96" height="19" rx="3" fill="var(--surface)" stroke="var(--alert)" />
        <text x="80" y="15" textAnchor="middle" fill="var(--alert)" fontSize="10" fontWeight="600"
          fontFamily="var(--font-mono), monospace">{revealBadge}</text>
      </g>}
    </svg>
  );
}

