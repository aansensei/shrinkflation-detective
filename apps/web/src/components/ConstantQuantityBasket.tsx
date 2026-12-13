"use client";

import { useEffect, useMemo, useState } from "react";
import { Icon } from "@/components/Icon";
import { useI18n } from "@/i18n/context";
import {
  analyzeConstantQuantityBasket,
  readBasketConfig,
  suggestBasketConfig,
  writeBasketConfig,
  type BasketConfig,
} from "@/lib/basket";
import { buildPersonalPurchaseHistory, type PriceBookEntry } from "@/lib/shopping";

const fieldClass =
  "min-h-[44px] w-full min-w-0 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface)] px-3 py-2 text-base text-[var(--ink)]";

function formatSignedMoney(
  value: number,
  currency: string,
  formatMoney: (amount: number, code: string) => string,
): string {
  if (Math.abs(value) < 1e-9) return formatMoney(0, currency);
  const sign = value > 0 ? "+" : "-";
  return `${sign}${formatMoney(Math.abs(value), currency)}`;
}

function formatSignedPercent(
  value: number,
  formatNumber: (n: number, options?: Intl.NumberFormatOptions) => string,
  suffix = "%",
): string {
  if (Math.abs(value) < 1e-9) return `0${suffix}`;
  const sign = value > 0 ? "+" : "-";
  return `${sign}${formatNumber(Math.abs(value), { maximumFractionDigits: 2 })}${suffix}`;
}

