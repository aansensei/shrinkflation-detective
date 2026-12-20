"use client";

import Link from "next/link";
import { Icon } from "@/components/Icon";
import { MobileDisclosure } from "@/components/MobileDisclosure";
import { BarcodePairCheckChart } from "@/components/BarcodePairCheckChart";
import { SampleDesignChart } from "@/components/SampleDesignChart";
import { PrecisionNotice } from "@/components/PrecisionNotice";
import { StudyTrendLimit } from "@/components/StudyTrendLimit";
import { usePackageSizeStudy } from "@/hooks/usePackageSizeStudy";
import { useI18n } from "@/i18n/context";
import { formatStudyCategory, type PackageSizeStudy } from "@/lib/packageSizeStudy";

const BLS_URL =
  "https://www.bls.gov/opub/btn/volume-12/measuring-shrinkflation-and-its-impact-on-inflation.htm";

function MethodBody({ study }: { study: PackageSizeStudy }) {
  const { locale, t, href, formatNumber } = useI18n();
  const p = study.provenance;
  const candidates = study.unconfirmed_new_barcode_candidates;

  return (
    <article className="mx-auto max-w-4xl space-y-8">
      <header className="space-y-3 border-b border-[var(--hairline)] pb-6">
        <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
          {t("methodStudy.eyebrow")}
        </p>
        <h1 className="font-serif text-3xl font-semibold leading-tight text-[var(--ink)] sm:text-4xl">
          {t("methodStudy.title")}
        </h1>
        <p className="max-w-[70ch] text-sm leading-6 text-[var(--muted)] sm:text-base">
          {t("methodStudy.intro")}
        </p>
      </header>

      <section id="method-overview" aria-labelledby="method-overview-heading" className="scroll-mt-20 space-y-4">
        <div className="panel space-y-3 p-5">
          <h2 id="method-overview-heading" className="font-serif text-xl font-semibold text-[var(--ink)]">
            {t("methodStudy.provenanceTitle")}
          </h2>
          <p className="text-sm leading-6 text-[var(--muted)]">
            {t("methodStudy.provenanceBody", {
              filename: p.zip_filename,
              release: p.release_date,
              usRows: formatNumber(p.us_rows),
              barcodes: formatNumber(p.unique_barcodes),
              readable: formatNumber(p.readable_package_weight_rows),
              readablePct: formatNumber(p.readable_package_weight_share_pct, {
                maximumFractionDigits: 2,
              }),
              empty: formatNumber(p.empty_package_weight_rows),
              emptyPct: formatNumber(p.empty_package_weight_share_pct, {
                maximumFractionDigits: 2,
              }),
              unparseable: formatNumber(p.unparseable_package_weight_rows),
              unparseablePct: formatNumber(p.unparseable_package_weight_share_pct, {
                maximumFractionDigits: 3,
              }),
              pairs: formatNumber(p.updated_pairs_total),
              incompatible: formatNumber(p.incompatible_unit_pairs),
            })}
          </p>
        </div>

        <MobileDisclosure label={t("methodStudy.parserTitle")}>
        <div className="panel space-y-3 p-5">
          <h2 className="font-serif text-xl font-semibold text-[var(--ink)]">
            {t("methodStudy.parserTitle")}
          </h2>
          <p className="text-sm leading-6 text-[var(--muted)]">
            {t("methodStudy.parserBody", {
              reversions: formatNumber(p.reversions_removed_primary),
            })}
          </p>
          <p className="text-sm leading-6 text-[var(--muted)]">
            {t("methodStudy.revisionBody", {
              republished: formatNumber(p.republished_rows_collapsed),
              barcodes: formatNumber(p.barcodes_with_2plus_revisions),
            })}
          </p>
        </div>
        </MobileDisclosure>
      </section>

      <section id="method-sensitivities" aria-labelledby="method-sensitivities-heading" className="scroll-mt-20 space-y-3">
        <h2 id="method-sensitivities-heading" className="font-serif text-2xl font-semibold text-[var(--ink)]">
          {t("methodStudy.sensitivitiesTitle")}
        </h2>
        <p className="text-sm leading-6 text-[var(--muted)]">
          {t("methodStudy.sensitivitiesLead")}
        </p>
        <MobileDisclosure label={t("methodStudy.disclosure.sensitivitiesTable")}>
        <div className="panel p-4">
          <table className="block w-full text-left text-xs sm:table sm:text-sm">
            <thead className="sr-only sm:table-header-group">
              <tr className="border-b border-[var(--hairline-strong)] text-[var(--muted)]">
                <th className="py-2 pr-3">{t("methodStudy.sensColSpec")}</th>
                <th className="py-2 pr-3">{t("methodStudy.sensColEvents")}</th>
                <th className="py-2 pr-3">{t("methodStudy.sensColShare")}</th>
                <th className="py-2 pr-3">{t("methodStudy.sensColPeak")}</th>
                <th className="py-2">{t("methodStudy.sensColMedian")}</th>
              </tr>
            </thead>
            <tbody className="block divide-y divide-[var(--hairline)] sm:table-row-group">
              {study.sensitivities.map((row) => {
                const nameKey = `methodStudy.sensName.${row.name}` as Parameters<typeof t>[0];
                const label = t(nameKey);
                const ciStr =
                  row.ci_low !== null && row.ci_high !== null
                    ? t("methodStudy.ciRange", {
                        low: formatNumber(row.ci_low, { maximumFractionDigits: 2 }),
                        high: formatNumber(row.ci_high, { maximumFractionDigits: 2 }),
                      })
                    : "";
                const medRed =
                  row.median_reduction_pct !== null
                    ? `${formatNumber(row.median_reduction_pct, { maximumFractionDigits: 2 })}%`
                    : t("study.notAvailable");
                const medEnl =
                  row.median_enlargement_pct !== null
                    ? `${formatNumber(row.median_enlargement_pct, { maximumFractionDigits: 2 })}%`
                    : t("study.notAvailable");
                return (
                  <tr
                    key={row.name}
                    className="block space-y-1 py-3 first:pt-0 last:pb-0 sm:table-row sm:space-y-0 sm:border-b sm:border-[var(--hairline)] sm:py-0"
                  >
                    <td className="block pb-0.5 font-semibold text-[var(--ink)] sm:table-cell sm:py-2 sm:pr-3 sm:font-medium">
                      {label}
                    </td>
                    <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2 sm:pr-3">
                      <span className="text-xs text-[var(--muted)] sm:hidden">
                        {t("methodStudy.sensColEvents")}
                      </span>
                      <span className="num text-right sm:text-left">
                        {formatNumber(row.reductions)} / {formatNumber(row.enlargements)} (
                        {formatNumber(row.total_events)})
                      </span>
                    </td>
                    <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2 sm:pr-3">
                      <span className="text-xs text-[var(--muted)] sm:hidden">
                        {t("methodStudy.sensColShare")}
                      </span>
                      <span className="num text-right sm:text-left">
                        {formatNumber(row.reduction_share_pct, { maximumFractionDigits: 2 })}% {ciStr}
                      </span>
                    </td>
                    <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2 sm:pr-3">
                      <span className="text-xs text-[var(--muted)] sm:hidden">
                        {t("methodStudy.sensColPeak")}
                      </span>
                      <span className="num text-right sm:text-left">
                        {formatNumber(row.share_2022_2023_pct, { maximumFractionDigits: 2 })}%
                      </span>
                    </td>
                    <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2">
                      <span className="text-xs text-[var(--muted)] sm:hidden">
                        {t("methodStudy.sensColMedian")}
                      </span>
                      <span className="num text-right sm:text-left">
                        {medRed} / {medEnl}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        </MobileDisclosure>
      </section>

      <section id="method-limits" aria-labelledby="method-limits-heading" className="scroll-mt-20 space-y-4">
        <h2 id="method-limits-heading" className="font-serif text-2xl font-semibold text-[var(--ink)]">
          {t("methodStudy.limitsTitle")}
        </h2>
        <StudyTrendLimit study={study} />
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="panel p-4">
            <h3 className="text-sm font-semibold text-[var(--ink)]">
              {t("methodStudy.limit1Title")}
            </h3>
            <p className="mt-1.5 text-xs leading-5 text-[var(--muted)]">
              {t("methodStudy.limit1Body")}
            </p>
          </div>
          <div className="panel p-4">
            <h3 className="text-sm font-semibold text-[var(--ink)]">
              {t("methodStudy.limit2Title")}
            </h3>
            <p className="mt-1.5 text-xs leading-5 text-[var(--muted)]">
              {t("methodStudy.limit2Body")}
            </p>
          </div>
          <div className="panel p-4">
            <h3 className="text-sm font-semibold text-[var(--ink)]">
              {t("methodStudy.limit3Title")}
            </h3>
            <p className="mt-1.5 text-xs leading-5 text-[var(--muted)]">
              {t("methodStudy.limit3Body")}
            </p>
          </div>
          <div className="panel p-4">
            <h3 className="text-sm font-semibold text-[var(--ink)]">
              {t("methodStudy.limit4Title")}
            </h3>
            <p className="mt-1.5 text-xs leading-5 text-[var(--muted)]">
              <PrecisionNotice study={study} method />
            </p>
          </div>
        </div>

        <MobileDisclosure label={t("methodStudy.sample.title")}>
          <SampleDesignChart />
        </MobileDisclosure>

        <MobileDisclosure label={t("methodStudy.providerTitle")}>
        <div className="space-y-3">
        <h3 className="pt-2 text-sm font-semibold text-[var(--ink)]">
          {t("methodStudy.providerTitle")}
        </h3>
        <p className="text-sm leading-6 text-[var(--muted)]">
          {t("methodStudy.providerLead", {
            cross: formatNumber(p.cross_source_events),
          })}
        </p>
        <div className="panel p-4">
          <table className="block w-full text-left text-xs sm:table sm:text-sm">
            <thead className="sr-only sm:table-header-group">
              <tr className="border-b border-[var(--hairline-strong)] text-[var(--muted)]">
                <th className="py-2 pr-3">{t("methodStudy.providerColSource")}</th>
                <th className="py-2 pr-3">{t("methodStudy.providerColPeriod")}</th>
                <th className="py-2 pr-3">{t("study.chart.colPairs")}</th>
                <th className="py-2 pr-3">{t("methodStudy.sensColEvents")}</th>
                <th className="py-2 pr-3">{t("study.chart.colRate")}</th>
                <th className="py-2">{t("methodStudy.sensColShare")}</th>
              </tr>
            </thead>
            <tbody className="block divide-y divide-[var(--hairline)] sm:table-row-group">
              {study.by_source.map((row) => (
                <tr
                  key={`${row.source}-${row.label}`}
                  className="block space-y-1 py-3 first:pt-0 last:pb-0 sm:table-row sm:space-y-0 sm:border-b sm:border-[var(--hairline)] sm:py-0"
                >
                  <td className="block pb-0.5 font-semibold text-[var(--ink)] sm:table-cell sm:py-2 sm:pr-3 sm:font-medium">
                    {row.source === "LI" ? "Label Insight" : row.source}
                  </td>
                  <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2 sm:pr-3">
                    <span className="text-xs text-[var(--muted)] sm:hidden">
                      {t("methodStudy.providerColPeriod")}
                    </span>
                    <span className="num text-right sm:text-left">{row.label}</span>
                  </td>
                  <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2 sm:pr-3">
                    <span className="text-xs text-[var(--muted)] sm:hidden">
                      {t("study.chart.colPairs")}
                    </span>
                    <span className="num text-right sm:text-left">
                      {formatNumber(row.updated_pairs)}
                    </span>
                  </td>
                  <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2 sm:pr-3">
                    <span className="text-xs text-[var(--muted)] sm:hidden">
                      {t("methodStudy.sensColEvents")}
                    </span>
                    <span className="num text-right sm:text-left">
                      {formatNumber(row.reductions)} / {formatNumber(row.enlargements)}
                    </span>
                  </td>
                  <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2 sm:pr-3">
                    <span className="text-xs text-[var(--muted)] sm:hidden">
                      {t("study.chart.colRate")}
                    </span>
                    <span className="num text-right sm:text-left">
                      {formatNumber(row.reductions_per_1000_pairs, { maximumFractionDigits: 2 })}
                    </span>
                  </td>
                  <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2">
                    <span className="text-xs text-[var(--muted)] sm:hidden">
                      {t("methodStudy.sensColShare")}
                    </span>
                    <span className="num text-right sm:text-left">
                      {!row.is_suppressed &&
                      row.reduction_share_pct !== null &&
                      row.ci_low !== null &&
                      row.ci_high !== null
                        ? `${formatNumber(row.reduction_share_pct, { maximumFractionDigits: 2 })}% ${t(
                            "methodStudy.ciRange",
                            {
                              low: formatNumber(row.ci_low, { maximumFractionDigits: 2 }),
                              high: formatNumber(row.ci_high, { maximumFractionDigits: 2 }),
                            },
                          )}`
                        : t("study.chart.suppressedCell")}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </div>
        </MobileDisclosure>

        <div className="panel-tint space-y-2 p-4">
          <h3 className="text-sm font-semibold text-[var(--ink)]">
            {t("methodStudy.blsTitle")}
          </h3>
          <p className="text-sm leading-6 text-[var(--muted)]">{t("methodStudy.blsBody")}</p>
          <a
            href={BLS_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="btn-flat inline-flex text-xs"
          >
            <span>{t("methodStudy.blsLink")}</span>
            <Icon name="externalLink" size={14} />
          </a>
        </div>
      </section>

      <section id="barcode-experiment" aria-labelledby="barcode-experiment-heading" className="scroll-mt-20 space-y-4">
        <h2 id="barcode-experiment-heading" className="font-serif text-2xl font-semibold text-[var(--ink)]">
          {t("methodStudy.barcodeExperimentTitle")}
        </h2>
        <p className="text-sm leading-6 text-[var(--muted)]">
          {t("methodStudy.barcodeExperimentDiff")}
        </p>
        <BarcodePairCheckChart />
        {candidates && (
          <div className="panel space-y-3 p-4">
            <h3 className="text-sm font-semibold text-[var(--ink)]">
              {t("methodStudy.candidatesTitle")}
            </h3>
            <p className="text-xs leading-5 text-[var(--muted)] sm:text-sm">
              {t("methodStudy.candidatesBody", {
                products: formatNumber(candidates.scanned_products),
                blocks: formatNumber(candidates.scanned_brand_blocks),
                total: formatNumber(candidates.total_filtered_candidates),
              })}
            </p>
            <p className="text-xs text-[var(--muted)]">
              {candidates.target_categories.map((cat) => formatStudyCategory(cat, locale)).join(", ")}
            </p>
          </div>
        )}
      </section>

      <section id="method-built-not-run" aria-labelledby="method-built-heading" className="scroll-mt-20 space-y-3">
        <h2 id="method-built-heading" className="font-serif text-2xl font-semibold text-[var(--ink)]">
          {t("methodStudy.builtNotRunTitle")}
        </h2>
        <p className="text-sm leading-6 text-[var(--muted)]">
          {t("methodStudy.builtNotRunLead")}
        </p>
        <div className="panel p-4">
          <table className="block w-full text-left text-xs sm:table sm:text-sm">
            <thead className="sr-only sm:table-header-group">
              <tr className="border-b border-[var(--hairline-strong)] text-[var(--muted)]">
                <th className="py-2 pr-3">{t("methodStudy.builtColModule")}</th>
                <th className="py-2 pr-3">{t("methodStudy.builtColStatus")}</th>
                <th className="py-2">{t("methodStudy.builtColReason")}</th>
              </tr>
            </thead>
            <tbody className="block divide-y divide-[var(--hairline)] sm:table-row-group">
              <tr className="block space-y-1 py-3 first:pt-0 last:pb-0 sm:table-row sm:space-y-0 sm:border-b sm:border-[var(--hairline)] sm:py-0">
                <td className="block pb-0.5 font-semibold text-[var(--ink)] sm:table-cell sm:py-2 sm:pr-3 sm:font-medium">
                  {t("methodStudy.builtRow1Module")}
                </td>
                <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2 sm:pr-3">
                  <span className="text-xs text-[var(--muted)] sm:hidden">
                    {t("methodStudy.builtColStatus")}
                  </span>
                  <span className="text-[var(--muted)]">{t("methodStudy.builtRow1Status")}</span>
                </td>
                <td className="flex flex-col gap-0.5 py-0.5 sm:table-cell sm:py-2">
                  <span className="text-xs font-medium text-[var(--muted)] sm:hidden">
                    {t("methodStudy.builtColReason")}
                  </span>
                  <span className="text-[var(--muted)]">{t("methodStudy.builtRow1Reason")}</span>
                </td>
              </tr>
              <tr className="block space-y-1 py-3 first:pt-0 last:pb-0 sm:table-row sm:space-y-0 sm:border-b sm:border-[var(--hairline)] sm:py-0">
                <td className="block pb-0.5 font-semibold text-[var(--ink)] sm:table-cell sm:py-2 sm:pr-3 sm:font-medium">
                  {t("methodStudy.builtRow2Module")}
                </td>
                <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2 sm:pr-3">
                  <span className="text-xs text-[var(--muted)] sm:hidden">
                    {t("methodStudy.builtColStatus")}
                  </span>
                  <span className="text-[var(--muted)]">{t("methodStudy.builtRow2Status")}</span>
                </td>
                <td className="flex flex-col gap-0.5 py-0.5 sm:table-cell sm:py-2">
                  <span className="text-xs font-medium text-[var(--muted)] sm:hidden">
                    {t("methodStudy.builtColReason")}
                  </span>
                  <span className="text-[var(--muted)]">{t("methodStudy.builtRow2Reason")}</span>
                </td>
              </tr>
              <tr className="block space-y-1 py-3 first:pt-0 last:pb-0 sm:table-row sm:space-y-0 sm:py-0">
                <td className="block pb-0.5 font-semibold text-[var(--ink)] sm:table-cell sm:py-2 sm:pr-3 sm:font-medium">
                  {t("methodStudy.builtRow3Module")}
                </td>
                <td className="flex items-baseline justify-between gap-3 py-0.5 sm:table-cell sm:py-2 sm:pr-3">
                  <span className="text-xs text-[var(--muted)] sm:hidden">
                    {t("methodStudy.builtColStatus")}
                  </span>
                  <span className="text-[var(--muted)]">{t("methodStudy.builtRow3Status")}</span>
                </td>
                <td className="flex flex-col gap-0.5 py-0.5 sm:table-cell sm:py-2">
                  <span className="text-xs font-medium text-[var(--muted)] sm:hidden">
                    {t("methodStudy.builtColReason")}
                  </span>
                  <span className="text-[var(--muted)]">{t("methodStudy.builtRow3Reason")}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <p className="text-sm text-[var(--muted)]">
          {t("methodStudy.labPrompt")}{" "}
          <Link href={href("/lab")} className="font-medium text-[var(--aqua-deep)] underline underline-offset-4">
            {t("methodStudy.labLink")}
          </Link>
        </p>
      </section>
    </article>
  );
}

export function MethodStudyView() {
  const { t } = useI18n();
  const state = usePackageSizeStudy();

  if (state.status !== "ready") {
    return (
      <div className="mx-auto max-w-4xl space-y-8">
        <header className="space-y-3 border-b border-[var(--hairline)] pb-6">
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--aqua-deep)]">
            {t("methodStudy.eyebrow")}
          </p>
          <h1 className="font-serif text-3xl font-semibold leading-tight text-[var(--ink)] sm:text-4xl">
            {t("methodStudy.title")}
          </h1>
          <p className="max-w-[70ch] text-sm leading-6 text-[var(--muted)] sm:text-base">
            {t("methodStudy.intro")}
          </p>
        </header>
        <div role="status" className="panel min-h-[70vh] space-y-2 p-5">
          <p className="font-semibold">
            {t(state.status === "loading" ? "study.loading" : "study.unavailableTitle")}
          </p>
          {state.status === "unavailable" && (
            <div><p className="text-sm text-[var(--muted)]">{t("study.unavailableBody")}</p>
              <button className="btn-flat mt-3" type="button" onClick={() => window.location.reload()}>{t("data.retry")}</button></div>
          )}
        </div>
      </div>
    );
  }

  return <MethodBody study={state.data} />;
}
