"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/Icon";
import { JewellersLoupe } from "@/components/lens/JewellersLoupe";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import type { WallOfShameItem } from "@/lib/types";
import { FICTIONAL_PRODUCTS } from "@/mocks/sampleData";

const FEATURED_SHELF_IDS = [
  "sku-nv-001",
  "sku-hl-002",
  "sku-cf-003",
  "sku-br-004",
  "sku-sr-006",
  "sku-cr-008",
];

export interface PackageSpecimenSvgProps {
  productId: string;
  brand: string;
  sizeLabel: string;
  weightDeltaPct: number;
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
  kind: "pouch" | "carton" | "tissue" | "bottle" | "box" | "tub";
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
}: PackageSpecimenSvgProps) {
  const uid = useId().replace(/:/g, "");
  const hatchId = `coral-hatch-${uid}`;
  const geo = getPackageGeometry(productId);
  const lostRatio = Math.min(0.32, Math.max(0.06, Math.abs(weightDeltaPct) / 100));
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
      className={className ?? "mx-auto block h-[120px] w-full max-w-[160px]"}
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
        fontSize="8.5"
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
          <text
            x={geo.kind === "tub" ? drawX + drawW - 14 : drawX + drawW - 7}
            y={geo.kind === "box" ? drawY + drawH - 11 : drawY + drawH - 8}
            textAnchor="end"
            fill="var(--muted)"
            fontSize="6.4"
            opacity="0.78"
            fontFamily="var(--font-mono), monospace"
          >
            {sizeLabel}
          </text>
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

      {revealed && (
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
          <g transform={`translate(${geo.x + geo.w + 4} ${geo.y + 12})`}>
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
              {weightDeltaPct.toFixed(0)}%
            </text>
          </g>
        </g>
      )}
    </svg>
  );
}

interface LensShelfProps {
  items?: WallOfShameItem[];
}