function safeStorage(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

// Purchase history accepts digit barcodes only; the GS1 prefix 2 is reserved for
// in-store use, so the sample cannot collide with a real product.
const SAMPLE_ENTRIES: readonly PriceBookEntry[] = [
  {
    id: "sample-oats-2026-01",
    source: "user",
    name: "Example Oats (sample)",
    barcode: "2000000000015",
    store: "Sample Market",
    purchased_on: "2026-01-10",
    price: 4,
    quantity: 400,
    packs: 1,
    unit: "g",
    currency: "USD",
  },
  {
    id: "sample-oats-2026-02",
    source: "user",
    name: "Example Oats (sample)",
    barcode: "2000000000015",
    store: "Sample Market",
    purchased_on: "2026-02-10",
    price: 4,
    quantity: 350,
    packs: 1,
    unit: "g",
    currency: "USD",
  },
];

interface ConstantQuantityBasketProps {
  entries: readonly PriceBookEntry[];
  formatMoney: (amount: number, code: string) => string;
}

export function ConstantQuantityBasket({ entries, formatMoney }: ConstantQuantityBasketProps) {
  const { t, formatNumber, formatDate } = useI18n();
  const [config, setConfig] = useState<BasketConfig>(() => suggestBasketConfig(entries));
  const [hydrated, setHydrated] = useState(false);
  const [sampleMode, setSampleMode] = useState(false);
  const [configBeforeSample, setConfigBeforeSample] = useState<BasketConfig | null>(null);
  const [dateSuggestionStatus, setDateSuggestionStatus] = useState("");
  const basketEntries = sampleMode ? SAMPLE_ENTRIES : entries;

  const history = useMemo(() => buildPersonalPurchaseHistory(basketEntries), [basketEntries]);

  const availableCurrencies = useMemo(() => {
    const codes = new Set<string>();
    for (const g of history.groups) codes.add(g.currency);
    for (const e of basketEntries) {
      if (/^[A-Z]{3}$/.test(e.currency)) codes.add(e.currency);
    }
    return [...codes].sort();
  }, [basketEntries, history.groups]);

  useEffect(() => {
    const stored = readBasketConfig(safeStorage());
    if (stored) {
      setConfig(stored);
    } else {
      setConfig(suggestBasketConfig(entries));
    }
    setHydrated(true);
    // Re-sync only when initial hydration runs or entries transition from empty to populated while unconfigured.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    const hasStored = readBasketConfig(safeStorage()) !== null;
    if (!hasStored && entries.length > 0 && !config.period0.start && !config.period1.start) {
      setConfig(suggestBasketConfig(entries));
    }
  }, [entries, hydrated, config.period0.start, config.period1.start]);

  function updateConfig(updater: (prev: BasketConfig) => BasketConfig) {
    setConfig((prev) => {
      const next = updater(prev);
      if (!sampleMode) writeBasketConfig(safeStorage(), next);
      return next;
    });
  }

  function suggestDates() {
    const suggested = suggestBasketConfig(basketEntries);
    const hasTwoPeriods = Boolean(
      suggested.period0.start && suggested.period0.end &&
      suggested.period1.start && suggested.period1.end,
    );
    if (!hasTwoPeriods) {
      setDateSuggestionStatus(t("basket.autoDatesUnavailable"));
      return;
    }
    setConfig(suggested);
    if (!sampleMode) writeBasketConfig(safeStorage(), suggested);
    setDateSuggestionStatus(t(sampleMode ? "basket.sampleDatesSuccess" : "basket.autoDatesSuccess"));
  }

  function loadSample() {
    setConfigBeforeSample(config);
    setConfig(suggestBasketConfig(SAMPLE_ENTRIES));
    setSampleMode(true);
    setDateSuggestionStatus("");
  }

  function returnToMyData() {
    setSampleMode(false);
    setConfig(configBeforeSample ?? suggestBasketConfig(entries));
    setConfigBeforeSample(null);
    setDateSuggestionStatus("");
  }

  const currencyGroups = useMemo(
    () => history.groups.filter((g) => g.currency === config.currency),
    [history.groups, config.currency],
  );

  const analysis = useMemo(
    () => analyzeConstantQuantityBasket(basketEntries, config),
    [basketEntries, config],
  );

  const maxAbsContribution = useMemo(() => {
    if (analysis.status !== "ready" || analysis.matchedItems.length === 0) return 1;
    let peak = 0;
    for (const item of analysis.matchedItems) {
      peak = Math.max(
        peak,
        Math.abs(item.priceContribution),
        Math.abs(item.sizeContribution),
        Math.abs(item.totalChange),
      );
    }
    return peak > 0 ? peak : 1;
  }, [analysis]);

  const selectedSet = new Set(config.selectedGroupKeys);
  const leadItem = analysis.status === "ready" && analysis.matchedItems.length === 1 ? analysis.matchedItems[0] : null;
  const leadPer = leadItem ? (leadItem.dimension === "g" || leadItem.dimension === "ml" ? 100 : 1) : 100;

  return (
    <section
      id="basket-analysis"
      className="space-y-5 rounded-2xl border border-[var(--hairline)] bg-[var(--surface)] p-4 sm:p-6"
      aria-labelledby="basket-analysis-title"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 id="basket-analysis-title" className="font-serif text-xl font-semibold sm:text-2xl">
              {t("basket.title")}
            </h3>
            <span className="rounded-full border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--aqua-deep)]">
              {sampleMode ? t("macro.sampleBadge") : t("priceBook.userBadge")}
            </span>
          </div>
          <p className="max-w-[72ch] text-xs leading-5 text-[var(--muted)] sm:text-sm sm:leading-6">
            {t("basket.intro")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {sampleMode ? (
            <button type="button" className="btn-flat btn-accent" onClick={returnToMyData}>
              <span>{t("basket.sampleReturnBtn")}</span>
            </button>
          ) : (
            <button type="button" className="btn-flat" onClick={loadSample}>
              <span>{t("basket.sampleBtn")}</span>
            </button>
          )}
          <button type="button" className="btn-flat" onClick={suggestDates}>
            <Icon name="reset" size={16} />
            <span>{t("basket.autoDatesBtn")}</span>
          </button>
        </div>
      </div>

      {dateSuggestionStatus && (
        <p role="status" aria-live="polite" className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] px-3.5 py-2.5 text-xs text-[var(--muted)]">
          {dateSuggestionStatus}
        </p>
      )}

      {sampleMode && (
        <p role="status" className="basket-mode-transition rounded-xl border border-[var(--warn)]/50 bg-[var(--surface-2)] p-3.5 text-xs leading-5 text-[var(--ink)]">
          {t("basket.sampleBanner")}
        </p>
      )}

      <div key={sampleMode ? "sample-result" : "personal-result"} role="status" aria-live="polite" className="basket-mode-transition space-y-4">
        {analysis.status === "not_ready" ? (
          <div className="rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface-2)] p-4 space-y-2">
            <p className="text-sm font-semibold text-[var(--ink)]">
              {t(`basket.status.${analysis.reason}` as Parameters<typeof t>[0])}
            </p>
            <p className="text-xs leading-5 text-[var(--muted)]">
              {t("basket.notReadyHint")}
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            <p className="rounded-xl border border-[var(--aqua-deep)]/40 bg-[var(--surface-2)] p-3.5 text-sm leading-6 text-[var(--ink)]">
              {t("basket.resultTakeaway", {
                b0: formatMoney(analysis.baseTotal0, analysis.currency),
                b1: formatMoney(analysis.sameContentsTotal1, analysis.currency),
                change: formatSignedMoney(analysis.absoluteChange, analysis.currency, formatMoney),
                changePct: formatSignedPercent(analysis.percentageChange, formatNumber),
                priceEffect: formatSignedMoney(analysis.totalPriceContribution, analysis.currency, formatMoney),
                sizeEffect: formatSignedMoney(analysis.totalSizeContribution, analysis.currency, formatMoney),
              })}
            </p>

            {leadItem && (
              <div
                data-basket-shrink-visual="true"
                className="space-y-3 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface-2)] p-3.5 sm:p-4"
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <p className="text-xs font-semibold text-[var(--ink)] sm:text-sm">
                    {t("basket.visualHeading", { name: leadItem.name })}
                  </p>
                  <p className="num text-xs text-[var(--muted)]">
                    {t("basket.dateRange", {
                      start: formatDate(leadItem.date0),
                      end: formatDate(leadItem.date1),
                    })}
                  </p>
                </div>

                {(() => {
                  const unitLabel = t(`shop.measure.${leadItem.dimension}` as Parameters<typeof t>[0]);
                  const maxQ = Math.max(leadItem.totalNormalized0, leadItem.totalNormalized1, 1);
                  const qFromRatio = Math.max(0.06, leadItem.totalNormalized0 / maxQ);
                  const qToRatio = Math.max(0.06, leadItem.totalNormalized1 / maxQ);
                  const maxP = Math.max(leadItem.price0, leadItem.price1, 1);
                  const pToRatio = Math.max(0.06, leadItem.price1 / maxP);
                  return (
                    <div className="space-y-2.5 text-xs">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-baseline justify-between gap-2">
                          <span className="font-medium text-[var(--ink)]">{t("basket.visualContentsRow")}</span>
                          <span className="num font-semibold text-[var(--ink)]">
                            {formatNumber(leadItem.totalNormalized0, { maximumFractionDigits: 2 })} {unitLabel} {"->"}{" "}
                            {formatNumber(leadItem.totalNormalized1, { maximumFractionDigits: 2 })} {unitLabel}{" "}
                            <span className={leadItem.quantityChangePct < 0 ? "text-[var(--alert)]" : "text-[var(--aqua-deep)]"}>
                              ({formatSignedPercent(leadItem.quantityChangePct, formatNumber)})
                            </span>
                          </span>
                        </div>
                        <div className="relative h-3 w-full overflow-hidden rounded-full border border-dashed border-[var(--hairline-strong)] bg-[var(--surface)]">
                          <div
                            key={`q-${leadItem.groupKey}-${leadItem.date0}-${leadItem.date1}-${sampleMode}`}
                            data-basket-quantity-bar="true"
                            className="basket-quantity-bar-fill basket-quantity-bar-animate h-full w-full rounded-full"
                            style={{
                              ["--shrink-from" as string]: String(qFromRatio),
                              ["--shrink-ratio" as string]: String(qToRatio),
                              backgroundColor:
                                leadItem.totalNormalized1 < leadItem.totalNormalized0
                                  ? "var(--alert)"
                                  : "var(--aqua-deep)",
                            }}
                          />
                        </div>
                      </div>

                      <div className="space-y-1">
                        <div className="flex flex-wrap items-baseline justify-between gap-2">
                          <span className="font-medium text-[var(--ink)]">{t("basket.visualPriceRow")}</span>
                          <span className="num font-semibold text-[var(--ink)]">
                            {formatMoney(leadItem.price0, leadItem.currency)} {"->"}{" "}
                            {formatMoney(leadItem.price1, leadItem.currency)}{" "}
                            <span className="text-[var(--muted)]">
                              ({formatSignedPercent(leadItem.shelfPriceChangePct, formatNumber)})
                            </span>
                          </span>
                        </div>
                        <div className="h-3 w-full overflow-hidden rounded-full border border-[var(--hairline)] bg-[var(--surface)]">
                          <div
                            data-basket-price-bar="true"
                            className="basket-quantity-bar-fill h-full w-full rounded-full bg-[var(--ink)] opacity-80"
                            style={{
                              ["--shrink-ratio" as string]: String(pToRatio),
                            }}
                          />
                        </div>
                      </div>

                      <p className="num text-xs text-[var(--aqua-deep)] font-medium">
                        {t("basket.visualUnitCostNote", {
                          unit0: formatMoney(leadItem.unitPrice0, leadItem.currency),
                          unit1: formatMoney(leadItem.unitPrice1, leadItem.currency),
                          per: formatNumber(leadPer),
                          unit: unitLabel,
                          unitChangePct: formatSignedPercent(leadItem.unitCostChangePct, formatNumber),
                        })}
                      </p>
                    </div>
                  );
                })()}
              </div>
            )}

            {analysis.coverage.isPartialSubset && (
              <div className="rounded-xl border border-[var(--warn)]/50 bg-[var(--surface-2)] p-3.5 text-xs leading-5 text-[var(--ink)]">
                <p className="font-semibold">{t("basket.partialSubsetTitle")}</p>
                <p className="mt-1 text-[var(--muted)]">
                  {t("basket.partialSubsetBody", {
                    matched: formatNumber(analysis.coverage.matchedGroupCount),
                    selected: formatNumber(analysis.coverage.selectedGroupCount),
                    excluded: formatNumber(analysis.coverage.excludedCount),
                    coveragePct:
                      analysis.coverage.expenditureCoveragePct === null
                        ? "0"
                        : formatNumber(analysis.coverage.expenditureCoveragePct, {
                            maximumFractionDigits: 1,
                          }),
                  })}
                </p>
              </div>
            )}

            {analysis.usesDefaultUnitWeights && (
              <p className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] px-3.5 py-2.5 text-xs leading-5 text-[var(--muted)]">
                {t("basket.defaultWeightsNotice")}
              </p>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
                <p className="text-xs text-[var(--muted)]">{t("basket.b0Label")}</p>
                <p className="num mt-1 text-xl font-semibold text-[var(--ink)]">
                  {formatMoney(analysis.baseTotal0, analysis.currency)}
                </p>
                <p className="num mt-1 text-[11px] text-[var(--muted)]">
                  {t("basket.dateRange", {
                    start: formatDate(analysis.period0.start),
                    end: formatDate(analysis.period0.end),
                  })}
                </p>
              </div>

              <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
                <p className="text-xs text-[var(--muted)]">{t("basket.b1Label")}</p>
                <p className="num mt-1 text-xl font-semibold text-[var(--aqua-deep)]">
                  {formatMoney(analysis.sameContentsTotal1, analysis.currency)}
                </p>
                <p className="mt-1 text-[11px] text-[var(--muted)]">
                  {t("basket.b1AnalyticalNote")}
                </p>
              </div>

              <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
                <p className="text-xs text-[var(--muted)]">{t("basket.changeLabel")}</p>
                <p className="num mt-1 text-xl font-semibold text-[var(--ink)]">
                  {formatSignedMoney(analysis.absoluteChange, analysis.currency, formatMoney)}
                </p>
                <p className="num mt-1 text-xs font-medium text-[var(--aqua-deep)]">
                  {formatSignedPercent(analysis.percentageChange, formatNumber)}
                </p>
              </div>

              <div className="min-w-0 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
                <p className="text-xs text-[var(--muted)]">{t("basket.coverageLabel")}</p>
                <p className="num mt-1 text-xl font-semibold text-[var(--ink)]">
                  {analysis.coverage.expenditureCoveragePct === null
                    ? "0%"
                    : `${formatNumber(analysis.coverage.expenditureCoveragePct, {
                        maximumFractionDigits: 1,
                      })}%`}
                </p>
                <p className="num mt-1 text-[11px] text-[var(--muted)]">
                  {t("basket.coverageCounts", {
                    matched: formatNumber(analysis.coverage.matchedGroupCount),
                    selected: formatNumber(analysis.coverage.selectedGroupCount),
                  })}
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
                <p className="text-xs text-[var(--muted)]">{t("basket.priceContributionTotal")}</p>
                <p className="num mt-1 text-lg font-semibold text-[var(--ink)]">
                  {formatSignedMoney(analysis.totalPriceContribution, analysis.currency, formatMoney)}
                </p>
                <p className="num text-xs text-[var(--muted)]">
                  {formatSignedPercent(
                    (analysis.totalPriceContribution / analysis.baseTotal0) * 100,
                    formatNumber,
                    " pp",
                  )}
                </p>
              </div>
              <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
                <p className="text-xs text-[var(--muted)]">{t("basket.sizeContributionTotal")}</p>
                <p className="num mt-1 text-lg font-semibold text-[var(--aqua-deep)]">
                  {formatSignedMoney(analysis.totalSizeContribution, analysis.currency, formatMoney)}
                </p>
                <p className="num text-xs text-[var(--muted)]">
                  {formatSignedPercent(
                    (analysis.totalSizeContribution / analysis.baseTotal0) * 100,
                    formatNumber,
                    " pp",
                  )}
                </p>
              </div>
            </div>

            <div className="space-y-3">
              <h4 className="font-serif text-base font-semibold text-[var(--ink)]">
                {t("basket.rankedTitle")}
              </h4>
              <div className="space-y-3">
                {analysis.matchedItems.map((item) => {
                  const priceBarPct = Math.min(
                    100,
                    (Math.abs(item.priceContribution) / maxAbsContribution) * 100,
                  );
                  const sizeBarPct = Math.min(
                    100,
                    (Math.abs(item.sizeContribution) / maxAbsContribution) * 100,
                  );
                  return (
                    <article
                      key={item.groupKey}
                      className="space-y-2.5 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5"
                    >
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <div className="min-w-0">
                          <h5 className="break-words font-semibold text-[var(--ink)]">{item.name}</h5>
                          <p className="break-words text-xs text-[var(--muted)]">
                            {item.store} ({item.barcode}).{" "}
                            <span className="num">
                              {t("basket.dateRange", {
                                start: formatDate(item.date0),
                                end: formatDate(item.date1),
                              })}{" "}
                              ({t("basket.pairGapDays", { days: formatNumber(item.gapDays) })}).{" "}
                              {t("basket.refOffersLabel", {
                                offers: formatNumber(item.referenceOffers, { maximumFractionDigits: 2 }),
                                equiv: formatNumber(item.equivalentOffersNeeded * item.referenceOffers, {
                                  maximumFractionDigits: 3,
                                }),
                              })}{" "}
                              {t("basket.fixedQuantityNote", {
                                amount: formatNumber(item.totalNormalized0 * item.referenceOffers, {
                                  maximumFractionDigits: 2,
                                }),
                                unit: t(`shop.measure.${item.dimension}` as Parameters<typeof t>[0]),
                              })}
                            </span>
                          </p>
                        </div>
                        <div className="text-right">
                          <p className="num text-base font-semibold text-[var(--ink)]">
                            {formatSignedMoney(item.totalChange, item.currency, formatMoney)}
                          </p>
                          <p className="num text-xs text-[var(--muted)]">
                            {formatSignedPercent(item.contributionPctPoints, formatNumber, " pp")}
                          </p>
                        </div>
                      </div>

                      <div className="grid grid-cols-1 gap-2 text-xs sm:grid-cols-3">
                        <div className="rounded-lg border border-[var(--hairline)] bg-[var(--surface)] px-2.5 py-2">
                          <span className="text-[var(--muted)]">{t("priceBook.history.shelfPriceChange")}: </span>
                          <span className="num font-semibold text-[var(--ink)]">
                            {formatSignedPercent(item.shelfPriceChangePct, formatNumber)}
                          </span>
                        </div>
                        <div className="rounded-lg border border-[var(--hairline)] bg-[var(--surface)] px-2.5 py-2">
                          <span className="text-[var(--muted)]">{t("priceBook.history.quantityChange")}: </span>
                          <span className="num font-semibold text-[var(--ink)]">
                            {formatSignedPercent(item.quantityChangePct, formatNumber)}
                          </span>
                        </div>
                        <div className="rounded-lg border border-[var(--hairline)] bg-[var(--surface)] px-2.5 py-2">
                          <span className="text-[var(--muted)]">{t("priceBook.history.unitCostChange")}: </span>
                          <span className="num font-semibold text-[var(--aqua-deep)]">
                            {formatSignedPercent(item.unitCostChangePct, formatNumber)}
                          </span>
                        </div>
                      </div>

                      <div className="space-y-1.5 text-xs">
                        <div className="flex items-center gap-2">
                          <span className="w-28 shrink-0 text-[var(--muted)]">{t("basket.priceEffectShort")}</span>
                          <div className="h-2.5 min-w-0 flex-1 overflow-hidden rounded-full bg-[var(--surface)]">
                            <div
                              className="h-full rounded-full"
                              style={{
                                width: `${Math.max(2, priceBarPct)}%`,
                                backgroundColor:
                                  item.priceContribution < 0 ? "var(--aqua-deep)" : "var(--ink)",
                              }}
                            />
                          </div>
                          <span className="num w-24 shrink-0 text-right font-medium text-[var(--ink)]">
                            {formatSignedMoney(item.priceContribution, item.currency, formatMoney)}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="w-28 shrink-0 text-[var(--muted)]">{t("basket.sizeEffectShort")}</span>
                          <div className="h-2.5 min-w-0 flex-1 overflow-hidden rounded-full bg-[var(--surface)]">
                            <div
                              className="h-full rounded-full"
                              style={{
                                width: `${Math.max(2, sizeBarPct)}%`,
                                backgroundColor:
                                  item.sizeContribution > 0 ? "var(--alert)" : "var(--aqua-deep)",
                              }}
                            />
                          </div>
                          <span className="num w-24 shrink-0 text-right font-medium text-[var(--aqua-deep)]">
                            {formatSignedMoney(item.sizeContribution, item.currency, formatMoney)}
                          </span>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            </div>
          </div>
        )}

        {analysis.excludedItems.length > 0 && (
          <div className="space-y-2 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5">
            <p className="text-xs font-semibold text-[var(--ink)]">
              {t("basket.excludedTitle", { count: formatNumber(analysis.excludedItems.length) })}
            </p>
            <ul className="space-y-1.5 text-xs text-[var(--muted)]">
              {analysis.excludedItems.map((item) => (
                <li key={`${item.id}-${item.reason}`} className="break-words">
                  <span className="font-semibold text-[var(--ink)]">{item.name}</span>
                  {item.store ? ` (${item.store})` : ""}
                  {item.currency ? `, ${item.currency}` : ""}:{" "}
                  {t(`basket.excludeReason.${item.reason}` as Parameters<typeof t>[0])}
                  {item.dates.length > 0 && (
                    <span className="num"> [{item.dates.map((d) => formatDate(d)).join(", ")}]</span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <div className="space-y-3 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5 sm:p-4">
        <h4 className="font-serif text-base font-semibold text-[var(--ink)]">
          {t("basket.controlsHeading")}
        </h4>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div className="min-w-0">
            <label htmlFor="basket-currency" className="block text-sm">
              {t("basket.currencyLabel")}
            </label>
            {availableCurrencies.length > 0 ? (
              <select
                id="basket-currency"
                className={fieldClass}
                value={config.currency}
                onChange={(e) => {
                  const nextCurrency = e.target.value;
                  const matchingKeys = history.groups
                    .filter((g) => g.currency === nextCurrency)
                    .map((g) => g.key);
                  updateConfig((prev) => ({
                    ...prev,
                    currency: nextCurrency,
                    selectedGroupKeys: matchingKeys,
                  }));
                }}
              >
                {availableCurrencies.map((code) => (
                  <option key={code} value={code}>
                    {code}
                  </option>
                ))}
                {!availableCurrencies.includes(config.currency) && (
                  <option value={config.currency}>{config.currency}</option>
                )}
              </select>
            ) : (
              <input
                id="basket-currency"
                className={fieldClass}
                type="text"
                maxLength={3}
                value={config.currency}
                onChange={(e) =>
                  updateConfig((prev) => ({ ...prev, currency: e.target.value.toUpperCase() }))
                }
              />
            )}
          </div>

          <div className="min-w-0">
            <label htmlFor="basket-p0-start" className="block text-sm">
              {t("basket.p0StartLabel")}
            </label>
            <input
              id="basket-p0-start"
              className={`${fieldClass} num`}
              type="date"
              value={config.period0.start}
              onChange={(e) =>
                updateConfig((prev) => ({
                  ...prev,
                  period0: { ...prev.period0, start: e.target.value },
                }))
              }
            />
          </div>

          <div className="min-w-0">
            <label htmlFor="basket-p0-end" className="block text-sm">
              {t("basket.p0EndLabel")}
            </label>
            <input
              id="basket-p0-end"
              className={`${fieldClass} num`}
              type="date"
              value={config.period0.end}
              onChange={(e) =>
                updateConfig((prev) => ({
                  ...prev,
                  period0: { ...prev.period0, end: e.target.value },
                }))
              }
            />
          </div>

          <div className="min-w-0">
            <label htmlFor="basket-p1-start" className="block text-sm">
              {t("basket.p1StartLabel")}
            </label>
            <input
              id="basket-p1-start"
              className={`${fieldClass} num`}
              type="date"
              value={config.period1.start}
              onChange={(e) =>
                updateConfig((prev) => ({
                  ...prev,
                  period1: { ...prev.period1, start: e.target.value },
                }))
              }
            />
          </div>

          <div className="min-w-0">
            <label htmlFor="basket-p1-end" className="block text-sm">
              {t("basket.p1EndLabel")}
            </label>
            <input
              id="basket-p1-end"
              className={`${fieldClass} num`}
              type="date"
              value={config.period1.end}
              onChange={(e) =>
                updateConfig((prev) => ({
                  ...prev,
                  period1: { ...prev.period1, end: e.target.value },
                }))
              }
            />
          </div>

          <div className="min-w-0">
            <label htmlFor="basket-max-gap" className="block text-sm">
              {t("basket.maxGapLabel")}
            </label>
            <input
              id="basket-max-gap"
              className={`${fieldClass} num`}
              type="number"
              inputMode="numeric"
              min="1"
              step="1"
              placeholder={t("basket.maxGapPlaceholder")}
              value={config.maxGapDays === null ? "" : String(config.maxGapDays)}
              onChange={(e) => {
                const raw = e.target.value.trim();
                const parsed = raw === "" ? null : Number(raw);
                updateConfig((prev) => ({
                  ...prev,
                  maxGapDays:
                    parsed !== null && Number.isFinite(parsed) && parsed >= 1
                      ? Math.round(parsed)
                      : null,
                }));
              }}
            />
          </div>
        </div>

        {currencyGroups.length > 0 && (
          <div className="space-y-2.5 border-t border-[var(--hairline)] pt-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm font-semibold text-[var(--ink)]">{t("basket.itemsSelectHeading")}</p>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn-flat text-xs"
                  onClick={() =>
                    updateConfig((prev) => ({
                      ...prev,
                      selectedGroupKeys: currencyGroups.map((g) => g.key),
                    }))
                  }
                >
                  {t("basket.selectAllBtn")}
                </button>
                <button
                  type="button"
                  className="btn-flat text-xs"
                  onClick={() =>
                    updateConfig((prev) => ({
                      ...prev,
                      selectedGroupKeys: [],
                    }))
                  }
                >
                  {t("basket.clearSelectionBtn")}
                </button>
              </div>
            </div>

            <div className="grid gap-2.5 sm:grid-cols-2">
              {currencyGroups.map((group, idx) => {
                const isChecked = selectedSet.has(group.key);
                const weightVal = config.weights[group.key] ?? 1;
                return (
                  <div
                    key={group.key}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--hairline)] bg-[var(--surface)] p-3"
                  >
                    <label className="flex min-w-0 flex-1 items-start gap-2.5 text-sm cursor-pointer">
                      <input
                        type="checkbox"
                        className="mt-1 h-4 w-4 shrink-0 accent-[var(--aqua-deep)]"
                        checked={isChecked}
                        onChange={(e) => {
                          const checked = e.target.checked;
                          updateConfig((prev) => {
                            const nextSet = new Set(prev.selectedGroupKeys);
                            if (checked) nextSet.add(group.key);
                            else nextSet.delete(group.key);
                            return { ...prev, selectedGroupKeys: [...nextSet] };
                          });
                        }}
                      />
                      <span className="min-w-0">
                        <span className="block break-words font-semibold text-[var(--ink)]">
                          {group.name}
                        </span>
                        <span className="block break-words text-xs text-[var(--muted)]">
                          {group.store}, <span className="num">{group.barcode}</span> ({t(`shop.measure.${group.dimension}` as Parameters<typeof t>[0])})
                        </span>
                      </span>
                    </label>
                    <div className="w-28 shrink-0">
                      <label htmlFor={`basket-weight-${idx}`} className="block text-[11px] text-[var(--muted)]">
                        {t("basket.weightLabel")}
                      </label>
                      <input
                        id={`basket-weight-${idx}`}
                        className={`${fieldClass} num`}
                        type="number"
                        inputMode="decimal"
                        min="0.01"
                        step="any"
                        value={String(weightVal)}
                        onChange={(e) => {
                          const num = Number(e.target.value);
                          updateConfig((prev) => ({
                            ...prev,
                            weights: {
                              ...prev.weights,
                              [group.key]: Number.isFinite(num) && num > 0 ? num : 0,
                            },
                          }));
                        }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>

      <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5 text-xs leading-5 text-[var(--muted)] space-y-1.5">
        <p className="font-semibold text-[var(--ink)]">{t("basket.methodHeading")}</p>
        <p>{t("basket.methodBody")}</p>
        <p>{t("basket.packsNote")}</p>
      </div>
    </section>
  );
}
