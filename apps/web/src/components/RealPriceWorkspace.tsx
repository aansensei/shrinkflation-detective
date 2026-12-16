"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { MobileDisclosure } from "@/components/MobileDisclosure";
import { CheckoutPlanner } from "@/components/CheckoutPlanner";
import { ConstantQuantityBasket } from "@/components/ConstantQuantityBasket";
import { Icon } from "@/components/Icon";
import { PersonalPriceBook } from "@/components/PersonalPriceBook";
import { useI18n } from "@/i18n/context";
import { withBasePath } from "@/lib/basePath";
import { loadValidatedRealCatalog } from "@/lib/openPricesClient";
import { compareOffers, filterPrices, observationQuantity, SHOPPING_UNITS,
  type PriceBookEntry, type RealCatalog, type RealPrice, type ShoppingUnit } from "@/lib/shopping";

interface Entry {
  price: string;
  quantity: string;
  packs: string;
  unit: ShoppingUnit;
  currency: string;
  source: RealPrice | null;
  personalSource: { name: string; purchasedOn: string; store: string } | null;
  edited: boolean;
}

const emptyEntry = (): Entry => ({ price: "", quantity: "", packs: "1", unit: "g",
  currency: "USD", source: null, personalSource: null, edited: false });
const fieldClass = "min-h-[44px] w-full min-w-0 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface)] px-3 py-2 text-base text-[var(--ink)]";

function OfferEditor({ entry, slot, onChange, onClear }: {
  entry: Entry; slot: string; onChange: (patch: Partial<Entry>) => void; onClear: () => void;
}) {
  const { t, formatDate } = useI18n();
  return <fieldset className="min-w-0 rounded-2xl border border-[var(--hairline)] bg-[var(--surface)] p-3 sm:p-5">
    <legend className="px-2 font-semibold">{t("shop.offer", { slot })}</legend>
    <div className="mb-2.5 flex items-start justify-between gap-3 sm:mb-4">
      <p className="min-w-0 break-words text-sm font-medium">{entry.source?.name ?? entry.personalSource?.name ?? t("shop.manual")}</p>
      <button className="btn-flat shrink-0" type="button" onClick={onClear}>{t("shop.clear")}</button>
    </div>
    <div className="grid grid-cols-2 gap-2.5 sm:gap-3">
      <label className="text-sm">{t("shop.price")}
        <input className={`${fieldClass} num`} type="number" inputMode="decimal" min="0" step="any"
          value={entry.price} onChange={(e) => onChange({ price: e.target.value })} />
      </label>
      <label className="text-sm">{t("shop.currency")}
        <input className={fieldClass} value={entry.currency} maxLength={3} autoCapitalize="characters"
          onChange={(e) => onChange({ currency: e.target.value.toUpperCase() })} />
      </label>
      <label className="text-sm">{t("shop.quantity")}
        <input className={`${fieldClass} num`} type="number" inputMode="decimal" min="0" step="any"
          value={entry.quantity} onChange={(e) => onChange({ quantity: e.target.value })} />
      </label>
      <label className="text-sm">{t("shop.unit")}
        <select className={fieldClass} value={entry.unit}
          onChange={(e) => onChange({ unit: e.target.value as ShoppingUnit })}>
          {SHOPPING_UNITS.map((unit) => <option key={unit} value={unit}>{t(`shop.unit.${unit}`)}</option>)}
        </select>
      </label>
      <label className="col-span-2 text-sm">{t("shop.packs")}
        <input className={`${fieldClass} num`} type="number" inputMode="numeric" min="1" step="1"
          value={entry.packs} onChange={(e) => onChange({ packs: e.target.value })} />
      </label>
    </div>
    {entry.source && <p className="mt-3 text-xs leading-5 text-[var(--muted)]">
      {t(entry.edited ? "shop.editedReference" : "shop.reference", {
        date: formatDate(entry.source.observed_at),
      })}
      {entry.source.price_basis === "package" && <> {t("shop.needQuantity")}</>}
    </p>}
    {!entry.source && entry.personalSource && <p className="mt-3 text-xs leading-5 text-[var(--muted)]">
      {t("priceBook.loadedInCompare", {
        date: formatDate(entry.personalSource.purchasedOn),
      })}
    </p>}
  </fieldset>;
}

