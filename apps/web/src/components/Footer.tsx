import Link from "next/link";
import { Icon, type IconName } from "@/components/Icon";
import { withBasePath } from "@/lib/basePath";

const REPO_URL = "https://github.com/aansensei/shrinkflation-detective";

const EXPLORE_LINKS = [
  { href: "/", label: "Story" },
  { href: "/#shelf", label: "Lens Shelf" },
  { href: "/wall", label: "Wall of Shame" },
  { href: "/products/sku-nv-001", label: "Case Files" },
  { href: "/play", label: "Spot the Shrink" },
  { href: "/play#receipt", label: "Annual Receipt" },
  { href: "/macro-health", label: "Macro & MLOps" },
  { href: "/history", label: "Price History" },
  { href: "/about", label: "About" },
] as const;

const DATA_SOURCES = [
  {
    name: "Open Prices",
    href: "https://prices.openfoodfacts.org/",
    role: "ODbL crowdsourced shelf prices (none shown in preview)",
  },
  {
    name: "Open Food Facts",
    href: "https://world.openfoodfacts.org/",
    role: "ODbL package net weight metadata",
  },
  {
    name: "FRED",
    href: "https://fred.stlouisfed.org/",
    role: "US Food CPI & PPI benchmark on Macro Health",
  },
] as const;

const PROFILE_LINKS: Array<{ label: string; href: string; icon: IconName }> = [
  { label: "GitHub", href: "https://github.com/aansensei", icon: "code" },
  { label: "LinkedIn", href: "https://www.linkedin.com/in/cao-thien-an-nguyen", icon: "briefcase" },
  { label: "Portfolio", href: "https://aansensei.dev", icon: "globe" },
];

export function Footer() {
  return (
    <footer className="mt-16 border-t border-[var(--hairline)] bg-[var(--surface)] text-sm text-[var(--muted)]">
      <div className="mx-auto max-w-7xl px-4 py-12">
        <div className="grid grid-cols-2 gap-x-6 gap-y-8 sm:grid-cols-3 lg:grid-cols-[minmax(0,1.5fr)_repeat(3,minmax(0,1fr))] lg:gap-10">
          <div className="col-span-2 sm:col-span-3 lg:col-span-1">
            <Link
              href="/"
              className="inline-flex items-center focus-visible:outline-2 focus-visible:outline-[var(--aqua-deep)]"
              aria-label="Shrinkflation Detective home"
            >
              <img
                src={withBasePath("/brand/lockup-horizontal-light.svg")}
                alt="Shrinkflation Detective"
                width={168}
                height={44}
                className="brand-logo-light h-11 w-auto object-contain"
              />
              <img
                src={withBasePath("/brand/lockup-horizontal-dark.svg")}
                alt="Shrinkflation Detective"
                width={168}
                height={44}
                className="brand-logo-dark h-11 w-auto object-contain"
              />
            </Link>
            <p className="mt-3 max-w-[34ch] text-sm leading-6 text-[var(--muted)]">
              Calibrated unit price forensics for everyday groceries.
            </p>
            <p className="mt-4 inline-flex items-center gap-2 rounded-full border border-[var(--hairline)] bg-[var(--bg)] px-3 py-1 text-xs text-[var(--ink)]">
              <span
                className="h-2 w-2 rounded-full bg-[var(--aqua-deep)]"
                aria-hidden="true"
              />
              <span>Preview: fictional seed + opening story</span>
            </p>
            <div className="mt-4 flex items-center gap-2">
              {PROFILE_LINKS.map((item) => (
                <a
                  key={item.label}
                  href={item.href}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={`${item.label} (opens in a new tab)`}
                  title={item.label}
                  className="inline-flex h-11 w-11 items-center justify-center rounded-[4px] border border-[var(--hairline)] bg-[var(--bg)] text-[var(--muted)] transition-colors hover:border-[var(--aqua-deep)] hover:text-[var(--aqua-deep)]"
                >
                  <Icon name={item.icon} size={18} />
                </a>
              ))}
            </div>
          </div>

          <nav aria-label="Footer explore" className="min-w-0">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink)]">
              Explore
            </h2>
            <ul className="mt-3 space-y-1">
              {EXPLORE_LINKS.map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    className="inline-flex min-h-[44px] items-center text-sm text-[var(--ink)] underline-offset-4 hover:text-[var(--aqua-deep)] hover:underline"
                  >
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>

          <div className="col-span-1 grid content-start gap-8 sm:contents">
              <div className="min-w-0">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink)]">
                  Data
                </h2>
                <ul className="mt-3 space-y-3">
                  {DATA_SOURCES.map((source) => (
                    <li key={source.name}>
                      <a
                        href={source.href}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex min-h-[44px] items-center gap-1 text-sm font-medium text-[var(--ink)] underline-offset-4 hover:text-[var(--aqua-deep)] hover:underline"
                      >
                        <span>{source.name}</span>
                        <Icon name="externalLink" size={14} className="text-[var(--muted)]" />
                      </a>
                      <span className="mt-0.5 block text-xs leading-4 text-[var(--muted)]">
                        {source.role}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="min-w-0">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink)]">
                  Project
                </h2>
                <ul className="mt-3 space-y-1">
                  <li>
                    <a
                      href={REPO_URL}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-[44px] items-center gap-1 text-sm text-[var(--ink)] underline-offset-4 hover:text-[var(--aqua-deep)] hover:underline"
                    >
                      <span>Source code</span>
                      <Icon name="externalLink" size={14} className="text-[var(--muted)]" />
                    </a>
                  </li>
                  <li>
                    <Link
                      href="/about"
                      className="inline-flex min-h-[44px] items-center text-sm text-[var(--ink)] underline-offset-4 hover:text-[var(--aqua-deep)] hover:underline"
                    >
                      Method
                    </Link>
                  </li>
                  <li>
                    <Link href="/about#author" className="inline-flex min-h-[44px] items-center hover:underline">
                      Author
                    </Link>
                  </li>
                  <li>
                    <Link
                      href="/about#roadmap"
                      className="inline-flex min-h-[44px] items-center text-sm text-[var(--ink)] underline-offset-4 hover:text-[var(--aqua-deep)] hover:underline"
                    >
                      Build notes
                    </Link>
                  </li>
                  <li>
                    <a
                      href={`${REPO_URL}/issues`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-[44px] items-center gap-1 text-sm text-[var(--ink)] underline-offset-4 hover:text-[var(--aqua-deep)] hover:underline"
                    >
                      <span>Report an issue</span>
                      <Icon name="externalLink" size={14} className="text-[var(--muted)]" />
                    </a>
                  </li>
                </ul>
              </div>
            </div>
        </div>

        <div className="mt-10 border-t border-[var(--hairline)] pt-6 text-xs leading-5 text-[var(--muted)]">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[var(--ink)]">
            <span>© 2026 Cao Thien An Nguyen</span>
            <Link
              href="/about#disclaimer"
              className="inline-flex min-h-[44px] items-center font-medium text-[var(--aqua-deep)] underline underline-offset-4"
            >
              Read full disclaimer
            </Link>
          </div>
          <p className="mt-3 max-w-[96ch]">
            Shrinkflation Detective is an independent educational and research project. Products,
            brands, retailers and figures on this preview are fictional sample data, apart from the
            clearly labeled opening story. Nothing here is financial, legal or purchasing advice, or
            an allegation about any real company. Forecasts are illustrative and may be wrong. Check
            real prices and package labels yourself. Not affiliated with or endorsed by any
            retailer, manufacturer or data provider.
          </p>
        </div>
      </div>
    </footer>
  );
}
