"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useI18n } from "@/i18n/context";
import { withBasePath } from "@/lib/basePath";
import { loadValidatedHistoryCatalog } from "@/lib/openPricesClient";
import { Icon } from "@/components/Icon";
import { ForecastDistributionChart } from "@/components/ForecastDistributionChart";
import { MobileDisclosure } from "@/components/MobileDisclosure";
import { MatchingQueueLab } from "@/components/MatchingQueueLab";
import { RealDetectiveShelf } from "@/components/lens/RealDetectiveShelf";
import { annualSpendingChange, compareHistoryPoints,
  type HistoryCatalog, type PriceSeries } from "@/lib/priceHistory";

type View = "overview" | "ledger" | "history" | "readiness";
const field = "min-h-[44px] w-full min-w-0 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface)] px-3 py-2 text-base";

function Evidence({ series }: { series: PriceSeries }) {
  const { t, href, locale, formatDate, formatNumber } = useI18n();
  const points = series.points;
  const [oldId, setOldId] = useState(points[points.length - 2].id);
  const [newId, setNewId] = useState(points[points.length - 1].id);
  const [weekly, setWeekly] = useState("1");
  const comparison = compareHistoryPoints(series, oldId, newId);
  const money = (price: number) => new Intl.NumberFormat(locale === "vi" ? "vi-VN" : "en-US",
    { style: "currency", currency: series.currency, maximumFractionDigits: 4 }).format(price);
  const amounts = points.map((point) => Number(point.price));
  const low = Math.min(...amounts), high = Math.max(...amounts);
  const start = Date.parse(points[0].observed_at), end = Date.parse(points[points.length - 1].observed_at);
  const delta = comparison.status === "ready" && weekly.trim() !== ""
    ? annualSpendingChange(Number(comparison.old.price), Number(comparison.new.price), Number(weekly)) : null;

  return <section id="price-evidence" className="scroll-mt-20 space-y-5 rounded-2xl border border-[var(--hairline-strong)] bg-[var(--surface)] p-4 sm:p-6">
    <header className="space-y-2">
      <p className="text-xs font-semibold uppercase tracking-widest text-[var(--aqua-deep)]">{t("real.evidence")}</p>
      <h2 className="break-words font-serif text-2xl font-semibold">{series.name}</h2>
      <p className="break-words text-sm text-[var(--muted)]">{series.store ?? t("shop.unknownStore")}{series.city ? `, ${series.city}` : ""}. {series.country} / {series.currency}. {t("real.barcode")}: {series.barcode}</p>
      <p className="text-sm">{t("real.sameIdentity")} {t(`shop.basis.${series.price_basis}`)}.</p>
    </header>
    <div className="grid gap-4 sm:grid-cols-2">
      {(["old", "new"] as const).map((side) => <label className="text-sm" key={side}>
        {t(`real.${side}Date`)}
        <select className={field} value={side === "old" ? oldId : newId}
          onChange={(event) => (side === "old" ? setOldId : setNewId)(Number(event.target.value))}>
          {points.map((point) => <option key={point.id} value={point.id}>{formatDate(point.observed_at)}: {money(Number(point.price))}</option>)}
        </select>
      </label>)}
    </div>
    <div role="status" aria-live="polite" className="rounded-xl bg-[var(--surface-2)] p-4">
      {comparison.status === "ready" ? <>
        <p className="num text-2xl font-semibold">{money(Number(comparison.old.price))} → {money(Number(comparison.new.price))}</p>
        <p className="mt-2">{t("real.priceChange")}: {comparison.priceChangePct > 0 ? "+" : ""}{formatNumber(comparison.priceChangePct, { maximumFractionDigits: 2 })}%</p>
        <p className="text-sm text-[var(--muted)]">{t("real.gap", { days: comparison.gapDays })}</p>
        <p className="mt-3 text-sm">{comparison.unitPriceChangePct === null ? t("real.quantityMissing") :
          t("real.unitChange", { percent: formatNumber(comparison.unitPriceChangePct, { maximumFractionDigits: 2 }) })}</p>
      </> : <p>{t("real.invalidDates")}</p>}
    </div>
    <div className="space-y-2">
      <h3 className="font-semibold">{t("real.observedChart")}</h3>
      <div className="num flex justify-between gap-3 text-xs text-[var(--muted)]"><span>{money(low)}</span><span>{money(high)}</span></div>
      <svg viewBox="0 0 600 160" role="img" aria-label={t("real.chartDescription")} className="h-auto w-full overflow-visible">
        <line x1="12" y1="146" x2="588" y2="146" stroke="var(--hairline-strong)" />
        {points.map((point) => <circle key={point.id}
          cx={12 + (Date.parse(point.observed_at) - start) / (end - start) * 576}
          cy={high === low ? 80 : 140 - (Number(point.price) - low) / (high - low) * 120}
          r={point.id === oldId || point.id === newId ? 6 : 3.5} fill="var(--aqua-deep)">
          <title>{formatDate(point.observed_at)}: {money(Number(point.price))}</title>
        </circle>)}
      </svg>
      <div className="flex justify-between gap-3 text-xs text-[var(--muted)]"><span>{formatDate(points[0].observed_at)}</span><span>{formatDate(points[points.length - 1].observed_at)}</span></div>
      <p className="text-xs leading-5 text-[var(--muted)]">{t("real.pointLimit", { published: points.length, total: series.observed_days, conflicts: series.conflicting_days })}</p>
    </div>
    <details className="rounded-xl border border-[var(--hairline)] p-3">
      <summary className="min-h-[44px] cursor-pointer font-semibold">{t("real.sourceRows")}</summary>
      <div className="max-h-80 overflow-auto">
        <table className="w-full text-left text-xs sm:text-sm">
          <caption className="sr-only">{t("real.sourceRows")}: {series.name}</caption>
          <thead><tr><th className="p-2">{t("real.date")}</th><th className="p-2">{t("shop.price")}</th><th className="p-2">{t("real.report")}</th></tr></thead>
          <tbody>{points.map((point) => <tr key={point.id} className="border-t border-[var(--hairline)]">
            <td className="p-2">{formatDate(point.observed_at)}</td><td className="num p-2">{money(Number(point.price))}</td>
            <td className="p-2">#{point.id}{point.discounted === true ? `, ${t("real.promotion")}` : ""}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </details>
    <div className="grid gap-4 border-t border-[var(--hairline)] pt-4 sm:grid-cols-2">
      <div><h3 className="font-semibold">{t("real.annualTitle")}</h3>
        <label className="mt-2 block text-sm">{t("real.frequency")}<input className={field} type="number" inputMode="decimal" min="0" step="any" value={weekly} onChange={(event) => setWeekly(event.target.value)} /></label>
        {delta !== null && <p className="num mt-2 text-xl font-semibold">{money(delta)}</p>}
        <p className="mt-2 text-xs leading-5 text-[var(--muted)]">{t("real.scenarioNotice")}</p>
      </div>
      <div className="space-y-2 text-sm"><h3 className="font-semibold">{t("real.analysisStatus")}</h3>
        <p>{t("real.shrinkMissing")}</p><p>{t("real.forecastMissing")}</p>
        <div className="pt-1">
          <Link className="btn-flat btn-accent inline-flex" href={href("/shop#shop-compare")}>
            <span>{t("real.comparePackages")}</span>
            <Icon name="arrowRight" size={16} />
          </Link>
        </div>
      </div>
    </div>
  </section>;
}

export function RealPriceHistory({ view = "overview" }: { view?: View }) {
  const { t, href, locale, formatNumber, formatDate } = useI18n();
  const [catalog, setCatalog] = useState<HistoryCatalog | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [query, setQuery] = useState("");
  const [country, setCountry] = useState("");
  const [currency, setCurrency] = useState("");
  const [sort, setSort] = useState("recent");
  const [selected, setSelected] = useState("");
  const [visible, setVisible] = useState(view === "overview" ? 8 : 4);
  useEffect(() => {
    // Phones start with a short ledger; desktop has room for a full page of series.
    if (view !== "overview" && window.matchMedia("(min-width: 1024px)").matches) setVisible(18);
  }, [view]);
  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    loadValidatedHistoryCatalog()
      .then((value) => {
        if (!cancelled) setCatalog(value);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [view, attempt]);
  const countries = useMemo(() => [...new Set(catalog?.history.series.map((s) => s.country))].sort(), [catalog]);
  const currencies = useMemo(() => [...new Set(catalog?.history.series.map((s) => s.currency))].sort(), [catalog]);
  const filtered = useMemo(() => {
    const fold = (text: string) => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const needle = fold(query.trim());
    const rows = (catalog?.history.series ?? []).filter((series) => (!country || series.country === country) &&
      (!currency || series.currency === currency) && fold(`${series.name} ${series.brand ?? ""} ${series.barcode} ${series.store ?? ""} ${series.city ?? ""}`).includes(needle));
    if (sort !== "recent") rows.sort((a, b) => {
      const change = (s: PriceSeries) => Number(s.latest_price) / Number(s.previous_price) - 1;
      return sort === "rise" ? change(b) - change(a) : change(a) - change(b);
    });
    return rows;
  }, [catalog, country, currency, query, sort]);
  const active = filtered.find((s) => s.id === selected) ?? filtered[0];
  const money = (price: string, code: string) => new Intl.NumberFormat(locale === "vi" ? "vi-VN" : "en-US",
    { style: "currency", currency: code, maximumFractionDigits: 4 }).format(Number(price));
  const Heading = view === "overview" ? "h2" : "h1";

  const isHistoryView = view === "ledger" || view === "history";
  const isOverview = view === "overview";
  const isReadiness = view === "readiness";

  return <div className="space-y-8">
    {isOverview && <RealDetectiveShelf />}
    <header className="space-y-3 border-b border-[var(--hairline)] pb-6">
      <p className="text-xs font-semibold uppercase tracking-widest text-[var(--aqua-deep)]">{t("real.kicker")}</p>
      <Heading className="font-serif text-3xl font-semibold sm:text-5xl">{t(`real.title.${view}`)}</Heading>
      <p className="max-w-[75ch] text-sm leading-6 text-[var(--muted)] sm:text-base">
        {t(isOverview ? "real.overviewIntro" : isReadiness ? "real.readinessPageIntro" : "real.intro")}
      </p>
      <div className="flex flex-wrap gap-2">
        {isOverview && <>
          <Link className="btn-flat btn-accent" href={href("/shop")}>{t("journey.openShop")}</Link>
          <Link className="btn-flat" href={href("/history")}>{t("real.browseHistory")}</Link>
        </>}
        {isHistoryView && <>
          <Link className="btn-flat btn-accent" href={href("/shop")}>{t("real.comparePackages")}</Link>
          {view === "ledger" && <Link className="btn-flat" href={href("/history")}>{t("real.browseHistory")}</Link>}
        </>}
        {isReadiness && <>
          <Link className="btn-flat btn-accent" href={href("/shop")}>{t("journey.openShop")}</Link>
          <Link className="btn-flat" href={href("/history")}>{t("real.browseHistory")}</Link>
        </>}
      </div>
    </header>
      {!catalog && <div className="min-h-[28rem] space-y-3 sm:min-h-[15rem] lg:min-h-[13rem]" aria-live="polite">
        <p role="status" className="rounded-xl border border-[var(--hairline)] p-5">
          {t(failed ? "real.unavailable" : "shop.loading")} {t(failed ? "data.recovery" : "data.wait")}
        </p>
        {failed && <button type="button" className="btn-flat" onClick={() => setAttempt((n) => n + 1)}>{t("data.retry")}</button>}
      </div>}
      {catalog && (
        <section id="real-summary" className="min-h-[28rem] space-y-3 sm:min-h-[15rem] lg:min-h-[13rem]">
          <h2 className="font-serif text-2xl font-semibold">{t("real.summary")}</h2>
          <p className="text-sm text-[var(--muted)]">{t("shop.snapshot", { date: formatDate(catalog.generated_at) })}</p>
          <div className="grid gap-3 sm:grid-cols-3">
            {([["real.sourceCount", catalog.source_observations], ["real.comparableCount", catalog.history.eligible_series],
              ["real.publishedCount", catalog.history.series.length]] as const).map(([label, value]) => <div key={label} className="rounded-xl border border-[var(--hairline)] bg-[var(--surface)] p-4">
                <p className="num text-2xl font-semibold">{formatNumber(value)}</p><p className="mt-1 text-sm text-[var(--muted)]">{t(label)}</p>
              </div>)}
          </div>
          <p className="text-xs leading-5 text-[var(--muted)]">{t("real.selection", { series: catalog.history.total_limit, country: catalog.history.per_country_limit, points: catalog.history.per_series_limit })}</p>
        </section>
      )}
      {isReadiness && <>
        <section id="real-readiness" className="space-y-3 rounded-2xl border border-[var(--hairline)] p-4 sm:p-6">
          <h2 className="font-serif text-2xl font-semibold">{t("real.readiness")}</h2>
          <p className="text-sm leading-6">{t("real.readinessIntro")}</p>
          {catalog ? (
            <>
              <dl className="grid gap-4 sm:grid-cols-3">
                {([["real.normalizedWindows", catalog.readiness.complete_normalized_windows], ["real.screeningSeries", catalog.readiness.series_with_130_day_run],
                  ["real.knownSnapshots", catalog.readiness.snapshot_availability_days]] as const).map(([label, value]) => <div key={label}>
                    <dt className="text-sm text-[var(--muted)]">{t(label)}</dt><dd className="num text-2xl font-semibold">{formatNumber(value)}</dd>
                  </div>)}
              </dl>
              <ul className="list-disc space-y-2 pl-5 text-sm">{catalog.readiness.reasons.map((reason) => <li key={reason}>{t(`real.reason.${reason}`)}</li>)}</ul>
              <ForecastDistributionChart catalog={catalog} />
            </>
          ) : (
            <p role="status" className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-4 text-sm text-[var(--muted)]">
              {t(failed ? "real.unavailable" : "shop.loading")} {t(failed ? "data.recovery" : "data.wait")}
            </p>
          )}
          <p className="text-sm text-[var(--muted)]">{t("real.shrinkMissing")}</p>
        </section>
        <MobileDisclosure label={t("matchingLab.title")}><MatchingQueueLab /></MobileDisclosure>
        <MobileDisclosure label={t("journey.secondaryLabTitle")}>
        <section id="secondary-lab" className="space-y-3 rounded-2xl border border-[var(--hairline)] bg-[var(--surface-2)] p-4 sm:p-5">
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">{t("journey.secondaryLabBadge")}</p>
          <h2 className="font-serif text-xl font-semibold">{t("journey.secondaryLabTitle")}</h2>
          <p className="text-sm leading-6 text-[var(--muted)]">{t("journey.secondaryLabBody")}</p>
          <div className="flex flex-wrap gap-3">
            <Link className="btn-flat" href={href("/examples")}>{t("real.examples")}</Link>
            <Link className="btn-flat" href={href("/play")}>{t("real.nav.games")}</Link>
          </div>
        </section>
        </MobileDisclosure>
      </>}
      {catalog && <>
      {isOverview && <section id="journey-next" className="space-y-4">
        <h2 className="font-serif text-2xl font-semibold">{t("journey.heading")}</h2>
        <div className="grid gap-4 md:grid-cols-3">
          <article className="flex min-w-0 flex-col gap-3 rounded-2xl border border-[var(--hairline-strong)] bg-[var(--surface)] p-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">{t("journey.shop.kicker")}</p>
            <h3 className="font-serif text-lg font-semibold">{t("journey.shop.title")}</h3>
            <p className="text-sm leading-6 text-[var(--muted)]">{t("journey.shop.body")}</p>
            <Link className="btn-flat btn-accent mt-auto self-start" href={href("/shop")}>
              <span>{t("journey.openShop")}</span>
              <Icon name="arrowRight" size={16} />
            </Link>
          </article>
          <article className="flex min-w-0 flex-col gap-3 rounded-2xl border border-[var(--hairline)] bg-[var(--surface)] p-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">{t("journey.history.kicker")}</p>
            <h3 className="font-serif text-lg font-semibold">{t("journey.history.title")}</h3>
            <p className="text-sm leading-6 text-[var(--muted)]">{t("journey.history.body")}</p>
            <Link className="btn-flat mt-auto self-start" href={href("/history")}>
              <span>{t("real.browseHistory")}</span>
              <Icon name="arrowRight" size={16} />
            </Link>
          </article>
          <article className="flex min-w-0 flex-col gap-3 rounded-2xl border border-[var(--hairline)] bg-[var(--surface)] p-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">{t("journey.lab.kicker")}</p>
            <h3 className="font-serif text-lg font-semibold">{t("journey.lab.title")}</h3>
            <p className="text-sm leading-6 text-[var(--muted)]">{t("journey.lab.body")}</p>
            <Link className="btn-flat mt-auto self-start" href={href("/macro-health")}>
              <span>{t("journey.openReadiness")}</span>
              <Icon name="arrowRight" size={16} />
            </Link>
          </article>
        </div>
      </section>}
      {isHistoryView && <>
        <section id="real-ledger" className="space-y-4">
          <h2 className="font-serif text-2xl font-semibold">{t("real.ledger")}</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="text-sm">{t("shop.search")}<input className={field} type="search" value={query} onChange={(e) => { setQuery(e.target.value); setVisible(18); }} /></label>
            <label className="text-sm">{t("shop.country")}<select className={field} value={country} onChange={(e) => { setCountry(e.target.value); setVisible(18); }}><option value="">{t("shop.allCountries")}</option>{countries.map((code) => <option key={code}>{code}</option>)}</select></label>
            <label className="text-sm">{t("shop.currency")}<select className={field} value={currency} onChange={(e) => { setCurrency(e.target.value); setVisible(18); }}><option value="">{t("shop.allCurrencies")}</option>{currencies.map((code) => <option key={code}>{code}</option>)}</select></label>
            <label className="text-sm">{t("real.sort")}<select className={field} value={sort} onChange={(e) => setSort(e.target.value)}>{(["recent", "rise", "fall"] as const).map((key) => <option key={key} value={key}>{t(`real.sort.${key}`)}</option>)}</select></label>
          </div>
          <p role="status" className="text-sm text-[var(--muted)]">{t("shop.matches", { count: formatNumber(filtered.length) })}</p>
          {!filtered.length && <p>{t("shop.noMatches")}</p>}
          <div className="grid gap-4 md:grid-cols-2">
            {filtered.slice(0, visible).map((series) => <article key={series.id} className="flex min-w-0 flex-col gap-2 rounded-2xl border border-[var(--hairline)] bg-[var(--surface)] p-4">
              <p className="text-xs text-[var(--muted)]">{series.country} / {series.currency}. {t(`shop.basis.${series.price_basis}`)}</p>
              <h3 className="break-words font-semibold">{series.name}</h3>
              <p className="break-words text-xs text-[var(--muted)]">{series.store ?? t("shop.unknownStore")}{series.city ? `, ${series.city}` : ""}</p>
              <p className="num text-xl font-semibold">{money(series.previous_price, series.currency)} → {money(series.latest_price, series.currency)}</p>
              <p className="text-sm">{Number(series.price_change_pct) > 0 ? "+" : ""}{formatNumber(Number(series.price_change_pct), { maximumFractionDigits: 2 })}%</p>
              <p className="text-xs text-[var(--muted)]">{formatDate(series.points[series.points.length - 2].observed_at)} → {formatDate(series.points[series.points.length - 1].observed_at)}</p>
              <button className="btn-flat btn-accent mt-auto self-start" type="button" onClick={() => {
                setSelected(series.id); requestAnimationFrame(() => document.getElementById("price-evidence")?.scrollIntoView({ block: "start" }));
              }} aria-label={`${t("real.inspect")}: ${series.name}`}>{t("real.inspect")}</button>
            </article>)}
          </div>
          {filtered.length > visible && <button className="btn-flat" type="button" onClick={() => setVisible((n) => n + 18)}>{t("shop.more")}</button>}
        </section>
        {active && <Evidence key={active.id} series={active} />}
      </>}
    </>}
    <MobileDisclosure label={t("shop.sourceTitle")}>
    <section id="real-source" className="space-y-2 border-t border-[var(--hairline)] pt-5 text-sm leading-6">
      <h2 className="font-semibold">{t("shop.sourceTitle")}</h2><p className="text-[var(--muted)]">{t("real.sourceNotice")}</p>
      <div className="flex flex-wrap gap-4"><a className="underline" href="https://prices.openfoodfacts.org/" target="_blank" rel="noreferrer">Open Prices / Open Food Facts</a>
        {catalog && <a className="underline" href={withBasePath("/data/open-prices.json")} download="open-prices.json">{t("shop.download")}</a>}
        <Link className="underline" href={href("/examples")}>{t("real.examples")}</Link>
        <Link className="underline" href={href("/play")}>{t("real.nav.games")}</Link></div>
    </section>
    </MobileDisclosure>
  </div>;
}
