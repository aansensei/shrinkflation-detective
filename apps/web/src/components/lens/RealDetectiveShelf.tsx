"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useI18n } from "@/i18n/context";
import { Icon } from "@/components/Icon";
import { JewellersLoupe } from "@/components/lens/JewellersLoupe";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import { clampDetectiveLoupe, detectiveCases, type DetectiveCase, type PriceSeries } from "@/lib/priceHistory";

function ProductFace({ entry, revealed }: { entry: DetectiveCase; revealed: boolean }) {
  const { t, locale, formatDate, formatNumber } = useI18n();
  const [failedImage, setFailedImage] = useState(false);
  const { series, comparison } = entry;
  const point = revealed ? comparison.old : comparison.new;
  const price = new Intl.NumberFormat(locale === "vi" ? "vi-VN" : "en-US",
    { style: "currency", currency: series.currency, maximumFractionDigits: 4 }).format(Number(point.price));
  return <div className="flex h-full min-w-0 flex-col">
    <div className="flex min-w-0 items-center justify-between gap-2 text-[10px] text-[var(--muted)] sm:text-xs">
      <span className="truncate">{series.brand ?? series.country}</span>
      <span className="max-w-[55%] truncate rounded border border-[var(--hairline)] bg-[var(--surface-2)] px-1.5 py-0.5">{series.store ?? t("shop.unknownStore")}</span>
    </div>
    <h3 className="mt-2 line-clamp-2 h-10 text-xs font-semibold leading-5 sm:text-sm">{series.name}</h3>
    <div className="my-2 flex h-[100px] min-w-0 flex-1 items-center justify-center sm:h-[130px]">
      {series.image_url && !failedImage ? <img src={series.image_url} alt={t("detective.photoAlt", { name: series.name })}
        width={160} height={130} loading="lazy" decoding="async" referrerPolicy="no-referrer"
        className="h-full max-h-[130px] w-full object-contain" onError={() => setFailedImage(true)} /> :
        <div className="flex h-24 w-24 flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-[var(--hairline-strong)] text-[var(--muted)]">
          <Icon name="search" size={24} /><span className="px-1 text-center text-[10px]">{t("detective.noPhoto")}</span>
        </div>}
    </div>
    <div className="border-t border-[var(--hairline)] pt-2">
      <p className="text-[10px] uppercase tracking-wider text-[var(--muted)]">{t(revealed ? "real.oldDate" : "real.newDate")}</p>
      <p className="num break-words text-base font-semibold sm:text-xl">{price}</p>
      <div className="mt-1 flex flex-wrap justify-between gap-1 text-[10px] sm:text-xs">
        <span className="text-[var(--muted)]">{formatDate(point.observed_at)}</span>
        {revealed && <span className="num font-semibold text-[var(--aqua-deep)]">{comparison.priceChangePct > 0 ? "+" : ""}{formatNumber(comparison.priceChangePct, { maximumFractionDigits: 2 })}%</span>}
      </div>
    </div>
  </div>;
}

