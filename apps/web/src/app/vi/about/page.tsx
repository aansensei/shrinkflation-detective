import type { Metadata } from "next";
import Link from "next/link";
import { AuthorDossier } from "@/components/AuthorDossier";
import { BuiltWith } from "@/components/BuiltWith";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { MobileDisclosure } from "@/components/MobileDisclosure";
import { buildLocaleAlternates } from "@/i18n/routes";
import { t, tRich } from "@/i18n";

export const metadata: Metadata = {
  title: "Giới thiệu và phương pháp",
  description: "Tìm hiểu phương pháp, dữ liệu mẫu, tác giả và các lưu ý của Shrinkflation Detective.",
  alternates: buildLocaleAlternates("/about", "vi"),
};

export default function VietnameseAbout() {
  const tr = (key: Parameters<typeof t>[1]) => t("vi", key);
  return <article className="mx-auto max-w-3xl space-y-10">
    <header className="border-b border-[var(--hairline)] pb-6">
      <p className="text-xs font-medium uppercase tracking-wider text-[var(--aqua-deep)]">{tr("about.kicker")}</p>
      <h1 className="font-serif mt-2 text-3xl font-semibold leading-tight sm:text-4xl">{tr("about.heading")}</h1>
      <p className="mt-4 max-w-[68ch] text-base leading-7 text-[var(--muted)]">{tr("about.lead")}</p>
      <Link href="#author" className="btn-flat mt-4">{tr("about.author.heading")}</Link>
    </header>
    <section className="space-y-3" aria-labelledby="real-vs-sample">
      <h2 id="real-vs-sample" className="font-serif text-2xl font-medium">{tr("about.realVsSample.heading")}</h2>
      <div className="panel space-y-3 p-5 text-sm leading-6">
        <p>{t("vi", "about.realVsSample.real", { startPrice: "55.000 VND", endPrice: "70.000 VND", pct: "+27%" })}</p>
        <p className="text-[var(--muted)]">{tr("about.realVsSample.sample")}</p>
      </div>
    </section>
    <section className="space-y-4" aria-labelledby="method">
      <h2 id="method" className="font-serif text-2xl font-medium">{tr("about.method.heading")}</h2>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="panel p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <h3 className="text-base font-medium text-[var(--ink)]">{tRich("vi", "about.method.scd2.title", {term: <GlossaryTerm term="SCD2" />})}</h3>
            <span className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-xs text-[var(--muted)]">{tr("about.method.status.builtNotRun")}</span>
          </div>
          <p className="mt-2 text-sm leading-6 text-[var(--muted)]">{t("vi", "about.method.scd2.body", {validFrom: "valid_from", validTo: "valid_to"})}</p>
        </div>
        <div className="panel p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <h3 className="text-base font-medium text-[var(--ink)]">{tRich("vi", "about.method.cqr.title", {term: <GlossaryTerm term="CQR" />})}</h3>
            <span className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-xs text-[var(--alert)]">{tr("about.method.status.noGo")}</span>
          </div>
          <p className="mt-2 text-sm leading-6 text-[var(--muted)]">{t("vi", "about.method.cqr.body", {p10:"P10",p50:"P50",p90:"P90",p90End:"P90"})}</p>
        </div>
        <div className="panel p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <h3 className="text-base font-medium text-[var(--ink)]">{tRich("vi", "about.method.treeshap.title", {term: <GlossaryTerm term="TreeSHAP" />})}</h3>
            <span className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-xs text-[var(--alert)]">{tr("about.method.status.noGo")}</span>
          </div>
          <p className="mt-2 text-sm leading-6 text-[var(--muted)]">{tr("about.method.treeshap.body")}</p>
        </div>
        <div className="panel p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <h3 className="text-base font-medium text-[var(--ink)]">{tRich("vi", "about.method.sfi.title", {term: <GlossaryTerm term="SFI" />})}</h3>
            <span className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-xs text-[var(--muted)]">{tr("about.method.status.builtNotRun")}</span>
          </div>
          <p className="mt-2 text-sm leading-6 text-[var(--muted)]">{tr("about.method.sfi.body")}</p>
        </div>
      </div>
    </section>
    <section aria-labelledby="sources" className="space-y-4">
      <h2 id="sources" className="font-serif text-2xl font-medium">{tr("about.sources.heading")}</h2>
      <MobileDisclosure label={tr("about.sources.disclosureLabel")} anchorIds={["sources"]}>
      <div className="panel divide-y divide-[var(--hairline)]">
        <div className="p-5"><h3>Open Prices (<GlossaryTerm term="ODbL" />)</h3><p className="mt-2 text-sm text-[var(--muted)]">{tr("about.sources.openPrices.body")}</p></div>
        <div className="p-5"><h3>Open Food Facts (<GlossaryTerm term="ODbL" />)</h3><p className="mt-2 text-sm text-[var(--muted)]">{tr("about.sources.openFoodFacts.body")}</p></div>
        <div className="p-5"><h3>{tr("about.sources.fred.title")}</h3><p className="mt-2 text-sm text-[var(--muted)]">{t("vi","about.sources.fred.body",{cpiCode:"CUSR0000SAF11",ppiCode:"WPSFD49207"})}</p></div>
      </div>
      </MobileDisclosure>
    </section>
    <section id="roadmap" className="space-y-3">
      <h2 className="font-serif text-2xl font-medium">{tr("about.roadmap.heading")}</h2>
      <MobileDisclosure label={tr("about.roadmap.heading")} anchorIds={["roadmap"]}>
      <ul className="panel list-disc space-y-2 p-5 pl-9 text-sm text-[var(--muted)]">
        <li>{tRich("vi", "about.roadmap.item1", {link:<Link className="underline" href="/vi/history">{tr("about.roadmap.item1Link")}</Link>})}</li>
        <li>{tr("about.roadmap.item2")}</li><li>{tr("about.roadmap.item3")}</li>
      </ul>
      </MobileDisclosure>
    </section>
    <MobileDisclosure label="Công nghệ sử dụng" anchorIds={["built-with", "built-with-heading"]}>
      <BuiltWith locale="vi" />
    </MobileDisclosure>
    <AuthorDossier />
    <section id="disclaimer" className="space-y-3">
      <h2 className="font-serif text-2xl font-medium">{tr("about.disclaimer.heading")}</h2>
      <p className="panel-tint p-5 text-sm leading-6">{tr("disclaimer.verbatim")}</p>
    </section>
    <nav aria-label="Xem tiếp" className="flex flex-wrap gap-3">
      <Link href="/vi" className="btn-flat btn-accent">{tr("about.ctaStory")}</Link>
      <Link href="/vi/method" className="btn-flat">{tr("nav.method")}</Link>
    </nav>
  </article>;
}
