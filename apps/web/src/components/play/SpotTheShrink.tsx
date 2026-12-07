"use client";

import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { useI18n } from "@/i18n/context";
import { LocalizedLink as Link } from "@/i18n/LocalizedLink";
import { Icon } from "@/components/Icon";
import { JewellersLoupe } from "@/components/lens/JewellersLoupe";
import { VerifiedPackageIllustration } from "@/components/lens/VerifiedPackageIllustration";
import { useReducedMotion } from "@/hooks/useReducedMotion";
import { caseUnitPrices, shrinkFinding } from "@/lib/verifiedShrinkCases";
import { buildSpotRounds, createSpotState, spotCard, spotReducer, type SpotSide } from "@/lib/spotTheShrink";
import { SPOT_COPY } from "./spotCopy";

export function SpotTheShrink() {
  const { locale, formatNumber, formatPercent } = useI18n();
  const copy = SPOT_COPY[locale];
  const reducedMotion = useReducedMotion();
  // Stable server markup; sides are shuffled after hydration and on replay.
  const [state, dispatch] = useReducer(spotReducer, undefined,
    () => createSpotState(buildSpotRounds(() => 0.75)));
  useEffect(() => { dispatch({ type: "restart", rounds: buildSpotRounds() }); }, []);
  const { rounds, index, picked, score, mode, hinted } = state;
  const round = rounds[index];
  const { entry, shrunkSide } = round;
  const answered = picked !== null;
  const last = index === rounds.length - 1;
  const showAmounts = mode === "guided" || hinted || answered;
  const finding = shrinkFinding(entry);
  const units = caseUnitPrices(entry);
  const unit = entry.unit === "count" ? copy.items : entry.unit;
  const amount = (n: number) => `${formatNumber(n, { maximumFractionDigits: 2 })} ${unit}`;
  const money = (n: number, digits = 2) => new Intl.NumberFormat(locale === "vi" ? "vi-VN" : "en-GB", {
    style: "currency", currency: entry.prices.currency,
    minimumFractionDigits: digits, maximumFractionDigits: digits,
  }).format(n);
  const board = useRef<HTMLDivElement>(null);
  const game = useRef<HTMLElement>(null);
  const drawings = useRef<(HTMLDivElement | null)[]>([]);
  const nextButton = useRef<HTMLButtonElement>(null);
  const [lens, setLens] = useState({ x: 0, y: 0, diameter: 140 });

  const advance = useCallback(() => {
    if (!answered) return;
    if (last) dispatch({ type: "restart", rounds: buildSpotRounds() });
    else dispatch({ type: "next" });
  }, [answered, last]);

  useEffect(() => {
    if (!board.current) return;
    const area = board.current;
    const sync = () => {
      const drawing = drawings.current[shrunkSide === "left" ? 0 : 1];
      if (!drawing) return;
      const bounds = area.getBoundingClientRect(), card = drawing.getBoundingClientRect();
      setLens({ x: card.left - bounds.left + card.width / 2,
        y: card.top - bounds.top + card.height / 2, diameter: window.innerWidth < 640 ? 110 : 158 });
    };
    const observer = new ResizeObserver(sync);
    observer.observe(area);
    sync();
    if (answered) nextButton.current?.focus({ preventScroll: true });
    return () => observer.disconnect();
  }, [answered, shrunkSide]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.repeat || event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable='true'], [role='dialog']")) return;
      const bounds = game.current?.getBoundingClientRect();
      if (!bounds || bounds.bottom <= 0 || bounds.top >= window.innerHeight) return;
      if (!answered && (event.key === "1" || event.key === "2")) {
        event.preventDefault();
        dispatch({ type: "choose", side: event.key === "1" ? "left" : "right" });
      } else if (answered && event.key === "Enter" && !target?.closest("a, button")) {
        event.preventDefault(); advance();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [advance, answered]);

  return <section ref={game} id="spot-game" aria-labelledby="spot-heading" className="pb-6">
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
          {copy.round} {index + 1} / {rounds.length}
        </p>
        <h2 id="spot-heading" className="font-serif mt-2 text-2xl font-medium sm:text-3xl">{copy.heading}</h2>
        <p className="mt-2 text-sm text-[var(--muted)]">{copy.lead}</p>
      </div>
      <p data-testid="spot-score" className="panel-tint flex items-center gap-3 px-4 py-3">
        <span className="text-xs uppercase tracking-wider">{copy.score}</span>
        <span className="num text-xl font-semibold">{score} / {rounds.length}</span>
      </p>
    </div>

    <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
      <div role="group" aria-label={copy.mode} className="flex flex-wrap gap-2">
        {(["guided", "challenge"] as const).map(value => <button key={value} type="button"
          data-testid={`spot-mode-${value}`} aria-pressed={mode === value} disabled={answered}
          onClick={() => dispatch({ type: "mode", mode: value })}
          className={`btn-flat min-h-[44px] disabled:opacity-60 ${mode === value ? "border-[var(--aqua-deep)] bg-[var(--surface-2)]" : ""}`}>
          <Icon name={value === "guided" ? "ruler" : "eye"} />{copy[value]}
        </button>)}
        {mode === "challenge" && !answered && !hinted && <button type="button" data-testid="spot-hint"
          className="btn-flat min-h-[44px]" onClick={() => dispatch({ type: "hint" })}>
          <Icon name="search" />{copy.hint}
        </button>}
      </div>
      <span className="rounded-full border border-[var(--hairline)] bg-[var(--surface-2)] px-3 py-1.5 text-xs text-[var(--aqua-deep)]">
        {copy.badge}
      </span>
    </div>
    {hinted && !answered && <p role="status" className="mt-3 text-sm text-[var(--aqua-deep)]">{copy.hintText}</p>}

    <div className="mt-5 flex flex-wrap items-baseline justify-between gap-2">
      <h3 className="text-lg font-semibold">{entry.name}</h3>
      <span className="text-xs text-[var(--muted)]">{entry.country} · {entry.source.name} · {entry.source.published}</span>
    </div>
    <p className="mt-1 text-xs text-[var(--muted)]">{copy.historical}</p>

    <div ref={board} className="relative mt-4">
      <div className="grid grid-cols-2 gap-3 sm:gap-6">
        {(["left", "right"] as SpotSide[]).map((side, position) => {
          const card = spotCard(round, side);
          const correct = answered && card.reduced;
          return <button key={side} type="button" data-testid="spot-card" data-side={side}
            onClick={() => dispatch({ type: "choose", side })} disabled={answered} aria-pressed={picked === side}
            aria-label={`${copy[side]} (${position + 1}): ${copy.choose}`}
            className={`min-w-0 rounded-xl border p-3 text-left transition-colors focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--aqua-deep)] sm:p-5 ${
              correct ? "border-[var(--aqua-deep)] bg-[var(--surface-2)]" :
              picked === side ? "border-[var(--alert)] bg-[var(--surface)]" :
              "border-[var(--hairline)] bg-[var(--surface)] hover:border-[var(--aqua-deep)]"}`}>
            <span className="flex flex-wrap items-center justify-between gap-2 text-xs sm:text-sm">
              <span className="font-semibold text-[var(--aqua-deep)]">{copy[side]} ({position + 1})</span>
              <span className="num font-semibold">{money(card.price)}</span>
            </span>
            <div ref={el => { drawings.current[position] = el; }}
              className="my-3 flex h-[142px] items-center justify-center sm:h-[180px] [&_svg]:max-h-none [&_svg]:max-w-[260px]">
              <VerifiedPackageIllustration entry={entry} revealed={card.reduced}
                showEvidence={answered} showQuantity={false} />
            </div>
            <span className="block border-t border-[var(--hairline)] pt-3">
              <span className="block text-[10px] uppercase tracking-wider text-[var(--muted)]">{copy.quantity}</span>
              <span data-testid="spot-quantity" className="num mt-1 block text-xl font-semibold sm:text-3xl">
                {showAmounts ? amount(card.quantity) : "?"}
              </span>
              {showAmounts ? <span className="mt-3 block h-2.5 overflow-hidden rounded-full bg-[var(--hairline)]"
                aria-hidden="true"><span className="block h-full rounded-full bg-[var(--aqua-deep)]"
                  style={{ width: `${card.contentsShare * 100}%` }} /></span>
                : <span className="mt-3 block text-xs text-[var(--muted)]">{copy.hidden}</span>}
              <span className="mt-2 block text-[10px] text-[var(--muted)]">{showAmounts ? copy.contents : copy.challenge}</span>
              <span className="mt-3 inline-flex min-h-[24px] items-center gap-1.5 text-xs font-medium text-[var(--aqua-deep)]">
                {answered ? <>{correct && <Icon name="check" />}{card.reduced ? copy.after : copy.before}</> : copy.choose}
              </span>
            </span>
          </button>;
        })}
      </div>
      <JewellersLoupe x={lens.x} y={lens.y} diameter={lens.diameter} activeLabel={entry.name}
        interactive={false} hidden={!answered} transitionMs={reducedMotion ? 0 : 300} />
    </div>
    <p className="mt-3 text-xs leading-5 text-[var(--muted)]">{copy.sketch}</p>

    {answered && <div role="status" data-testid="spot-result" className="panel-tint mt-5 space-y-4 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="font-semibold">{picked === shrunkSide ? copy.rightAnswer : copy.wrongAnswer}</p>
        <p className="num text-sm font-semibold">{amount(entry.oldQuantity)} → {amount(entry.newQuantity)}</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {[[copy.less, formatPercent(finding.quantityChangePct, { decimals: 2, signed: true })],
          [copy.price, formatPercent(finding.priceChangePct, { decimals: 2, signed: true })],
          [copy.unitCost, formatPercent(finding.unitPriceChangePct, { decimals: 2, signed: true })]].map(([label, value]) =>
          <p key={label} className="min-w-0 rounded-lg border border-[var(--hairline)] bg-[var(--surface)] p-3">
            <span className="block text-xs text-[var(--muted)]">{label}</span>
            <span className="num mt-1 block text-xl font-semibold">{value}</span>
          </p>)}
      </div>
      <p className="num text-sm">{money(units.old, 4)} → {money(units.next, 4)} {copy.per} {units.basis === 100 ? "100 " : "1 "}{unit}</p>
      {finding.priceChangePct < 0 && <p className="text-sm">{copy.lesson}</p>}
      {last && <p className="font-semibold">{copy.final}: {score} / {rounds.length}</p>}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <a href={entry.source.url} target="_blank" rel="noopener noreferrer" className="btn-flat">
          {copy.source}<Icon name="externalLink" />
        </a>
        <button ref={nextButton} type="button" data-testid="spot-next" onClick={advance} className="btn-flat btn-accent">
          {last ? copy.again : copy.next}<Icon name={last ? "reset" : "arrowRight"} />
        </button>
      </div>
    </div>}

    <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--hairline)] pt-5">
      <Link href="/#verified-case-evidence" className="btn-flat">{copy.evidence}<Icon name="arrowRight" /></Link>
      <a href="#receipt" className="text-xs text-[var(--muted)] underline underline-offset-4">{copy.receipt}</a>
    </div>
  </section>;
}