export function RealDetectiveShelf({ series, failed = false, onInspect }: {
  series: PriceSeries[]; failed?: boolean; onInspect: (series: PriceSeries) => void;
}) {
  const { t, locale, formatNumber, formatDate } = useI18n();
  const reduced = useReducedMotion();
  const cases = useMemo(() => detectiveCases(series), [series]);
  const board = useRef<HTMLDivElement>(null);
  const cards = useRef<(HTMLButtonElement | null)[]>([]);
  const [position, setPosition] = useState({ x: 90, y: 150 });
  const [diameter, setDiameter] = useState(148);
  const [selected, setSelected] = useState(0);
  const [all, setAll] = useState(false);
  const [dragging, setDragging] = useState(false);
  const active = cases[selected] ?? cases[0];
  const money = (value: string, currency: string) => new Intl.NumberFormat(
    locale === "vi" ? "vi-VN" : "en-US", { style: "currency", currency, maximumFractionDigits: 4 },
  ).format(Number(value));

  function snap(index: number) {
    const card = cards.current[index], area = board.current;
    if (!card || !area) return;
    const rect = card.getBoundingClientRect(), bounds = area.getBoundingClientRect();
    setSelected(index); setAll(false);
    setPosition(clampDetectiveLoupe(rect.left - bounds.left + rect.width / 2,
      rect.top - bounds.top + rect.height * 0.76, bounds.width, bounds.height, diameter));
  }

  useEffect(() => {
    const area = board.current;
    if (!area) return;
    const observer = new ResizeObserver(() => {
      const bounds = area.getBoundingClientRect();
      const size = bounds.width < 500 ? 124 : 180;
      setDiameter(size);
      const card = cards.current[0]?.getBoundingClientRect();
      if (card) {
        setSelected(0);
        setPosition(clampDetectiveLoupe(card.left - bounds.left + card.width / 2,
          card.top - bounds.top + card.height * 0.76, bounds.width, bounds.height, size));
      }
    });
    observer.observe(area);
    return () => observer.disconnect();
  }, [cases]);

  function move(x: number, y: number) {
    const bounds = board.current?.getBoundingClientRect();
    if (!bounds) return;
    const next = clampDetectiveLoupe(x, y, bounds.width, bounds.height, diameter);
    setPosition(next);
    const index = cards.current.findIndex((card) => {
      if (!card) return false;
      const rect = card.getBoundingClientRect();
      return next.x >= rect.left - bounds.left && next.x <= rect.right - bounds.left &&
        next.y >= rect.top - bounds.top && next.y <= rect.bottom - bounds.top;
    });
    if (index >= 0) setSelected(index);
  }
  const grid = "grid grid-cols-2 gap-2 sm:gap-4 lg:grid-cols-3";
  const card = "h-[270px] min-w-0 rounded-[4px] border p-3 text-left sm:h-[315px] sm:p-4";

  return <section id="shelf" aria-labelledby="real-shelf-heading" className="scroll-mt-20 space-y-4 border-t border-[var(--hairline)] pt-8">
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-[70ch]">
        <div className="flex flex-wrap items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
          <span>{t("contents.home.shelf")}</span><span className="rounded-full border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-1">{t("detective.realBadge")}</span>
        </div>
        <h2 id="real-shelf-heading" className="mt-2 font-serif text-2xl font-semibold sm:text-3xl">{t("detective.title")}</h2>
        <p className="mt-2 text-sm leading-6 text-[var(--muted)]">{t("detective.intro")}</p>
      </div>
      {!!cases.length && <button type="button" aria-pressed={all} className="btn-flat" onClick={() => setAll(!all)}>
        <Icon name="eye" size={16} />{t(all ? "shelf.toggleUseLoupe" : "shelf.toggleInspectAll")}
      </button>}
    </div>
    {!cases.length && <p role="status" className="rounded-xl border border-[var(--hairline)] p-5">{t(failed ? "real.unavailable" : "shop.loading")}</p>}
    {!!cases.length && <>
      <div className="flex flex-wrap gap-2" role="group" aria-label={t("shelf.jumpGroupAria")}>
        {cases.map((entry, index) => <button key={entry.series.id} type="button" aria-pressed={index === selected}
          className="btn-flat max-w-full text-xs" onClick={() => snap(index)}><span className="num">{index + 1}.</span><span className="max-w-[160px] truncate">{entry.series.brand ?? entry.series.name}</span></button>)}
      </div>
      <div ref={board} className="relative">
        <div className={grid}>{cases.map((entry, index) => <button key={entry.series.id}
          ref={(node) => { cards.current[index] = node; }} type="button" onClick={() => snap(index)}
          aria-label={t("detective.inspectAria", { name: entry.series.name })}
          className={`${card} border-[var(--hairline)] bg-[var(--surface)] hover:border-[var(--aqua-deep)]`}>
          <ProductFace entry={entry} revealed={false} />
        </button>)}</div>
        <div aria-hidden="true" className={`pointer-events-none absolute inset-0 z-10 ${grid}`}
          style={{ clipPath: all ? "none" : `circle(${diameter / 2}px at ${position.x}px ${position.y}px)` }}>
          {cases.map((entry) => <div key={entry.series.id} className={`${card} border-[var(--aqua-deep)] bg-[var(--surface-2)]`}><ProductFace entry={entry} revealed /></div>)}
        </div>
        <JewellersLoupe x={position.x} y={position.y} diameter={diameter} containerRef={board}
          activeLabel={active.series.name} ariaLabel={t("detective.loupeAria", { name: active.series.name })}
          hidden={all} isDragging={dragging} onMove={move} onDragStateChange={setDragging}
          onStepKey={(dx, dy) => move(position.x + dx, position.y + dy)} onSelectIndex={snap}
          onActivateSelected={() => onInspect(active.series)} transitionMs={reduced ? 0 : 180} />
      </div>
      <div className="panel-tint flex flex-col justify-between gap-4 p-4 sm:flex-row sm:items-center" aria-live="polite">
        <div className="min-w-0 space-y-1">
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">{t("contents.home.underLens")}</p>
          <p className="break-words font-semibold">{active.series.name}</p>
          <p className="num text-sm">{money(active.comparison.old.price, active.series.currency)} → {money(active.comparison.new.price, active.series.currency)}</p>
          <p className="text-xs text-[var(--muted)]">{formatDate(active.comparison.old.observed_at)} → {formatDate(active.comparison.new.observed_at)}</p>
          <p className="text-sm">{t("detective.priceFinding", { percent: formatNumber(active.comparison.priceChangePct, { maximumFractionDigits: 2 }),
            old: active.comparison.old.id, next: active.comparison.new.id })}</p>
          {active.comparison.unitPriceChangePct !== null && <p className="text-xs">{t("real.unitChange", {
            percent: formatNumber(active.comparison.unitPriceChangePct, { maximumFractionDigits: 2 }),
          })}</p>}
          {active.series.catalog_quantity && <p className="text-xs">{t("detective.catalogQuantity", { quantity: active.series.catalog_quantity })}</p>}
          <p className="max-w-[75ch] text-xs leading-5 text-[var(--muted)]">{t("detective.sizeFinding")}</p>
        </div>
        <button type="button" className="btn-flat shrink-0" onClick={() => onInspect(active.series)}>{t("shelf.openCaseFile")}<Icon name="arrowRight" size={16} /></button>
      </div>
      <p className="text-xs leading-5 text-[var(--muted)]">{t("detective.photoNotice")}</p>
      <div className="flex flex-wrap gap-4 text-xs text-[var(--muted)]">
        <span>{t("detective.photoCredit")}</span>
        {active.series.image_url && <a className="underline" href={active.series.image_url} target="_blank" rel="noreferrer">{t("detective.photoSource")}</a>}
        <a className="underline" href="https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/tutorials/license-be-on-the-legal-side/" target="_blank" rel="noreferrer">{t("detective.photoLicense")}</a>
      </div>
    </>}
  </section>;
}
