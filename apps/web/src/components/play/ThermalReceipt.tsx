"use client";

import { useI18n } from "@/i18n/context";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import { formatNumber } from "@/i18n/format";
import { t } from "@/i18n";
import type { Locale, TranslationKey } from "@/i18n/types";
import type { WallOfShameItem } from "@/lib/types";
import { FICTIONAL_PRODUCTS } from "@/mocks/sampleData";

const FREQ_STEPS = [0, 13, 26, 52, 104] as const;
type FreqCount = (typeof FREQ_STEPS)[number];

const DEFAULT_BASKET: Record<string, FreqCount> = {
  "sku-nv-001": 26,
  "sku-hl-002": 52,
  "sku-cf-003": 13,
  "sku-br-004": 0,
  "sku-md-005": 0,
  "sku-sr-006": 0,
  "sku-al-007": 0,
  "sku-cr-008": 52,
};

interface ParsedSize {
  value: number;
  unit: "oz" | "fl oz" | "sheets";
}

function parseSizeLabel(raw: string): ParsedSize {
  const lower = raw.trim().toLowerCase();
  const numMatch = lower.match(/[\d.]+/);
  const value = numMatch ? Number(numMatch[0]) : 1;
  if (lower.includes("fl oz")) return { value, unit: "fl oz" };
  if (lower.includes("sheet")) return { value, unit: "sheets" };
  return { value, unit: "oz" };
}

interface ReceiptLine {
  item: WallOfShameItem;
  annualCount: number;
  freqLabel: string;
  unit: "oz" | "fl oz" | "sheets";
  missingPerPack: number;
  annualMissingPrimary: number;
  annualMissingGrams: number | null;
  missingDisplay: string;
  annualSurcharge: number;
  annualStickerSpend: number;
}

function buildReceiptLine(item: WallOfShameItem, annualCount: FreqCount, locale: Locale): ReceiptLine {
  const oldParsed = parseSizeLabel(item.old_size);
  const newParsed = parseSizeLabel(item.new_size);
  const missingPerPack = Math.max(0, oldParsed.value - newParsed.value);
  const annualMissingPrimary = missingPerPack * annualCount;
  const lostShare = oldParsed.value > 0 ? missingPerPack / oldParsed.value : 0;
  const surchargePerPack = item.shelf_price * lostShare;
  const annualSurcharge = surchargePerPack * annualCount;
  const annualStickerSpend = item.shelf_price * annualCount;

  let annualMissingGrams: number | null = null;
  let missingDisplay = "";
  if (oldParsed.unit === "oz") {
    annualMissingGrams = Math.round(annualMissingPrimary * 28.3495);
    missingDisplay = t(locale, "receipt.unit.ozMissing", {
      grams: formatNumber(annualMissingGrams, locale),
      oz: formatNumber(annualMissingPrimary, locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }),
    });
  } else if (oldParsed.unit === "fl oz") {
    missingDisplay = t(locale, "receipt.unit.flOzMissing", {
      flOz: formatNumber(annualMissingPrimary, locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }),
    });
  } else {
    missingDisplay = t(locale, "receipt.unit.sheetsMissing", {
      sheets: formatNumber(Math.round(annualMissingPrimary), locale),
    });
  }

  return {
    item,
    annualCount,
    freqLabel: t(locale, `receipt.freq.${annualCount}` as TranslationKey),
    unit: oldParsed.unit,
    missingPerPack,
    annualMissingPrimary,
    annualMissingGrams,
    missingDisplay,
    annualSurcharge,
    annualStickerSpend,
  };
}

function stepFrequency(current: FreqCount, delta: -1 | 1): FreqCount {
  const idx = FREQ_STEPS.indexOf(current);
  const nextIdx = Math.max(0, Math.min(FREQ_STEPS.length - 1, idx + delta));
  return FREQ_STEPS[nextIdx] ?? 0;
}

