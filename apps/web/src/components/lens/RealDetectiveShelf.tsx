"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useI18n } from "@/i18n/context";
import { Icon } from "@/components/Icon";
import { JewellersLoupe } from "@/components/lens/JewellersLoupe";
import { VerifiedPackageIllustration } from "@/components/lens/VerifiedPackageIllustration";
import { VERIFIED_SHRINK_CASES, shrinkFinding, caseUnitPrices, type VerifiedShrinkCase } from "@/lib/verifiedShrinkCases";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import { clampDetectiveLoupe } from "@/lib/priceHistory";

function quantity(entry: VerifiedShrinkCase, amount: number, locale: string) {
  const unit = entry.unit === "count" ? (locale === "vi" ? "đơn vị" : "items") : entry.unit;
  return `${amount} ${unit}`;
}

function money(value: number, entry: VerifiedShrinkCase, locale: string, decimals = 2) {
  return new Intl.NumberFormat(locale === "vi" ? "vi-VN" : "en-GB", {
    style: "currency", currency: entry.prices.currency, minimumFractionDigits: decimals, maximumFractionDigits: decimals,
  }).format(value);
}

export function ProductFace({ entry, revealed }: { entry: VerifiedShrinkCase; revealed: boolean }) {
  const { t, locale, formatNumber } = useI18n();
  const finding = shrinkFinding(entry);
  const units = caseUnitPrices(entry);
  const basis = entry.unit === "count" ? (locale === "vi" ? "đơn vị" : "item") : `${units.basis === 100 ? "100 " : ""}${entry.unit}`;
  const size = quantity(entry, revealed ? entry.newQuantity : entry.oldQuantity, locale);
  return <div className="flex h-full min-w-0 flex-col">
    <div className="flex justify-between gap-2 text-[10px] text-[var(--muted)] sm:text-xs">
      <span>{entry.brand}</span><span>{entry.country}</span>
    </div>
    <h3 className="mt-2 line-clamp-2 min-h-[2.625rem] pb-0.5 text-xs font-semibold leading-5 sm:text-sm">{entry.name}</h3>
    <div className="my-1.5 flex h-[112px] min-w-0 flex-1 items-center justify-center sm:my-2 sm:h-[146px]">
      <VerifiedPackageIllustration entry={entry} revealed={revealed} />
    </div>
    <div className="border-t border-[var(--hairline)] pt-2">
      <p className="text-[10px] uppercase tracking-wider text-[var(--muted)]">{t(revealed ? "verified.after" : "verified.before")}</p>
      <p className="num text-xl font-semibold">{money(revealed ? entry.prices.next : entry.prices.old, entry, locale)}</p>
      <p className="num mt-1 text-sm font-semibold">{size}</p>
      <p className="num mt-1 text-xs text-[var(--muted)]">{money(revealed ? units.next : units.old, entry, locale, 4)} / {basis}</p>
      <p className="mt-1 text-xs text-[var(--aqua-deep)]">{revealed
        ? t("verified.loss", { percent: formatNumber(-finding.quantityChangePct, { maximumFractionDigits: 2 }) })
        : t("verified.sourced")}</p>
    </div>
  </div>;
}