export function LensShelf({ items }: LensShelfProps) {
  const router = useRouter();
  const reducedMotion = useReducedMotion();

  const sourceItems = items && items.length > 0 ? items : FICTIONAL_PRODUCTS;
  const shelfProducts = FEATURED_SHELF_IDS.map((id) =>
    sourceItems.find((item) => item.id === id),
  ).filter((item): item is WallOfShameItem => Boolean(item));
  const displayProducts =
    shelfProducts.length === 6 ? shelfProducts : sourceItems.slice(0, 6);

  const shelfRef = useRef<HTMLDivElement | null>(null);
  const cardRefs = useRef<Array<HTMLDivElement | null>>([]);
  const snapRafRef = useRef<number | null>(null);

  const [inspectAll, setInspectAll] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [snappedIndex, setSnappedIndex] = useState<number | null>(0);
  const [lensDiameter, setLensDiameter] = useState(184);
  const [lensPos, setLensPos] = useState<{ x: number; y: number }>({ x: 160, y: 132 });
  const lensPosRef = useRef(lensPos);
  lensPosRef.current = lensPos;

  const getCardCenter = useCallback((index: number): { x: number; y: number } | null => {
    const container = shelfRef.current;
    const card = cardRefs.current[index];
    if (!container || !card) return null;
    const cRect = container.getBoundingClientRect();
    const cardRect = card.getBoundingClientRect();
    return {
      x: cardRect.left - cRect.left + cardRect.width / 2,
      y: cardRect.top - cRect.top + cardRect.height / 2,
    };
  }, []);

  const cancelSnapTween = useCallback(() => {
    if (snapRafRef.current !== null) {
      cancelAnimationFrame(snapRafRef.current);
      snapRafRef.current = null;
    }
  }, []);

  const snapToCard = useCallback(
    (index: number) => {
      const clampedIdx = Math.max(0, Math.min(displayProducts.length - 1, index));
      const target = getCardCenter(clampedIdx);
      if (!target) return;
      setSnappedIndex(clampedIdx);
      cancelSnapTween();

      if (reducedMotion) {
        setLensPos(target);
        return;
      }

      const start = lensPosRef.current;
      const startTime = performance.now();
      const duration = 460;

      const step = (now: number) => {
        const ratio = Math.min(1, (now - startTime) / duration);
        const eased = 1 - (1 - ratio) ** 3;
        setLensPos({
          x: start.x + (target.x - start.x) * eased,
          y: start.y + (target.y - start.y) * eased,
        });
        if (ratio < 1) {
          snapRafRef.current = requestAnimationFrame(step);
        } else {
          snapRafRef.current = null;
          setLensPos(target);
        }
      };

      snapRafRef.current = requestAnimationFrame(step);
    },
    [cancelSnapTween, displayProducts.length, getCardCenter, reducedMotion],
  );

  useEffect(() => {
    const updateSize = () => {
      const mobile = window.innerWidth < 640;
      setLensDiameter(mobile ? 144 : 184);
      if (snappedIndex !== null) {
        const center = getCardCenter(snappedIndex);
        if (center) setLensPos(center);
      } else if (shelfRef.current) {
        const rect = shelfRef.current.getBoundingClientRect();
        setLensPos((prev) => ({
          x: Math.min(Math.max(prev.x, 48), Math.max(48, rect.width - 48)),
          y: Math.min(Math.max(prev.y, 48), Math.max(48, rect.height - 48)),
        }));
      }
    };

    updateSize();
    const observer =
      typeof ResizeObserver !== "undefined" && shelfRef.current
        ? new ResizeObserver(updateSize)
        : null;
    if (observer && shelfRef.current) observer.observe(shelfRef.current);
    window.addEventListener("resize", updateSize);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", updateSize);
    };
  }, [getCardCenter, snappedIndex]);

  useEffect(() => () => cancelSnapTween(), [cancelSnapTween]);

  const activeIndex = (() => {
    if (snappedIndex !== null && snappedIndex < displayProducts.length) {
      return snappedIndex;
    }
    const container = shelfRef.current;
    if (!container) return 0;
    const cRect = container.getBoundingClientRect();
    let bestIdx = 0;
    let bestDist = Infinity;
    cardRefs.current.forEach((card, idx) => {
      if (!card) return;
      const r = card.getBoundingClientRect();
      const cx = r.left - cRect.left + r.width / 2;
      const cy = r.top - cRect.top + r.height / 2;
      const d = Math.hypot(cx - lensPos.x, cy - lensPos.y);
      if (d < bestDist) {
        bestDist = d;
        bestIdx = idx;
      }
    });
    return bestIdx;
  })();

  const activeProduct = displayProducts[activeIndex] ?? displayProducts[0];

  function handleFreeMove(nx: number, ny: number) {
    cancelSnapTween();
    setSnappedIndex(null);
    setLensPos({ x: nx, y: ny });
  }

  function handleStepKey(dx: number, dy: number) {
    cancelSnapTween();
    setSnappedIndex(null);
    const el = shelfRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const pad = Math.min(lensDiameter * 0.25, 48);
    setLensPos((prev) => ({
      x: Math.min(Math.max(prev.x + dx, pad), Math.max(pad, rect.width - pad)),
      y: Math.min(Math.max(prev.y + dy, pad), Math.max(pad, rect.height - pad)),
    }));
  }

  const radius = lensDiameter / 2;
  const clipStyle = inspectAll
    ? "none"
    : `circle(${radius}px at ${lensPos.x}px ${lensPos.y}px)`;

  return (
    <section
      id="shelf"
      aria-labelledby="shelf-heading"
      className="mt-12 border-t border-[var(--hairline)] pt-12 sm:mt-16 sm:pt-16"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
              Specimen shelf
            </span>
            <span className="rounded-full border border-[var(--hairline)] bg-[var(--surface-2)] px-2.5 py-0.5 text-xs text-[var(--muted)]">
              Fictional sample products
            </span>
          </div>
          <h2
            id="shelf-heading"
            className="font-serif mt-2 text-2xl font-medium leading-[30px] tracking-[-0.015em] text-[var(--ink)] sm:text-[30px] sm:leading-[36px]"
          >
            What is hiding behind identical shelves?
          </h2>
          <p className="mt-2 max-w-[60ch] text-sm leading-6 text-[var(--muted)] sm:text-base">
            Drag the loupe over any package, or click a specimen, to see what changed inside.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setInspectAll((prev) => !prev)}
          aria-pressed={inspectAll}
          className={`btn-flat shrink-0 ${
            inspectAll ? "border-[var(--aqua-deep)] bg-[var(--surface-2)] text-[var(--aqua-deep)]" : ""
          }`}
        >
          <Icon name="eye" size={16} />
          <span>{inspectAll ? "Use optical loupe" : "Inspect all packages"}</span>
        </button>
      </div>

      <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Jump loupe to specimen">
        {displayProducts.map((item, idx) => {
          const selected = activeProduct?.id === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                if (inspectAll) setInspectAll(false);
                snapToCard(idx);
              }}
              aria-pressed={selected && !inspectAll}
              className={`btn-flat text-xs ${
                selected && !inspectAll
                  ? "border-[var(--aqua-deep)] bg-[var(--surface-2)] font-semibold text-[var(--aqua-deep)]"
                  : ""
              }`}
            >
              <span className="num text-[var(--muted)]">{idx + 1}.</span>
              <span>{item.brand.split(" ")[0]}</span>
            </button>
          );
        })}
      </div>

      <div ref={shelfRef} className="relative mt-5 select-none">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {displayProducts.map((product, idx) => (
            <div
              key={product.id}
              ref={(el) => {
                cardRefs.current[idx] = el;
              }}
              onClick={() => {
                if (!inspectAll) snapToCard(idx);
              }}
              className={`panel flex flex-col justify-between p-4 transition-colors ${
                !inspectAll ? "cursor-pointer hover:border-[var(--aqua-deep)]" : ""
              }`}
            >
              <div className="flex items-center justify-between gap-2 text-xs text-[var(--muted)]">
                <span className="truncate font-medium">{product.brand}</span>
                <span className="shrink-0 rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-[11px]">
                  {product.retailer}
                </span>
              </div>

              <h3 className="mt-2 min-h-[44px] text-sm font-medium leading-[22px] text-[var(--ink)]">
                {product.name}
              </h3>

              <div className="my-2 flex h-[128px] items-center justify-center">
                <PackageSpecimenSvg
                  productId={product.id}
                  brand={product.brand}
                  sizeLabel={product.new_size}
                  weightDeltaPct={product.weight_delta_pct}
                  revealed={false}
                />
              </div>

              <div className="flex min-h-[54px] items-center justify-between gap-2 border-t border-[var(--hairline)] pt-3">
                <div>
                  <span className="block text-[11px] uppercase tracking-wider text-[var(--muted)]">
                    Shelf tag
                  </span>
                  <span className="num text-lg font-semibold text-[var(--ink)]">
                    ${product.shelf_price.toFixed(2)}
                  </span>
                </div>
                <span className="text-xs text-[var(--muted)]">Looks unchanged</span>
              </div>
            </div>
          ))}
        </div>

        <div
          aria-hidden={!inspectAll}
          style={{
            clipPath: clipStyle,
            WebkitClipPath: clipStyle,
          }}
          className={`absolute inset-0 z-10 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 ${
            inspectAll ? "pointer-events-auto" : "pointer-events-none"
          }`}
        >
          {displayProducts.map((product) => (
            <div
              key={`${product.id}-xray`}
              className="flex flex-col justify-between rounded-[4px] border border-[var(--aqua-deep)] bg-[var(--surface-2)] p-4"
            >
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="truncate font-semibold text-[var(--aqua-deep)]">
                  {product.brand}
                </span>
                <span className="num shrink-0 rounded-[2px] border border-[var(--alert)] bg-[var(--surface)] px-2 py-0.5 text-[11px] font-semibold text-[var(--alert)]">
                  {product.weight_delta_pct.toFixed(1)}% size
                </span>
              </div>

              <h3 className="mt-2 min-h-[44px] text-sm font-medium leading-[22px] text-[var(--ink)]">
                {product.name}
              </h3>

              <div className="my-2 flex h-[128px] items-center justify-center">
                <div className="w-full scale-[1.04]">
                  <PackageSpecimenSvg
                    productId={product.id}
                    brand={product.brand}
                    sizeLabel={`${product.old_size} to ${product.new_size}`}
                    weightDeltaPct={product.weight_delta_pct}
                    revealed={true}
                  />
                </div>
              </div>

              <div className="flex min-h-[54px] items-center justify-between gap-2 border-t border-[var(--hairline-strong)] pt-3">
                <div>
                  <span className="block text-[11px] uppercase tracking-wider text-[var(--aqua-deep)]">
                    True unit cost
                  </span>
                  <div className="flex items-baseline gap-2">
                    <span className="num text-base font-semibold text-[var(--ink)]">
                      ${product.unit_price_display.toFixed(4)}
                    </span>
                    <span className="text-xs text-[var(--muted)]">{product.unit_label}</span>
                  </div>
                </div>
                <div className="text-right">
                  <span className="num block text-sm font-semibold text-[var(--alert)]">
                    +{product.unit_price_inflation_pct.toFixed(2)}%
                  </span>
                  {inspectAll ? (
                    <Link
                      href={`/products/${product.id}`}
                      className="text-xs font-medium text-[var(--aqua-deep)] underline underline-offset-4"
                    >
                      Case file
                    </Link>
                  ) : (
                    <span className="num text-[11px] text-[var(--muted)]">
                      {product.old_size} to {product.new_size}
                    </span>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>

        <JewellersLoupe
          x={lensPos.x}
          y={lensPos.y}
          diameter={lensDiameter}
          containerRef={shelfRef}
          activeLabel={activeProduct?.name ?? "Specimen"}
          interactive={!inspectAll}
          isDragging={isDragging}
          hidden={inspectAll}
          onMove={handleFreeMove}
          onDragStateChange={(dragging) => {
            if (dragging) cancelSnapTween();
            setIsDragging(dragging);
          }}
          onStepKey={handleStepKey}
          onSelectIndex={(idx) => snapToCard(idx)}
          onActivateSelected={() => {
            if (activeProduct) {
              router.push(`/products/${activeProduct.id}`);
            }
          }}
        />
      </div>

      {activeProduct ? (
        <div className="panel-tint mt-5 flex flex-col justify-between gap-4 p-4 sm:flex-row sm:items-center">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--aqua-deep)]">
              <span className="font-semibold uppercase tracking-wider">Under the lens</span>
              <span className="num rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface)] px-2 py-0.5 text-[var(--ink)]">
                {activeProduct.old_size} to {activeProduct.new_size}
              </span>
              <span className="num font-semibold text-[var(--alert)]">
                {activeProduct.weight_delta_pct.toFixed(1)}% volume
              </span>
            </div>
            <p className="mt-1.5 text-sm font-medium text-[var(--ink)]">
              {activeProduct.name} ({activeProduct.brand})
            </p>
            <p className="mt-0.5 text-xs text-[var(--muted)]">
              Shelf tag stays{" "}
              <span className="num font-medium text-[var(--ink)]">
                ${activeProduct.shelf_price.toFixed(2)}
              </span>
              , while unit price climbs to{" "}
              <span className="num font-medium text-[var(--ink)]">
                ${activeProduct.unit_price_display.toFixed(4)} {activeProduct.unit_label}
              </span>{" "}
              (
              <span className="num font-semibold text-[var(--alert)]">
                +{activeProduct.unit_price_inflation_pct.toFixed(2)}%
              </span>
              ).
            </p>
          </div>

          <Link href={`/products/${activeProduct.id}`} className="btn-flat shrink-0">
            <span>Open case file</span>
            <Icon name="arrowRight" size={16} />
          </Link>
        </div>
      ) : null}

      <div className="mt-8 flex flex-wrap items-center justify-between gap-4 border-t border-[var(--hairline)] pt-6">
        <p className="text-sm text-[var(--muted)]">
          Ready to compare all eight fictional staples sorted by unit inflation?
        </p>
        <Link href="/wall" className="btn-flat btn-accent">
          <span>Open the Wall of Shame</span>
          <Icon name="arrowRight" size={16} />
        </Link>
      </div>
    </section>
  );
}