function SerratedEdge({ flip = false }: { flip?: boolean }) {
  const teethCount = 24;
  const width = 360;
  const step = width / teethCount;
  const points: string[] = [];
  if (flip) {
    points.push(`0,0`);
    for (let i = 0; i < teethCount; i += 1) {
      points.push(`${(i * step + step / 2).toFixed(1)},10`);
      points.push(`${((i + 1) * step).toFixed(1)},0`);
    }
    points.push(`${width},0`);
  } else {
    points.push(`0,10`);
    for (let i = 0; i < teethCount; i += 1) {
      points.push(`${(i * step + step / 2).toFixed(1)},0`);
      points.push(`${((i + 1) * step).toFixed(1)},10`);
    }
    points.push(`${width},10`);
  }

  return (
    <svg
      viewBox="0 0 360 10"
      preserveAspectRatio="none"
      className="block h-2.5 w-full"
      aria-hidden="true"
    >
      <polygon points={points.join(" ")} fill="var(--surface)" />
      <polyline
        points={points.slice(0, flip ? -1 : points.length).join(" ")}
        fill="none"
        stroke="var(--hairline-strong)"
        strokeWidth="1"
      />
    </svg>
  );
}

function encodeBasketParam(basket: Record<string, FreqCount>): string {
  return FICTIONAL_PRODUCTS.map((p) => {
    const qty = basket[p.id] ?? 0;
    return `${p.id.replace("sku-", "")}:${qty}`;
  }).join(",");
}

