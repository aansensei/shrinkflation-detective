"use client";

import { BrowniePackLoupe } from "@/components/lens/BrowniePackLoupe";
import { MobileDisclosure } from "@/components/MobileDisclosure";
import data from "@/data/dominicks.v1.json";
import { useI18n } from "@/i18n/context";
import { formatUsd } from "@/i18n/format";

const SOURCE_URL = "https://www.chicagobooth.edu/research/kilts/research-data/dominicks";
const METHOD_URL = "https://github.com/aansensei/shrinkflation-detective/blob/main/docs/DOMINICKS.md";

export function PriceHistoryStudy() {
  const { t, locale, formatNumber, formatDate } = useI18n();
  const points = data.points as [string, number][];
  const times = points.map(([day]) => Date.parse(day));
  const [first, last] = [times[0], times[times.length - 1]];
  const top = Math.max(...points.map(([, value]) => value)) * 1.2;
  const line = (lighter: boolean) => points
    .map(([day, value], index) => (day >= data.switchDate) === lighter
      ? `${((times[index] - first) / (last - first)) * 100},${100 - (value / top) * 100}` : null)
    .filter(Boolean).join(" ");
  const month = (day: string) =>
    formatDate(day, { month: "short", year: "numeric", timeZone: "UTC" });
  const price = formatUsd(data.newPrice, locale);
  const percent = (value: number) => formatNumber(value, { maximumFractionDigits: 1 });
  const unit = (value: number) => formatNumber(value, { maximumFractionDigits: 3 });
  const scores = [
    ["lightgbm", data.brier.lightgbm],
    ["discountRule", data.brier.discountRule],
    ["ownHistory", data.brier.ownHistory],
    ["sameRate", data.brier.sameRate],
  ] as const;
  const worst = Math.max(...scores.map(([, value]) => value));
  const switchAt = ((Date.parse(data.switchDate) - first) / (last - first)) * 100;
  return <section id="price-history" className="space-y-3 border-t border-[var(--hairline)] pt-6 lg:space-y-6 lg:pt-8">
    <header className="space-y-3">
      <p className="text-xs font-semibold uppercase tracking-widest text-[var(--aqua-deep)]">{t("priceStudy.eyebrow")}</p>
      <h2 className="text-balance font-serif text-2xl font-semibold leading-tight sm:text-4xl">{t("priceStudy.title")}</h2>
    </header>

    <MobileDisclosure label={t("priceStudy.disclosure")} anchorIds={["price-history"]}>
    <div className="space-y-8">
    <p className="max-w-[68ch] text-sm leading-6">{t("priceStudy.intro")}</p>
    <figure className="space-y-4">
      <figcaption className="max-w-[68ch] text-pretty font-serif text-xl leading-snug">{t("priceStudy.example", {
        name: data.name, oldOz: formatNumber(data.oldOunces), newOz: formatNumber(data.newOunces),
        price, pct: percent(data.unitPriceChangePct),
      })}</figcaption>
      <div className="grid gap-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <div className="space-y-3">
          <BrowniePackLoupe pack={data} />
          <p className="text-center font-serif text-2xl font-semibold text-[var(--alert)]">
            {t("priceStudy.more", { pct: percent(data.unitPriceChangePct) })}
          </p>
        </div>

        <div className="flex min-w-0 flex-col justify-end gap-2">
          <div className="flex gap-2">
            <div className="num flex h-56 flex-col justify-between text-right text-xs text-[var(--muted)]" aria-hidden="true">
              <span>{formatNumber(top, { maximumFractionDigits: 2 })}</span>
              <span>{formatNumber(top / 2, { maximumFractionDigits: 2 })}</span><span>0</span>
            </div>
            <div className="relative h-56 min-w-0 flex-1">
              <svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img"
                aria-label={t("priceStudy.chartLabel", { name: data.name })}
                className="absolute inset-0 h-full w-full overflow-visible">
                {[0, 50, 100].map((y) => <path key={y} d={`M0 ${y}H100`} stroke="var(--hairline-strong)" vectorEffect="non-scaling-stroke" />)}
                <path d={`M${switchAt} 0V100`} stroke="var(--alert)" strokeDasharray="4 4" vectorEffect="non-scaling-stroke" />
                {[false, true].map((lighter) => {
                  const color = lighter ? "var(--alert)" : "var(--aqua-deep)";
                  const run = line(lighter).split(" ");
                  const [from, to] = [run[0].split(",")[0], run[run.length - 1].split(",")[0]];
                  return <g key={String(lighter)}>
                    <polygon points={`${from},100 ${run.join(" ")} ${to},100`} fill={color} opacity="0.12" />
                    <polyline points={run.join(" ")} fill="none" stroke={color} strokeWidth="3" vectorEffect="non-scaling-stroke" />
                  </g>;
                })}
              </svg>
              <span className="num absolute top-1 -translate-x-1/2 bg-[var(--surface)] px-1 text-xs text-[var(--alert)]"
                style={{ left: `${switchAt}%` }} aria-hidden="true">{month(data.switchDate)}</span>
              <span className="num absolute bottom-2 left-2 text-xs font-semibold text-[var(--aqua-deep)]">{formatNumber(data.oldOunces)} oz</span>
              <span className="num absolute bottom-2 right-2 text-xs font-semibold text-[var(--alert)]">{formatNumber(data.newOunces)} oz</span>
            </div>
          </div>
          <div className="num flex justify-between text-xs text-[var(--muted)]" aria-hidden="true">
            <span>{month(points[0][0])}</span><span>{month(points[points.length - 1][0])}</span>
          </div>
          <p className="text-xs leading-5 text-[var(--muted)]">{t("priceStudy.axis")}</p>
        </div>
      </div>
    </figure>

    <p className="max-w-[68ch] text-sm leading-6">{t("priceStudy.pairs", {
      found: formatNumber(data.found), up: formatNumber(data.unitPriceUp),
    })}</p>

    <div className="grid gap-6 border-t border-[var(--hairline)] pt-7 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-8">
      <div className="space-y-3">
        <h3 className="text-balance font-serif text-xl font-semibold">{t("priceStudy.forecastTitle")}</h3>
        <p className="max-w-[60ch] text-sm leading-6">{t("priceStudy.forecastBody", {
          rows: formatNumber(data.testRows), from: String(data.testFrom), to: String(data.testTo),
          rate: percent(data.testChangePct),
        })}</p>
        <p className="max-w-[60ch] text-sm font-semibold leading-6">{t("priceStudy.skill", {
          skill: percent(data.skillPct), low: percent(data.skillLowPct), high: percent(data.skillHighPct),
        })}</p>
      </div>
      <table className="w-full self-start text-left text-sm">
        <caption className="sr-only">{t("priceStudy.forecastTitle")}</caption>
        <thead><tr className="border-b border-[var(--hairline-strong)] text-xs text-[var(--muted)]">
          <th className="p-1 font-medium">{t("priceStudy.method")}</th>
          <th className="p-1 text-right font-medium">{t("priceStudy.brier")}</th>
        </tr></thead>
        <tbody>{scores.map(([name, value]) => <tr key={name} className="border-b border-[var(--hairline)]">
          <th scope="row" className="px-1 py-2 font-medium">
            {t(`priceStudy.${name}`)}
            <span aria-hidden="true" className="mt-1.5 block h-2"
              style={{ width: `${(value / worst) * 100}%`, background: name === "lightgbm" ? "var(--aqua-deep)" : "var(--hairline-strong)" }} />
          </th>
          <td className={`num px-1 py-2 text-right align-top ${name === "lightgbm" ? "font-semibold text-[var(--aqua-deep)]" : ""}`}>{unit(value)}</td>
        </tr>)}</tbody>
      </table>
    </div>

    <footer className="space-y-1 text-xs leading-5 text-[var(--muted)]">
      <p>{t("priceStudy.limit")}</p>
      <p>
        {t("priceStudy.source")}{" "}
        <a className="underline hover:text-[var(--aqua-deep)]" href={SOURCE_URL} target="_blank" rel="noreferrer">{t("priceStudy.sourceLink")}</a>
        {" · "}
        <a className="underline hover:text-[var(--aqua-deep)]" href={METHOD_URL} target="_blank" rel="noreferrer">{t("priceStudy.methodLink")}</a>
      </p>
    </footer>
    </div>
    </MobileDisclosure>
  </section>;
}
