"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/i18n/context";
import { loadBarcodePairCheck, PAIR_METHODS, type AgreementRow, type BarcodePairCheck } from "@/lib/barcodePairCheck";

const CODE_URL = "https://github.com/aansensei/shrinkflation-detective/blob/main/docs/MATRIX_METHODS.md";

export function BarcodePairCheckChart() {
  const { t, formatNumber } = useI18n();
  const [check, setCheck] = useState<BarcodePairCheck | null>(null);
  const [showTable, setShowTable] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    loadBarcodePairCheck(controller.signal).then(data => {
      if (!controller.signal.aborted) setCheck(data);
    }).catch(() => { /* The experimental section stays hidden when its file is unavailable. */ });
    return () => controller.abort();
  }, []);
  if (!check) return null;
  const pct = (value: number) => `${formatNumber(value, { maximumFractionDigits: 2 })}%`;
  const cutoffs = check.methods.jaccard.map(entry => entry.k);
  const headline = PAIR_METHODS.map(method => check.methods[method][0].identical_pct);
  const bar = (key: string, label: string, entry: AgreementRow) => {
    const text = `${pct(entry.identical_pct)} / ${pct(entry.near_pct)}`;
    return <div key={key} className="grid min-w-0 grid-cols-[minmax(0,1fr)_auto] gap-x-2" data-pair-bar={key}>
      <span className="text-xs">{label}</span>
      <span className="num text-xs font-semibold">{text}</span>
      <svg width="100%" height="10" className="col-span-2 block" role="img" aria-label={`${label}: ${text}`}>
        <title>{`${label}: ${text}`}</title>
        <rect width="100%" height="10" fill="var(--surface-2)" />
        <rect width={`${entry.near_pct}%`} height="10" fill="var(--aqua-deep)" opacity="0.4" data-segment="near" />
        <rect width={`${entry.identical_pct}%`} height="10" fill="var(--aqua-deep)" data-segment="identical" />
      </svg>
    </div>;
  };
  return <section className="panel min-w-0 space-y-3 p-3 sm:p-5" data-statistical-chart="barcode-pair-check" aria-labelledby="pair-check-heading">
    <header className="flex flex-wrap items-start justify-between gap-2">
      <h3 id="pair-check-heading" className="font-serif text-lg font-semibold">{t("methodStudy.pairCheck.title")}</h3>
      <button type="button" className="btn-flat text-xs" aria-expanded={showTable} onClick={() => setShowTable(!showTable)}>
        {t(showTable ? "study.forest.showChart" : "study.forest.showTable")}
      </button>
    </header>
    <p className="text-xs leading-5 text-[var(--muted)]">{t("methodStudy.pairCheck.intro", { eligible: formatNumber(check.eligible_pairs) })}</p>
    <p className="text-sm leading-6">{t("methodStudy.pairCheck.finding", {
      low: pct(Math.min(...headline)), high: pct(Math.max(...headline)),
      k: formatNumber(cutoffs[0]), base: pct(check.baseline.identical_pct),
    })}</p>
    {check.labelled && <p className="text-sm leading-6" data-pair-review="true">{t("methodStudy.pairCheck.labelled", {
      total: formatNumber(check.human_labelled_pairs), k: formatNumber(check.labelled.top_k),
      jaccard: formatNumber(check.labelled.methods.jaccard.same),
      tfidf: formatNumber(check.labelled.methods.tfidf_cosine.same),
      svd: formatNumber(check.labelled.methods.svd_cosine.same),
      random: formatNumber(check.labelled.random_pairs),
      randomSame: formatNumber(check.labelled.random_same),
      randomUnsure: formatNumber(check.labelled.random_unsure),
    })}</p>}
    {showTable ? <table className="w-full table-fixed text-left text-xs" data-chart-table="true">
      <caption className="sr-only">{t("methodStudy.pairCheck.title")}</caption>
      <thead><tr className="border-b border-[var(--hairline-strong)]">
        <th className="w-[34%] p-1">{t("methodStudy.pairCheck.method")}</th>
        {(["cutoff", "identical", "near", "owners"] as const).map(column =>
          <th key={column} className="break-words p-1">{t(`methodStudy.pairCheck.${column}`)}</th>)}
      </tr></thead>
      <tbody>{PAIR_METHODS.flatMap(method => check.methods[method].map(entry =>
        <tr key={`${method}-${entry.k}`} className="border-b border-[var(--hairline)]">
          <th scope="row" className="break-words p-1 font-medium">{t(`methodStudy.pairCheck.${method}`)}</th>
          <td className="num p-1">{formatNumber(entry.k)}</td>
          <td className="num p-1">{pct(entry.identical_pct)}</td>
          <td className="num p-1">{pct(entry.near_pct)}</td>
          <td className="num p-1">{formatNumber(entry.owners)}</td>
        </tr>))}</tbody>
    </table> : <div className="min-w-0 space-y-3" data-chart-content="true">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[var(--muted)]">
        {(["identical", "near"] as const).map(key => <li key={key} className="flex items-center gap-1.5">
          <span aria-hidden="true" className="inline-block h-2.5 w-2.5 bg-[var(--aqua-deep)]" style={{ opacity: key === "near" ? 0.4 : 1 }} />
          {t(`methodStudy.pairCheck.legend.${key}`)}
        </li>)}
      </ul>
      <div className="border-b border-[var(--hairline-strong)] pb-2">
        {bar("all", t("methodStudy.pairCheck.all", { count: formatNumber(check.baseline.k) }), check.baseline)}
      </div>
      <div className="grid gap-x-5 gap-y-3 sm:grid-cols-2">
        {cutoffs.map((k, index) => <div key={k} className="min-w-0 space-y-1.5" data-pair-cutoff={k}>
          <h4 className="text-xs font-semibold">{t("methodStudy.pairCheck.top", { k: formatNumber(k) })}</h4>
          {PAIR_METHODS.map(method => bar(`${method}-${k}`, t(`methodStudy.pairCheck.${method}`), check.methods[method][index]))}
        </div>)}
      </div>
    </div>}
    <p className="text-xs leading-5 text-[var(--muted)]">{t("methodStudy.pairCheck.implementation", {
      diff: check.implementation_check.tfidf_max_abs_diff.toExponential(1),
      shared: formatNumber(check.implementation_check.svd_top100_shared),
    })}</p>
    <p className="text-xs leading-5 text-[var(--muted)]">{t("methodStudy.pairCheck.note")}</p>
    <a href={CODE_URL} target="_blank" rel="noopener noreferrer" className="btn-flat inline-flex text-xs">
      {t("methodStudy.pairCheck.code")}
    </a>
  </section>;
}