const PENDING_COMPARE_KEY = "sd-pending-compare-slot";

export function RealPriceWorkspace({ mode = "all" }: { mode?: "all" | "compare" | "tools" }) {
  const { t, href, locale, formatNumber, formatDate } = useI18n();
  const showCompare = mode === "all" || mode === "compare";
  const showTools = mode === "all" || mode === "tools";
  const [attempt, setAttempt] = useState(0);
  const [catalog, setCatalog] = useState<RealCatalog | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");
  const [entries, setEntries] = useState<[Entry, Entry]>(() => [emptyEntry(), emptyEntry()]);
  const [priceBookEntries, setPriceBookEntries] = useState<PriceBookEntry[]>([]);
  const [query, setQuery] = useState("");
  const [country, setCountry] = useState("");
  const [currency, setCurrency] = useState("");
  const [days, setDays] = useState(0);
  const [visible, setVisible] = useState(24);

  useEffect(() => {
    if (!showCompare || typeof window === "undefined") return;
    try {
      const raw = window.sessionStorage.getItem(PENDING_COMPARE_KEY);
      if (!raw) return;
      window.sessionStorage.removeItem(PENDING_COMPARE_KEY);
      const parsed = JSON.parse(raw) as { slot?: 0 | 1; entry?: Entry };
      if ((parsed.slot === 0 || parsed.slot === 1) && parsed.entry) {
        const slot = parsed.slot;
        const entry = parsed.entry;
        setEntries((previous) => {
          const next: [Entry, Entry] = [...previous];
          next[slot] = entry;
          return next;
        });
      }
    } catch {
      // Ignore unavailable or malformed session storage.
    }
  }, [showCompare]);

  useEffect(() => {
    if (!showTools) return;
    let cancelled = false;
    setLoadState("loading");
    loadValidatedRealCatalog()
      .then((value) => {
        if (!cancelled) {
          setCatalog(value);
          setLoadState("ready");
        }
      })
      .catch(() => {
        if (!cancelled) setLoadState("error");
      });
    return () => {
      cancelled = true;
    };
  }, [showTools, attempt]);

  const countries = useMemo(() => {
    const display = new Intl.DisplayNames([locale], { type: "region" });
    return (catalog?.countries ?? []).filter((c) => c.published > 0)
      .map((c) => ({ code: c.code, name: display.of(c.code) ?? c.code }))
      .sort((a, b) => a.name.localeCompare(b.name, locale));
  }, [catalog, locale]);
  const currencies = useMemo(() => Array.from(new Set(catalog?.observations.map((r) => r.currency)))
    .sort(), [catalog]);
  const filtered = useMemo(() => filterPrices(catalog?.observations ?? [], query, country,
    currency, days, Date.now()), [catalog, query, country, currency, days]);
  const comparison = compareOffers(...entries.map((e) => ({ price: Number(e.price),
    quantity: Number(e.quantity), packs: Number(e.packs), unit: e.unit, currency: e.currency,
  })) as [Parameters<typeof compareOffers>[0], Parameters<typeof compareOffers>[1]]);
  const money = (amount: number, code: string) => {
    try {
      return new Intl.NumberFormat(
        locale === "vi" ? "vi-VN" : "en-US", { style: "currency", currency: code,
          maximumFractionDigits: 4 },
      ).format(amount);
    } catch {
      return `${formatNumber(amount, { maximumFractionDigits: 4 })} ${code}`;
    }
  };

  function edit(index: 0 | 1, patch: Partial<Entry>) {
    setEntries((previous) => {
      const next: [Entry, Entry] = [...previous];
      next[index] = { ...next[index], ...patch, edited: true };
      return next;
    });
  }

  function importPrice(row: RealPrice, index: 0 | 1) {
    const { unit, quantity } = observationQuantity(row);
    const nextEntry: Entry = {
      price: row.price, currency: row.currency, quantity, unit, packs: "1",
      source: row, personalSource: null, edited: false,
    };
    if (!showCompare && typeof window !== "undefined") {
      try {
        window.sessionStorage.setItem(PENDING_COMPARE_KEY, JSON.stringify({ slot: index, entry: nextEntry }));
      } catch {
        // Ignore restricted storage.
      }
      window.location.assign(withBasePath(href("/shop#shop-compare")));
      return;
    }
    setEntries((previous) => {
      const next: [Entry, Entry] = [...previous];
      next[index] = nextEntry;
      return next;
    });
    document.getElementById("shop-compare")?.scrollIntoView({ block: "start" });
  }

  function usePersonalEntry(row: PriceBookEntry, index: 0 | 1) {
    const nextEntry: Entry = {
      price: String(row.price),
      currency: row.currency,
      quantity: String(row.quantity),
      unit: row.unit,
      packs: String(row.packs),
      source: null,
      personalSource: {
        name: row.name,
        purchasedOn: row.purchased_on,
        store: row.store,
      },
      edited: false,
    };
    if (!showCompare && typeof window !== "undefined") {
      try {
        window.sessionStorage.setItem(PENDING_COMPARE_KEY, JSON.stringify({ slot: index, entry: nextEntry }));
      } catch {
        // Ignore restricted storage.
      }
      window.location.assign(withBasePath(href("/shop#shop-compare")));
      return;
    }
    setEntries((previous) => {
      const next: [Entry, Entry] = [...previous];
      next[index] = nextEntry;
      return next;
    });
    document.getElementById("shop-compare")?.scrollIntoView({ block: "start" });
  }

  return <div className="space-y-6 sm:space-y-10">
    <header className="space-y-2 border-b border-[var(--hairline)] pb-4 sm:space-y-3 sm:pb-6">
      <p className="text-xs font-semibold uppercase tracking-widest text-[var(--aqua-deep)]">
        {t(mode === "tools" ? "shop.toolsEyebrow" : "shop.eyebrow")}
      </p>
      <h1 className="font-serif text-3xl font-semibold sm:text-5xl">
        {t(mode === "tools" ? "shop.toolsTitle" : "shop.title")}
      </h1>
      <p className="max-w-[70ch] text-sm leading-6 text-[var(--muted)] sm:text-base">
        {t(mode === "tools" ? "shop.toolsIntro" : "shop.intro")}
      </p>
      <div className="flex flex-wrap gap-3">
        {mode === "tools" ? (
          <>
            <Link className="btn-flat btn-accent inline-flex" href={href("/shop")}>
              <Icon name="arrowLeft" size={16} />
              <span>{t("shop.backToCompare")}</span>
            </Link>
            <a className="btn-flat inline-flex" href="#price-book">{t("priceBook.jump")}</a>
            <a className="btn-flat inline-flex" href="#basket-analysis">{t("basket.jump")}</a>
            <a className="btn-flat inline-flex" href="#checkout-planner">{t("checkout.jump")}</a>
            <a className="btn-flat inline-flex" href="#real-prices">{t("shop.browse")}</a>
          </>
        ) : mode === "compare" ? (
          <Link className="btn-flat inline-flex" href={href("/shop/tools")}>
            <span>{t("shop.toolsLinkCta")}</span>
            <Icon name="arrowRight" size={16} />
          </Link>
        ) : (
          <>
            <a className="btn-flat btn-accent inline-flex" href="#real-prices">{t("shop.browse")}</a>
            <a className="btn-flat inline-flex" href="#price-book">{t("priceBook.jump")}</a>
            <a className="btn-flat inline-flex" href="#basket-analysis">{t("basket.jump")}</a>
          </>
        )}
      </div>
    </header>

    {showCompare && <section id="shop-compare" className="space-y-4" aria-labelledby="compare-title">
      <div><h2 id="compare-title" className="font-serif text-2xl font-semibold">{t("shop.compareTitle")}</h2>
        <p className="mt-2 text-sm leading-6 text-[var(--muted)]">{t("shop.compareIntro")}</p></div>
      <form onSubmit={(event) => event.preventDefault()}>
        <div className="grid gap-4 md:grid-cols-2">
          {entries.map((entry, index) => <OfferEditor key={index} entry={entry}
            slot={index === 0 ? "A" : "B"} onChange={(patch) => edit(index as 0 | 1, patch)}
            onClear={() => setEntries((previous) => index === 0 ? [emptyEntry(), previous[1]] :
              [previous[0], emptyEntry()])} />)}
        </div>
      </form>
      <div role="status" aria-live="polite"
        className="rounded-2xl border border-[var(--hairline-strong)] bg-[var(--surface-2)] p-5">
        {comparison.status === "ready" ? <>
          <p className="font-semibold">{comparison.cheaper === null ? t("shop.tie") :
            t("shop.winner", { slot: comparison.cheaper === 0 ? "A" : "B",
              percent: formatNumber(comparison.savingPercent, { maximumFractionDigits: 2 }) })}</p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {comparison.unitPrices.map((amount, index) => <p className="num min-w-0 break-words" key={index}>
              {index === 0 ? "A" : "B"}: {money(amount, comparison.currency)} / {comparison.per} {t(`shop.measure.${comparison.dimension}`)}
            </p>)}
          </div>
        </> : <p>{t(`shop.validation.${comparison.reason}`)}</p>}
        <p className="mt-3 text-xs leading-5 text-[var(--muted)]">{t("shop.equivalence")}</p>
      </div>
    </section>}

    {mode === "compare" && (
      <section
        id="shop-tools-link"
        aria-labelledby="shop-tools-link-heading"
        className="panel-tint flex flex-col items-start justify-between gap-4 p-5 sm:flex-row sm:items-center"
      >
        <div className="space-y-1">
          <h2 id="shop-tools-link-heading" className="font-serif text-xl font-semibold">
            {t("shop.toolsLinkTitle")}
          </h2>
          <p className="max-w-[58ch] text-sm leading-6 text-[var(--muted)]">
            {t("shop.toolsLinkBody")}
          </p>
        </div>
        <Link href={href("/shop/tools")} className="btn-flat btn-accent shrink-0">
          <span>{t("shop.toolsLinkCta")}</span>
          <Icon name="arrowRight" size={16} />
        </Link>
      </section>
    )}

    {showTools && <>
    <MobileDisclosure label={t("priceBook.title")} initiallyOpen>
    <PersonalPriceBook
      onUseEntry={usePersonalEntry}
      formatMoney={money}
      onEntriesChange={setPriceBookEntries}
    />

    </MobileDisclosure>
    <MobileDisclosure label={t("basket.title")}>
    <ConstantQuantityBasket entries={priceBookEntries} formatMoney={money} />
    </MobileDisclosure>
    <MobileDisclosure label={t("checkout.title")}>

    <CheckoutPlanner
      priceBookEntries={priceBookEntries}
      publicObservations={catalog?.observations ?? []}
      formatMoney={money}
    />

    </MobileDisclosure>
    <MobileDisclosure label={t("shop.catalogTitle")}>
    <section id="real-prices" className="space-y-4" aria-labelledby="real-prices-title">
      <h2 id="real-prices-title" className="font-serif text-2xl font-semibold">{t("shop.catalogTitle")}</h2>
      <p className="text-sm leading-6 text-[var(--muted)]">{t("shop.recordedNotice")}</p>
      {loadState === "loading" && <p role="status">{t("shop.loading")}</p>}
      {loadState === "error" && <div role="status" className="rounded-xl border border-[var(--hairline)] p-4">
        <p className="font-semibold">{t("shop.unavailable")}</p><p className="mt-2 text-sm">{t("shop.unavailableBody")} {t("data.recovery")}</p>
        <button className="btn-flat mt-3" type="button" onClick={() => setAttempt((n) => n + 1)}>{t("data.retry")}</button>
      </div>}
      {catalog && <>
        <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface)] p-4 text-sm leading-6">
          <p>{t("shop.snapshot", { date: formatDate(catalog.generated_at) })}</p>
          <p>{t("shop.coverage", { published: formatNumber(catalog.observations.length),
            eligible: formatNumber(catalog.eligible_observations) })}</p>
          <p className="text-[var(--muted)]">{t("shop.selection", { limit: catalog.per_country_limit })}</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className="text-sm sm:col-span-2 lg:col-span-1">{t("shop.search")}
            <input className={fieldClass} type="search" value={query} maxLength={100}
              placeholder={t("shop.searchPlaceholder")}
              onChange={(e) => { setQuery(e.target.value); setVisible(24); }} /></label>
          <label className="text-sm">{t("shop.country")}
            <select className={fieldClass} value={country}
              onChange={(e) => { setCountry(e.target.value); setVisible(24); }}>
              <option value="">{t("shop.allCountries")}</option>
              {countries.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
            </select></label>
          <label className="text-sm">{t("shop.currency")}
            <select className={fieldClass} value={currency}
              onChange={(e) => { setCurrency(e.target.value); setVisible(24); }}>
              <option value="">{t("shop.allCurrencies")}</option>
              {currencies.map((c) => <option key={c} value={c}>{c}</option>)}
            </select></label>
          <label className="text-sm">{t("shop.recency")}
            <select className={fieldClass} value={days}
              onChange={(e) => { setDays(Number(e.target.value)); setVisible(24); }}>
              <option value={0}>{t("shop.allDates")}</option>
              {[30, 90, 365].map((d) => <option key={d} value={d}>{t("shop.days", { count: d })}</option>)}
            </select></label>
        </div>
        <p role="status" className="num text-sm text-[var(--muted)]">{t("shop.matches", { count: formatNumber(filtered.length) })}</p>
        {!filtered.length && <p className="rounded-xl border border-[var(--hairline)] p-5">{t("shop.noMatches")}</p>}
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filtered.slice(0, visible).map((row) => <article key={row.id}
            className="flex min-w-0 flex-col gap-3 rounded-2xl border border-[var(--hairline)] bg-[var(--surface)] p-4">
            <div className="min-w-0"><p className="text-xs text-[var(--muted)]">{row.country} / {row.currency}</p>
              <h3 className="mt-1 break-words font-semibold">{row.name}</h3>
              {row.brand && <p className="break-words text-xs text-[var(--muted)]">{row.brand}</p>}</div>
            <p className="num text-xl font-semibold">{money(Number(row.price), row.currency)}
              <span className="ml-1 font-sans text-xs font-normal">{t(`shop.basis.${row.price_basis}`)}</span></p>
            <p className="text-xs leading-5 text-[var(--muted)]">
              {t("shop.observed", { date: formatDate(row.observed_at) })}<br />
              {row.store ?? t("shop.unknownStore")}{row.city ? `, ${row.city}` : ""}<br />
              <span className="break-all">{row.barcode}</span>
            </p>
            {row.discounted && <p className="text-xs">{t("shop.discounted")}</p>}
            {row.price_basis === "package" && <p className="text-xs leading-5 text-[var(--muted)]">{t("shop.needQuantity")}</p>}
            <div className="mt-auto flex flex-wrap gap-2">
              {([0, 1] as const).map((index) => <button key={index} type="button"
                className="btn-flat btn-accent" onClick={() => importPrice(row, index)}
                aria-label={`${t("shop.use", { slot: index === 0 ? "A" : "B" })}: ${row.name}`}>
                {t("shop.use", { slot: index === 0 ? "A" : "B" })}
              </button>)}
            </div>
          </article>)}
        </div>
        {filtered.length > visible && <button type="button" className="btn-flat btn-accent"
          onClick={() => setVisible((n) => n + 24)}>{t("shop.more")}</button>}
      </>}
    </section>

    </MobileDisclosure>
    <MobileDisclosure label={t("shop.sourceTitle")}>
    <section id="shop-source" className="space-y-2 border-t border-[var(--hairline)] pt-6 text-sm leading-6">
      <h2 className="font-semibold">{t("shop.sourceTitle")}</h2>
      <p className="text-[var(--muted)]">{t("shop.sourceBody")}</p>
      <div className="flex flex-wrap gap-4">
        <a className="underline" href="https://prices.openfoodfacts.org/" target="_blank" rel="noreferrer">Open Prices / Open Food Facts</a>
        <a className="underline" href="https://openfoodfacts.github.io/open-prices/guides/data/" target="_blank" rel="noreferrer">ODbL-1.0</a>
        {catalog && <a className="underline" href={withBasePath("/data/open-prices.json")} download="open-prices.json">{t("shop.download")}</a>}
      </div>
    </section>
    </MobileDisclosure>
    </>}
  </div>;
}