export function RealDetectiveShelf() {
  const { t, href, locale, formatNumber } = useI18n();
  const reduced = useReducedMotion();
  const cases = VERIFIED_SHRINK_CASES;
  const showEvidence = () => {
    const panel = document.getElementById("verified-case-evidence");
    panel?.focus({ preventScroll: true });
    panel?.scrollIntoView({ block: "center", behavior: reduced ? "instant" : "smooth" });
  };
  const board = useRef<HTMLDivElement>(null);
  const cards = useRef<(HTMLButtonElement | null)[]>([]);
  const [position, setPosition] = useState({ x: 90, y: 150 });
  const [diameter, setDiameter] = useState(148);
  const [selected, setSelected] = useState(0);
  const selectedRef = useRef(selected);
  selectedRef.current = selected;
  const [all, setAll] = useState(false);
  const [dragging, setDragging] = useState(false);
  const active = cases[selected] ?? cases[0];

  function snap(index: number) {
    const card = cards.current[index], area = board.current;
    if (!card || !area) return;
    const rect = card.getBoundingClientRect(), bounds = area.getBoundingClientRect();
    setSelected(index); setAll(false);
    setPosition(clampDetectiveLoupe(rect.left - bounds.left + rect.width / 2,
      rect.top - bounds.top + rect.height * 0.47, bounds.width, bounds.height, diameter));
  }

  useEffect(() => {
    const area = board.current;
    if (!area) return;
    const observer = new ResizeObserver(() => {
      const bounds = area.getBoundingClientRect();
      const size = bounds.width < 500 ? 124 : 180;
      setDiameter(size);
      const card = cards.current[selectedRef.current]?.getBoundingClientRect();
      if (card) {
        setPosition(clampDetectiveLoupe(card.left - bounds.left + card.width / 2,
          card.top - bounds.top + card.height * 0.47, bounds.width, bounds.height, size));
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
  const card = "h-[360px] min-w-0 rounded-[4px] border p-3 text-left sm:h-[376px] sm:p-4";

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
    {!!cases.length && <>
      <div className="flex flex-wrap gap-2" role="group" aria-label={t("shelf.jumpGroupAria")}>
        {cases.map((entry, index) => <button key={entry.id} type="button" aria-pressed={index === selected}
          className="btn-flat max-w-full text-xs" onClick={() => snap(index)}><span className="num">{index + 1}.</span><span className="max-w-[160px] truncate">{entry.brand}</span></button>)}
      </div>
      <div ref={board} className="relative">
        <div className={grid}>{cases.map((entry, index) => <button key={entry.id}
          ref={(node) => { cards.current[index] = node; }} type="button" onClick={() => snap(index)}
          aria-pressed={index === selected}
          aria-label={t("detective.inspectAria", { name: entry.name })}
          className={`${card} border-[var(--hairline)] bg-[var(--surface)] hover:border-[var(--aqua-deep)]`}>
          <ProductFace entry={entry} revealed={false} />
        </button>)}</div>
        <div aria-hidden="true" className={`pointer-events-none absolute inset-0 z-10 ${grid}`}
          style={{ clipPath: all ? "none" : `circle(${diameter / 2}px at ${position.x}px ${position.y}px)` }}>
          {cases.map((entry) => <div key={entry.id} className={`${card} border-[var(--aqua-deep)] bg-[var(--surface-2)]`}><ProductFace entry={entry} revealed /></div>)}
        </div>
        <JewellersLoupe x={position.x} y={position.y} diameter={diameter} containerRef={board}
          activeLabel={active.name} ariaLabel={t("detective.loupeAria", { name: active.name })}
          hidden={all} isDragging={dragging} onMove={move} onDragStateChange={setDragging}
          onStepKey={(dx, dy) => move(position.x + dx, position.y + dy)} onSelectIndex={snap}
          onActivateSelected={showEvidence} transitionMs={reduced ? 0 : 180} />
      </div>
      {(() => {
        const activeFinding = shrinkFinding(active);
        const activeUnits = caseUnitPrices(active);
        const activeBasis = active.unit === "count" ? (locale === "vi" ? "đơn vị" : "item") : `${activeUnits.basis === 100 ? "100 " : ""}${active.unit}`;
        const ev = active.evidence;
        const rawBefore = ev?.beforeRawLabel ?? quantity(active, active.oldQuantity, locale);
        const rawAfter = ev?.afterRawLabel ?? quantity(active, active.newQuantity, locale);
        const periodSummary = ev && ev.beforePeriod.value && ev.afterPeriod.value
          ? t("verified.periodRange", {
              before: ev.beforePeriod.value,
              after: ev.afterPeriod.value,
              precision: t(`verified.precision.${ev.beforePeriod.precision}` as Parameters<typeof t>[0]),
            })
          : t("verified.periodUnknown");
        const reviewLine = ev
          ? t(`verified.reviewStatus.${ev.reviewStatus}` as Parameters<typeof t>[0], { date: ev.reviewedOn })
          : null;
        return (
          <div id="verified-case-evidence" tabIndex={-1} className="panel-tint scroll-mt-24 space-y-3 p-4" aria-live="polite">
            <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">{t("contents.home.underLens")}</p>
            <h3 className="font-semibold">{active.name}</h3>
            <p className="num">{rawBefore} → {rawAfter}</p>
            <p>{t("verified.loss", { percent: formatNumber(-activeFinding.quantityChangePct, { maximumFractionDigits: 2 }) })}</p>
            <p className="num font-semibold">{money(active.prices.old, active, locale)} → {money(active.prices.next, active, locale)}</p>
            <p className="num text-xs text-[var(--muted)]">
              {t("verified.unitBasis", {
                before: money(activeUnits.old, active, locale, 4),
                after: money(activeUnits.next, active, locale, 4),
                basis: activeBasis,
              })}
            </p>
            <p className="text-sm text-[var(--muted)]">{active.prices.store || t("verified.reportedPair")}</p>
            <div className="flex flex-wrap gap-3 text-sm">
              <span>{t("verified.priceChange", { percent: formatNumber(activeFinding.priceChangePct, { maximumFractionDigits: 2 }) })}</span>
              <span>{t("verified.unitRise", { percent: formatNumber(activeFinding.unitPriceChangePct, { maximumFractionDigits: 2 }) })}</span>
            </div>
            <p className="text-xs text-[var(--muted)]">{t("verified.reportedPeriodLabel")}: {periodSummary}</p>
            <p className="text-xs text-[var(--muted)]">{t("verified.publication")}: {active.source.published}. {active.source.name}. {active.source.locator}</p>
            {reviewLine && <p className="text-xs text-[var(--muted)]">{reviewLine}</p>}
            <p className="text-xs leading-5 text-[var(--muted)]">{t("verified.evidenceLimitation")}</p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <a className="btn-flat" href={active.source.url} target="_blank" rel="noreferrer">{t("verified.readSource")}<Icon name="externalLink" size={16} /></a>
              <Link className="btn-flat btn-accent" href={href("/shop#shop-compare")}>
                <span>{t("detective.ctaShop")}</span>
                <Icon name="arrowRight" size={16} />
              </Link>
              <Link className="btn-flat" href={href("/shop/tools#basket-analysis")}>
                <span>{t("detective.ctaBasket")}</span>
              </Link>
            </div>
          </div>
        );
      })()}
      <p className="text-xs leading-5 text-[var(--muted)]">{t("verified.notice")}</p>
    </>}
  </section>;
}