export function ThermalReceipt() {
  const { t: translate, locale, formatUsd } = useI18n();
  const reducedMotion = useReducedMotion();
  const [basket, setBasket] = useState<Record<string, FreqCount>>(DEFAULT_BASKET);
  const [visibleLines, setVisibleLines] = useState<number>(FICTIONAL_PRODUCTS.length);
  const [printTrigger, setPrintTrigger] = useState(0);
  const [exportStatus, setExportStatus] = useState<string | null>(null);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const raw = params.get("basket");
    if (!raw) return;
    const parsed: Record<string, FreqCount> = { ...DEFAULT_BASKET };
    for (const key of Object.keys(parsed)) parsed[key] = 0;
    for (const pair of raw.split(",")) {
      const [shortId, qtyStr] = pair.split(":");
      const fullId = shortId?.startsWith("sku-") ? shortId : `sku-${shortId}`;
      const qtyNum = Number(qtyStr);
      if (
        fullId in parsed &&
        FREQ_STEPS.includes(qtyNum as FreqCount)
      ) {
        parsed[fullId] = qtyNum as FreqCount;
      }
    }
    setBasket(parsed);
  }, []);

  const syncBasketUrl = useCallback((next: Record<string, FreqCount>) => {
    if (typeof window === "undefined") return;
    const url = new URL(window.location.href);
    const encoded = encodeBasketParam(next);
    const defaultEncoded = encodeBasketParam(DEFAULT_BASKET);
    if (encoded === defaultEncoded) {
      url.searchParams.delete("basket");
    } else {
      url.searchParams.set("basket", encoded);
    }
    window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
  }, []);

  const activeLines = useMemo(() => {
    return FICTIONAL_PRODUCTS.map((item) =>
      buildReceiptLine(item, basket[item.id] ?? 0, locale),
    ).filter((line) => line.annualCount > 0);
  }, [basket, locale]);

  const totals = useMemo(() => {
    let stickerSpend = 0;
    let hiddenSurcharge = 0;
    let missingGrams = 0;
    let missingFlOz = 0;
    let missingSheets = 0;

    for (const line of activeLines) {
      stickerSpend += line.annualStickerSpend;
      hiddenSurcharge += line.annualSurcharge;
      if (line.unit === "oz") {
        missingGrams += line.annualMissingGrams ?? 0;
      } else if (line.unit === "fl oz") {
        missingFlOz += line.annualMissingPrimary;
      } else {
        missingSheets += Math.round(line.annualMissingPrimary);
      }
    }

    return {
      stickerSpend,
      hiddenSurcharge,
      missingGrams,
      missingFlOz,
      missingSheets,
    };
  }, [activeLines]);

  useEffect(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }

    if (printTrigger === 0 || reducedMotion || activeLines.length === 0) {
      setVisibleLines(activeLines.length);
      return;
    }

    setVisibleLines(0);
    const totalBudgetMs = 640;
    const stepMs = Math.max(45, Math.floor(totalBudgetMs / activeLines.length));
    let current = 0;
    timerRef.current = window.setInterval(() => {
      current += 1;
      setVisibleLines(current);
      if (current >= activeLines.length && timerRef.current !== null) {
        window.clearInterval(timerRef.current);
        timerRef.current = null;
      }
    }, stepMs);

    return () => {
      if (timerRef.current !== null) {
        window.clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [activeLines.length, printTrigger, reducedMotion]);

  function updateQuantity(productId: string, delta: -1 | 1) {
    setBasket((prev) => {
      const current = prev[productId] ?? 0;
      const nextVal = stepFrequency(current, delta);
      const next = { ...prev, [productId]: nextVal };
      syncBasketUrl(next);
      return next;
    });
    setExportStatus(null);
  }

  function handleResetBasket() {
    setBasket(DEFAULT_BASKET);
    syncBasketUrl(DEFAULT_BASKET);
    setPrintTrigger((n) => n + 1);
    setExportStatus(null);
  }

  function handlePrintReceipt() {
    setPrintTrigger((n) => n + 1);
  }

  function handleExportPng() {
    const scale = 2;
    const width = 380;
    const lineHeight = 40;
    const baseHeight = 250 + Math.max(1, activeLines.length) * lineHeight + 130;
    const canvas = document.createElement("canvas");
    canvas.width = width * scale;
    canvas.height = baseHeight * scale;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.scale(scale, scale);

    ctx.fillStyle = "#FFFFFF";
    ctx.fillRect(0, 0, width, baseHeight);

    ctx.strokeStyle = "rgba(10, 111, 99, 0.25)";
    ctx.lineWidth = 1;
    ctx.strokeRect(8, 8, width - 16, baseHeight - 16);

    ctx.save();
    ctx.translate(width / 2, baseHeight / 2);
    ctx.rotate(-0.35);
    ctx.fillStyle = "rgba(10, 111, 99, 0.06)";
    ctx.font = '600 22px "JetBrains Mono", monospace';
    ctx.textAlign = "center";
    ctx.fillText(translate("receipt.canvas.watermark"), 0, -40);
    ctx.fillText(translate("receipt.canvas.watermark"), 0, 80);
    ctx.restore();

    let y = 36;
    ctx.fillStyle = "#0B1F1C";
    ctx.textAlign = "center";
    ctx.font = '600 14px "JetBrains Mono", monospace';
    ctx.fillText(translate("receipt.canvas.title"), width / 2, y);

    y += 18;
    ctx.fillStyle = "#48635E";
    ctx.font = '400 10px "JetBrains Mono", monospace';
    ctx.fillText(translate("receipt.canvas.subtitle"), width / 2, y);

    y += 16;
    ctx.strokeStyle = "rgba(10, 111, 99, 0.30)";
    ctx.setLineDash([4, 3]);
    ctx.beginPath();
    ctx.moveTo(22, y);
    ctx.lineTo(width - 22, y);
    ctx.stroke();
    ctx.setLineDash([]);

    y += 22;
    if (activeLines.length === 0) {
      ctx.fillStyle = "#48635E";
      ctx.textAlign = "center";
      ctx.font = '400 11px "JetBrains Mono", monospace';
      ctx.fillText(translate("receipt.canvas.empty"), width / 2, y);
      y += 24;
    } else {
      for (const line of activeLines) {
        ctx.textAlign = "left";
        ctx.fillStyle = "#0B1F1C";
        ctx.font = '600 11px "JetBrains Mono", monospace';
        const title =
          line.item.name.length > 29
            ? `${line.item.name.slice(0, 28)}.`
            : line.item.name;
        ctx.fillText(title, 22, y);

        ctx.textAlign = "right";
        ctx.fillStyle = "#B4232F";
        ctx.fillText(`+${formatUsd(line.annualSurcharge)}`, width - 22, y);

        y += 15;
        ctx.textAlign = "left";
        ctx.fillStyle = "#48635E";
        ctx.font = '400 10px "JetBrains Mono", monospace';
        ctx.fillText(translate("receipt.canvas.freqLine", { count: line.annualCount, freqLabel: line.freqLabel }), 22, y);

        ctx.textAlign = "right";
        ctx.fillText(`-${line.missingDisplay}`, width - 22, y);
        y += 25;
      }
    }

    ctx.strokeStyle = "rgba(10, 111, 99, 0.30)";
    ctx.setLineDash([4, 3]);
    ctx.beginPath();
    ctx.moveTo(22, y);
    ctx.lineTo(width - 22, y);
    ctx.stroke();
    ctx.setLineDash([]);

    y += 22;
    ctx.textAlign = "left";
    ctx.fillStyle = "#48635E";
    ctx.font = '400 11px "JetBrains Mono", monospace';
    ctx.fillText(translate("receipt.canvas.missingSolids"), 22, y);
    ctx.textAlign = "right";
    ctx.fillStyle = "#0B1F1C";
    ctx.fillText(`${formatNumber(totals.missingGrams, locale)} g`, width - 22, y);

    y += 18;
    ctx.textAlign = "left";
    ctx.fillStyle = "#48635E";
    ctx.fillText(translate("receipt.canvas.missingLiquids"), 22, y);
    ctx.textAlign = "right";
    ctx.fillStyle = "#0B1F1C";
    ctx.fillText(`${totals.missingFlOz.toFixed(1)} fl oz`, width - 22, y);

    y += 18;
    ctx.textAlign = "left";
    ctx.fillStyle = "#48635E";
    ctx.fillText(translate("receipt.canvas.missingTissue"), 22, y);
    ctx.textAlign = "right";
    ctx.fillStyle = "#0B1F1C";
    ctx.fillText(`${formatNumber(totals.missingSheets, locale)} ${translate("receipt.unit.sheetsShort")}`, width - 22, y);

    y += 22;
    ctx.textAlign = "left";
    ctx.fillStyle = "#0B1F1C";
    ctx.font = '600 12px "JetBrains Mono", monospace';
    ctx.fillText(translate("receipt.canvas.annualSpend"), 22, y);
    ctx.textAlign = "right";
    ctx.fillText(formatUsd(totals.stickerSpend), width - 22, y);

    y += 22;
    ctx.textAlign = "left";
    ctx.fillStyle = "#B4232F";
    ctx.font = '600 13px "JetBrains Mono", monospace';
    ctx.fillText(translate("receipt.canvas.hiddenSurcharge"), 22, y);
    ctx.textAlign = "right";
    ctx.fillText(formatUsd(totals.hiddenSurcharge), width - 22, y);

    y += 32;
    ctx.textAlign = "center";
    ctx.fillStyle = "#48635E";
    ctx.font = '400 9.5px "JetBrains Mono", monospace';
    ctx.fillText(translate("receipt.canvas.footnote"), width / 2, y);

    const dataUrl = canvas.toDataURL("image/png");
    const link = document.createElement("a");
    link.href = dataUrl;
    link.download = "shrinkflation-receipt.png";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setExportStatus(translate("receipt.savedStatus"));
  }

  return (
    <section
      id="receipt"
      aria-labelledby="receipt-heading"
      className="border-t border-[var(--hairline)] pt-12 sm:pt-16"
    >
      <div className="flex flex-col gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
          {translate("receipt.kicker")}
        </span>
        <h2
          id="receipt-heading"
          className="font-serif text-2xl font-medium leading-[30px] text-[var(--ink)] sm:text-[30px] sm:leading-[36px]"
        >
          {translate("receipt.heading")}
        </h2>
        <p className="max-w-[64ch] text-sm leading-6 text-[var(--muted)] sm:text-base">
          {translate("receipt.lead")}
        </p>
      </div>

      <div className="mt-6 grid grid-cols-1 items-start gap-8 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]">
        <div className="min-w-0 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-[var(--ink)]">
              {translate("receipt.basketTitle")}
            </h3>
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" onClick={handleResetBasket} className="btn-flat text-xs">
                <Icon name="reset" size={14} />
                <span>{translate("receipt.resetSample")}</span>
              </button>
              <button
                type="button"
                onClick={handlePrintReceipt}
                className="btn-flat btn-accent text-xs"
              >
                <Icon name="receipt" size={14} />
                <span>{translate("receipt.reprint")}</span>
              </button>
            </div>
          </div>

          <div className="receipt-live panel-tint flex items-center justify-between gap-3 p-3 text-sm">
            <span>{translate("receipt.table.colSurcharge")}</span>
            <output className="num font-semibold text-[var(--alert)]">{formatUsd(totals.hiddenSurcharge)}</output>
          </div>
          <div className="divide-y divide-[var(--hairline)] rounded-[4px] border border-[var(--hairline)] bg-[var(--surface)]">
            {FICTIONAL_PRODUCTS.map((item) => {
              const qty = basket[item.id] ?? 0;
              const line = buildReceiptLine(item, qty, locale);
              const idx = FREQ_STEPS.indexOf(qty);
              return (
                <div
                  key={item.id}
                  className="flex flex-col justify-between gap-3 p-3 sm:flex-row sm:items-center sm:p-4"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-[var(--ink)]">{item.name}</p>
                    <p className="mt-0.5 text-xs text-[var(--muted)]">
                      <span className="num">
                        {item.old_size} to {item.new_size}
                      </span>{" "}
                      at <span className="num">{formatUsd(item.shelf_price)}</span>
                      {qty > 0 ? (
                        <span className="num ml-2 text-[var(--alert)]">
                          {translate("receipt.itemSurcharge", { amount: formatUsd(line.annualSurcharge) })}
                        </span>
                      ) : null}
                    </p>
                  </div>

                  <div className="flex shrink-0 items-center justify-between gap-2 sm:justify-end">
                    <button
                      type="button"
                      onClick={() => updateQuantity(item.id, -1)}
                      disabled={idx <= 0}
                      aria-label={translate("receipt.decreaseFreqAria", { name: item.name })}
                      className="btn-flat min-w-[44px] px-0 disabled:opacity-40"
                    >
                      <span className="num text-base font-semibold">-</span>
                    </button>
                    <span className="num min-w-[84px] text-center text-xs font-semibold text-[var(--ink)]">
                      {translate(`receipt.freq.${qty}` as TranslationKey)}
                    </span>
                    <button
                      type="button"
                      onClick={() => updateQuantity(item.id, 1)}
                      disabled={idx >= FREQ_STEPS.length - 1}
                      aria-label={translate("receipt.increaseFreqAria", { name: item.name })}
                      className="btn-flat min-w-[44px] px-0 disabled:opacity-40"
                    >
                      <span className="num text-base font-semibold">+</span>
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="min-w-0 flex flex-col items-center">
          <div className="w-full max-w-[360px]">
            <SerratedEdge />
            <div className="border-x border-[var(--hairline-strong)] bg-[var(--surface)] px-4 py-5 sm:px-5">
              <div className="border-b border-dashed border-[var(--hairline-strong)] pb-3 text-center">
                <p className="num text-sm font-semibold tracking-wider text-[var(--ink)]">
                  SHRINKFLATION DETECTIVE
                </p>
                <p className="num mt-1 text-[11px] text-[var(--muted)]">
                  {translate("receipt.slip.subheader")}
                </p>
                <span className="num mt-2 inline-block rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-[10px] font-medium text-[var(--aqua-deep)]">
                  {translate("receipt.slip.sampleTag")}
                </span>
              </div>

              {activeLines.length === 0 ? (
                <p className="num py-8 text-center text-xs text-[var(--muted)]">
                  {translate("receipt.slip.empty")}
                </p>
              ) : (
                <ul className="divide-y divide-dashed divide-[var(--hairline)] py-2">
                  {activeLines.map((line, index) => {
                    const shown = index < visibleLines;
                    return (
                      <li
                        key={line.item.id}
                        style={{
                          opacity: shown ? 1 : 0,
                          transform: shown ? "none" : "translateY(4px)",
                          transition: reducedMotion
                            ? "none"
                            : "opacity var(--dur-fast) var(--ease-ui), transform var(--dur-fast) var(--ease-ui)",
                        }}
                        className="py-2.5 text-xs"
                      >
                        <div className="flex items-baseline justify-between gap-2">
                          <span className="truncate font-medium text-[var(--ink)]">
                            {line.item.name}
                          </span>
                          <span className="num shrink-0 font-semibold text-[var(--alert)]">
                            +{formatUsd(line.annualSurcharge)}
                          </span>
                        </div>
                        <div className="num mt-1 flex items-baseline justify-between gap-2 text-[11px] text-[var(--muted)]">
                          <span>
                            {line.annualCount}x ({line.freqLabel})
                          </span>
                          <span className="text-right">-{line.missingDisplay}</span>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}

              <div className="mt-2 space-y-2 border-t border-dashed border-[var(--hairline-strong)] pt-3 text-xs">
                <div className="num flex items-baseline justify-between gap-2">
                  <span className="text-[var(--muted)]">{translate("receipt.slip.missingSolids")}</span>
                  <span className="font-medium text-[var(--ink)]">
                    {formatNumber(totals.missingGrams, locale)} g
                  </span>
                </div>
                <div className="num flex items-baseline justify-between gap-2">
                  <span className="text-[var(--muted)]">{translate("receipt.slip.missingLiquids")}</span>
                  <span className="font-medium text-[var(--ink)]">
                    {totals.missingFlOz.toFixed(1)} fl oz
                  </span>
                </div>
                <div className="num flex items-baseline justify-between gap-2">
                  <span className="text-[var(--muted)]">{translate("receipt.slip.missingTissue")}</span>
                  <span className="font-medium text-[var(--ink)]">
                    {formatNumber(totals.missingSheets, locale)} {translate("receipt.unit.sheetsShort")}
                  </span>
                </div>

                <div className="num flex items-baseline justify-between gap-2 border-t border-[var(--hairline)] pt-2">
                  <span className="text-[var(--muted)]">{translate("receipt.slip.annualSpend")}</span>
                  <span className="font-semibold text-[var(--ink)]">
                    {formatUsd(totals.stickerSpend)}
                  </span>
                </div>

                <div className="num flex items-baseline justify-between gap-2 rounded-[2px] bg-[var(--surface-2)] p-2">
                  <span className="font-semibold text-[var(--alert)]">{translate("receipt.slip.hiddenSurcharge")}</span>
                  <span className="text-base font-semibold text-[var(--alert)]">
                    {formatUsd(totals.hiddenSurcharge)}
                  </span>
                </div>
              </div>

              <p className="num mt-4 text-center text-[10px] leading-4 text-[var(--muted)]">
                {translate("receipt.slip.footnote")}
              </p>
            </div>
            <SerratedEdge flip />
          </div>

          <div className="mt-4 flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={handleExportPng}
              className="btn-flat btn-accent"
            >
              <Icon name="download" size={16} />
              <span>{translate("receipt.savePng")}</span>
            </button>
          </div>
          {exportStatus ? (
            <p role="status" className="num mt-2 text-xs text-[var(--aqua-deep)]">
              {exportStatus}
            </p>
          ) : null}
        </div>
      </div>

      <div className="panel mt-10 overflow-x-auto">
        <table className="w-full min-w-[540px] border-collapse text-left text-xs sm:text-sm">
          <caption className="border-b border-[var(--hairline)] bg-[var(--surface-2)] px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
            {translate("receipt.table.caption")}
          </caption>
          <thead>
            <tr className="border-b border-[var(--hairline)] text-[var(--muted)]">
              <th scope="col" className="px-4 py-3 font-medium">
                {translate("receipt.table.colItem")}
              </th>
              <th scope="col" className="px-4 py-3 font-medium">
                {translate("receipt.table.colFreq")}
              </th>
              <th scope="col" className="px-4 py-3 text-right font-medium">
                {translate("receipt.table.colLostPerPack")}
              </th>
              <th scope="col" className="px-4 py-3 text-right font-medium">
                {translate("receipt.table.colMissing52w")}
              </th>
              <th scope="col" className="px-4 py-3 text-right font-medium">
                {translate("receipt.table.colSurcharge")}
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--hairline)]">
            {activeLines.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-4 text-center text-[var(--muted)]">
                  {translate("receipt.table.empty")}
                </td>
              </tr>
            ) : (
              activeLines.map((line) => (
                <tr key={`${line.item.id}-row`}>
                  <td className="px-4 py-3 font-medium text-[var(--ink)]">{line.item.name}</td>
                  <td className="num px-4 py-3 text-[var(--muted)]">
                    {line.annualCount}/yr ({line.freqLabel})
                  </td>
                  <td className="num px-4 py-3 text-right text-[var(--muted)]">
                    {line.missingPerPack.toFixed(1)} {line.unit}
                  </td>
                  <td className="num px-4 py-3 text-right text-[var(--ink)]">
                    {line.missingDisplay}
                  </td>
                  <td className="num px-4 py-3 text-right font-semibold text-[var(--alert)]">
                    {formatUsd(line.annualSurcharge)}
                  </td>
                </tr>
              ))
            )}
          </tbody>
          <tfoot>
            <tr className="border-t border-[var(--hairline-strong)] bg-[var(--surface-2)] font-semibold">
              <td className="px-4 py-3 text-[var(--ink)]" colSpan={3}>
                {translate("receipt.table.totalLabel")}
              </td>
              <td className="num px-4 py-3 text-right text-[var(--ink)]">
                {totals.missingGrams} g, {totals.missingFlOz.toFixed(1)} fl oz,{" "}
                {totals.missingSheets} {translate("receipt.unit.sheetsShort")}
              </td>
              <td className="num px-4 py-3 text-right text-[var(--alert)]">
                {formatUsd(totals.hiddenSurcharge)}
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    </section>
  );
}
