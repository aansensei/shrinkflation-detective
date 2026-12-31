"use client";

import { useEffect, useId, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { JewellersLoupe } from "@/components/lens/JewellersLoupe";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import { useI18n } from "@/i18n/context";
import { formatUsd } from "@/i18n/format";
import { clampDetectiveLoupe } from "@/lib/priceHistory";

type Pack = { name: string; oldOunces: number; newOunces: number; oldPrice: number; newPrice: number };

// A schematic pack in the shelf's drawing style. Height stands for contents, not real dimensions.
function BrownieDrawing({ pack, lighter }: { pack: Pack; lighter: boolean }) {
  const { formatNumber } = useI18n();
  const uid = useId().replace(/:/g, "");
  const [brand, ...rest] = pack.name.split(" ");
  const loss = 1 - pack.newOunces / pack.oldOunces;
  const [top, bottom] = [20, 128];
  const cut = lighter ? (bottom - top) * loss : 0;
  const shrink = `translate(0 ${bottom}) scale(1 ${1 - cut / (bottom - top)}) translate(0 ${-bottom})`;
  return <svg viewBox="0 0 180 150" aria-hidden="true" className="mx-auto h-48 w-full max-w-[280px]">
    <defs>
      <pattern id={`loss-${uid}`} width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect width="5" height="5" fill="#FBE3DF" />
        <line x1="0" y1="0" x2="0" y2="5" stroke="#D65B57" strokeWidth="1.4" />
      </pattern>
    </defs>
    <ellipse cx="90" cy="137" rx="54" ry="4" fill="var(--ink)" opacity="0.09" />
    {lighter && <>
      <rect x="32" y={top} width="116" height={bottom - top} rx="3" fill="none" stroke="var(--aqua-deep)" strokeDasharray="4 3" opacity="0.65" />
      <rect x="32" y={top} width="116" height={cut} fill={`url(#loss-${uid})`} stroke="#D65B57" />
    </>}
    <g transform={shrink} stroke="var(--ink)" strokeWidth="1.4" strokeLinejoin="round">
      <path d="M32 24 L38 20 L44 24 L50 20 L56 24 L62 20 L68 24 L74 20 L80 24 L86 20 L92 24 L98 20 L104 24 L110 20 L116 24 L122 20 L128 24 L134 20 L140 24 L148 20 L148 128 Q90 134 32 128 Z" fill="#F1E2CB" />
      <rect x="40" y="31" width="100" height="24" rx="3" fill="#7A3E2F" stroke="none" />
      <rect x="40" y="62" width="100" height="58" rx="5" fill="#FFF8ED" stroke="#B27851" />
      {[0, 1, 2].map((column) => [0, 1].map((row) => <g key={`${column}-${row}`} transform={`translate(${46 + column * 31} ${67 + row * 25})`}>
        <rect width="27" height="21" rx="4" fill="#8A5134" stroke="#5E3420" />
        <path d="M3 8 Q7 2 11 8 T19 8 T25 6" fill="none" stroke="#FFF3DC" strokeWidth="2.4" strokeLinecap="round" />
      </g>))}
    </g>
    <g transform={shrink} textAnchor="middle" fill="#FFF8EF" fontFamily="var(--font-mono), monospace" fontWeight="600">
      <text x="90" y="42" fontSize="10">{brand.toUpperCase()}</text>
      <text x="90" y="51" fontSize="6.5">{rest.join(" ").toUpperCase()}</text>
    </g>
    <text x="90" y="147" textAnchor="middle" fontSize="8" fill="var(--muted)" fontFamily="var(--font-mono), monospace">
      {formatNumber(lighter ? pack.newOunces : pack.oldOunces)} oz
    </text>
    {lighter && <g>
      <rect x="126" y="6" width="44" height="18" rx="3" fill="var(--surface)" stroke="#D65B57" />
      <text x="148" y="18" textAnchor="middle" fill="#BD4E46" fontSize="9" fontWeight="600" fontFamily="var(--font-mono), monospace">
        -{formatNumber(loss * 100, { maximumFractionDigits: 1 })}%
      </text>
    </g>}
  </svg>;
}

function Face({ pack, lighter }: { pack: Pack; lighter: boolean }) {
  const { t, locale } = useI18n();
  const price = lighter ? pack.newPrice : pack.oldPrice;
  const ounces = lighter ? pack.newOunces : pack.oldOunces;
  return <div className="space-y-2">
    <BrownieDrawing pack={pack} lighter={lighter} />
    <div className="border-t border-[var(--hairline)] pt-2 text-center">
      <p className="text-xs uppercase tracking-wider text-[var(--muted)]">{t(lighter ? "priceStudy.after" : "priceStudy.before")}</p>
      <p className="num text-xl font-semibold">{formatUsd(price, locale)}</p>
      <p className="num text-xs text-[var(--muted)]">{formatUsd(price / ounces, locale, 3)} / oz</p>
    </div>
  </div>;
}

export function BrowniePackLoupe({ pack }: { pack: Pack }) {
  const { t } = useI18n();
  const reduced = useReducedMotion();
  const board = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState({ x: 160, y: 110 });
  const [dragging, setDragging] = useState(false);
  const [whole, setWhole] = useState(false);
  const diameter = 148;

  useEffect(() => {
    const area = board.current;
    if (!area) return;
    const observer = new ResizeObserver(() => {
      setPosition(clampDetectiveLoupe(area.clientWidth * 0.58, 100, area.clientWidth, area.clientHeight, diameter));
    });
    observer.observe(area);
    return () => observer.disconnect();
  }, []);

  function move(x: number, y: number) {
    const area = board.current;
    if (area) setPosition(clampDetectiveLoupe(x, y, area.clientWidth, area.clientHeight, diameter));
  }

  return <div className="space-y-3">
    <div ref={board} data-brownie-loupe="true" className="relative overflow-hidden rounded-[4px] border border-[var(--hairline)] bg-[var(--surface)]">
      <div className="p-4"><Face pack={pack} lighter={false} /></div>
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 z-10 bg-[var(--surface-2)] p-4"
        style={{ clipPath: whole ? "none" : `circle(${diameter / 2}px at ${position.x}px ${position.y}px)` }}>
        <Face pack={pack} lighter />
      </div>
      <JewellersLoupe x={position.x} y={position.y} diameter={diameter} containerRef={board}
        activeLabel={pack.name} ariaLabel={t("priceStudy.loupeAria", { name: pack.name })}
        hidden={whole} isDragging={dragging} onMove={move} onDragStateChange={setDragging}
        onStepKey={(dx, dy) => move(position.x + dx, position.y + dy)} transitionMs={reduced ? 0 : 180} />
    </div>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <p className="text-xs text-[var(--muted)]">{t("priceStudy.loupeHint")}</p>
      <button type="button" className="btn-flat text-xs" aria-pressed={whole} onClick={() => setWhole(!whole)}>
        <Icon name="eye" size={16} />{t(whole ? "priceStudy.useLoupe" : "priceStudy.showNew")}
      </button>
    </div>
  </div>;
}
