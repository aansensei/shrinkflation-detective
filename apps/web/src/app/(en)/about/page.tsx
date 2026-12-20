import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import Link from "next/link";
import { AuthorDossier } from "@/components/AuthorDossier";
import { BuiltWith } from "@/components/BuiltWith";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { Icon } from "@/components/Icon";
import { MobileDisclosure } from "@/components/MobileDisclosure";

export const metadata: Metadata = {
  alternates: buildLocaleAlternates("/about", "en"),
  title: "About, Method and Disclaimer",
  description:
    "How Shrinkflation Detective measures unit price inflation, what is real versus fictional sample data, and licensing notes.",
};

export default function AboutPage() {
  return (
    <article className="mx-auto max-w-3xl space-y-10">
      <header className="border-b border-[var(--hairline)] pb-6">
        <p className="text-xs font-medium uppercase tracking-wider text-[var(--aqua-deep)]">
          Method and transparency
        </p>
        <h1 className="font-serif mt-2 text-3xl font-semibold leading-tight text-[var(--ink)] sm:text-4xl">
          How does Shrinkflation Detective work, and what is real vs. sample?
        </h1>
        <p className="mt-4 max-w-[68ch] text-base leading-7 text-[var(--muted)]">
          Grocery inflation often hides inside unchanged packaging. Instead of raising the shelf
          sticker alone, a product sheds ounces, milliliters, or sheet counts while the front
          label stays calm. This project examines unit prices alongside package sizes to make
          those changes visible.
        </p>
        <Link href="#author" className="btn-flat mt-4">Author</Link>
      </header>

      <section aria-labelledby="real-vs-sample" className="space-y-3">
        <h2 id="real-vs-sample" className="font-serif text-2xl font-medium text-[var(--ink)]">
          What is real vs. fictional sample data
        </h2>
        <div className="panel space-y-3 p-5 text-sm leading-6 text-[var(--ink)]">
          <p>
            <strong className="text-[var(--aqua-deep)]">Real observation, illustrated:</strong>{" "}
            The opening story on the home page documents the author&apos;s personal observation of
            crispy stir fried noodles in Ho Chi Minh City rising from{" "}
            <span className="num font-medium">55,000 VND</span> to{" "}
            <span className="num font-medium">70,000 VND</span> (
            <span className="num font-medium text-[var(--alert)]">+27%</span>), paired with
            noticeably thinner shrimp and squid. No percentage is stated for the missing seafood
            because nobody weighed it.
          </p>
          <p className="text-[var(--muted)]">
            <strong className="text-[var(--ink)]">Fictional sample catalog:</strong> Every
            packaged grocery product, brand name, retailer, weight history, forecast series, and
            attribution figure in the secondary lab (fictional Case Files and Annual Receipt) is
            deterministic fictional sample data generated for demonstration.
          </p>
        </div>
      </section>

      <section aria-labelledby="method" className="space-y-4">
        <h2 id="method" className="font-serif text-2xl font-medium text-[var(--ink)]">
          Unit economics and forecasting method
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="panel p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h3 className="text-base font-medium text-[var(--ink)]">
                Versioned package sizes (<GlossaryTerm term="SCD2" />)
              </h3>
              <span className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-xs text-[var(--muted)]">
                Built, not run on real data
              </span>
            </div>
            <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
              Schema and writer contracts store net weight and sheet count snapshots with{" "}
              <code className="num text-xs text-[var(--ink)]">valid_from</code> and{" "}
              <code className="num text-xs text-[var(--ink)]">valid_to</code> windows when dated
              package records exist. Real Open Prices series lack dated quantity evidence, so
              published real-price series do not divide historical prices by SCD2 package sizes.
            </p>
          </div>
          <div className="panel p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h3 className="text-base font-medium text-[var(--ink)]">
                Conformal quantile bounds (<GlossaryTerm term="CQR" />)
              </h3>
              <span className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-xs text-[var(--alert)]">
                Built, not run on real data (NO GO)
              </span>
            </div>
            <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
              Split conformal calibration is implemented to adjust LightGBM quantile forecasts (
              <GlossaryTerm term="P10" />, <GlossaryTerm term="P50" />,{" "}
              <GlossaryTerm term="P90" />) on a calibration set. Finite-sample marginal coverage
              depends on exchangeability and does not automatically apply to changing time series.
              Observed unit prices above <GlossaryTerm term="P90" /> could be flagged once a
              real-data model passes gates, but real-data forecasting is NO GO and no real-data
              model is fitted.
            </p>
          </div>
          <div className="panel p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h3 className="text-base font-medium text-[var(--ink)]">
                Additive feature attribution (<GlossaryTerm term="TreeSHAP" />)
              </h3>
              <span className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-xs text-[var(--alert)]">
                Built, not run on real data (NO GO)
              </span>
            </div>
            <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
              TreeSHAP is implemented to attribute a fitted tree model&apos;s predicted unit price
              relative to its baseline across feature groups so contributions sum to the prediction
              gap. Feature attribution describes model predictions only; it does not establish causal effects
              or prove what caused an observed price change. Because real-data forecasting is NO GO, no
              real-data attribution result exists.
            </p>
          </div>
          <div className="panel p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <h3 className="text-base font-medium text-[var(--ink)]">
                Category index (<GlossaryTerm term="SFI" />)
              </h3>
              <span className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-xs text-[var(--muted)]">
                Built, not run on real data
              </span>
            </div>
            <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
              The baseline Shrinkflation Index defines the share of paired price-and-weight
              snapshots showing a weight drop above 1 percent alongside a non-falling shelf price.
              It has been tested on offline fixtures only and has not been run on real retail data.
            </p>
          </div>
        </div>
      </section>

      <section aria-labelledby="sources" className="space-y-4">
        <h2 id="sources" className="font-serif text-2xl font-medium text-[var(--ink)]">
          Data sources and ODbL licensing notes
        </h2>
        <MobileDisclosure label="Open Prices, Open Food Facts, and FRED source notes" anchorIds={["sources"]}>
        <div className="panel divide-y divide-[var(--hairline)]">
          <div className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-[var(--ink)]">
                Open Prices (<GlossaryTerm term="ODbL" />)
              </h3>
              <span className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-xs text-[var(--aqua-deep)]">
                On Real prices
              </span>
            </div>
            <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
              Crowdsourced shelf tags and receipts under the Open Database License (ODbL). Shopping
              tools and Public Price History show a dated, limited snapshot of recorded
              observations. The fictional Case Files and Annual Receipt do not use it.
            </p>
          </div>
          <div className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-[var(--ink)]">
                Open Food Facts (<GlossaryTerm term="ODbL" />)
              </h3>
              <span className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-2 py-0.5 text-xs text-[var(--aqua-deep)]">
                On Real prices
              </span>
            </div>
            <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
              Product names and brands in the real price snapshot come from catalog metadata under
              ODbL. Package net weight is never filled in from it.
            </p>
          </div>
          <div className="p-5">
            <h3 className="text-sm font-semibold text-[var(--ink)]">
              FRED macro benchmarks
            </h3>
            <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
              Food at Home CPI (<code className="num text-xs text-[var(--ink)]">CUSR0000SAF11</code>
              ) and Finished Goods PPI (<code className="num text-xs text-[var(--ink)]">WPSFD49207</code>
              ) are macroeconomic reference series for the experimental forecasting bridge. Sample
              values are used only in offline demo fixtures; real-data forecasting remains gated
              (NO GO).
            </p>
          </div>
        </div>
        </MobileDisclosure>
      </section>

      <section id="roadmap" aria-labelledby="roadmap-heading" className="space-y-3 scroll-mt-24">
        <h2 id="roadmap-heading" className="font-serif text-2xl font-medium text-[var(--ink)]">
          What is not built yet
        </h2>
        <MobileDisclosure label="What is not built yet" anchorIds={["roadmap"]}>
        <ul className="panel list-disc space-y-2 p-5 pl-9 text-sm leading-6 text-[var(--muted)]">
          <li>
            Live retail database connection on{" "}
            <Link href="/history" className="text-[var(--aqua-deep)] underline underline-offset-4">
              Price History
            </Link>{" "}
            when deployed as a static preview without the FastAPI backend.
          </li>
          <li>
            Complete source-catalog search and longer product history beyond the top 5,000
            observations and 200 price series.
          </li>
          <li>
            Validated real-data quantile forecasts, calibration and feature attributions remain
            unready until data readiness and baseline evaluation gates pass.
          </li>
        </ul>
        </MobileDisclosure>
      </section>

      <MobileDisclosure label="Built with" anchorIds={["built-with", "built-with-heading"]}>
        <BuiltWith locale="en" />
      </MobileDisclosure>
      <AuthorDossier />

      <section id="disclaimer" aria-labelledby="disclaimer-heading" className="space-y-3 scroll-mt-24">
        <h2 id="disclaimer-heading" className="font-serif text-2xl font-medium text-[var(--ink)]">
          Disclaimer
        </h2>
        <div className="panel-tint border-[var(--hairline-strong)] p-5 text-sm leading-6 text-[var(--ink)]">
          <p>
            Shrinkflation Detective is an independent educational and research project. Products,
            brands, retailers and figures in the sample catalog are fictional. The clearly labeled
            opening story describes a real observation. Real-price and collection-history pages
            report saved observations and collection statistics. Nothing here is financial, legal or
            purchasing advice, or an allegation about any real company. Forecasts are illustrative
            and may be wrong. Check real prices and package labels yourself. Not affiliated with or
            endorsed by any retailer, manufacturer or data provider.
          </p>
        </div>
      </section>

      <nav aria-label="Continue exploring" className="flex flex-wrap items-center gap-3 pt-2">
        <Link href="/" className="btn-flat btn-accent">
          <Icon name="arrowLeft" size={16} />
          <span>Return to Story</span>
        </Link>
        <Link href="/method" className="btn-flat">
          <span>Read study method</span>
          <Icon name="arrowRight" size={16} />
        </Link>
      </nav>
    </article>
  );
}
