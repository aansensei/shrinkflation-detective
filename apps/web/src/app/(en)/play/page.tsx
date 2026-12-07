import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import Link from "next/link";
import { Icon } from "@/components/Icon";
import { SpotTheShrink } from "@/components/play/SpotTheShrink";
import { ThermalReceipt } from "@/components/play/ThermalReceipt";

export const metadata: Metadata = {
  alternates: buildLocaleAlternates("/play", "en"),
  title: "Spot the Shrink and Annual Receipt",
  description:
    "Learn to spot shrinking quantities with sourced historical cases, then explore a fictional annual-basket example.",
};

export default function PlayPage() {
  return (
    <div className="space-y-8">
      <header id="quiz" className="border-b border-[var(--hairline)] pb-6">
        <div className="inline-flex items-center gap-2 rounded-full border border-[var(--hairline)] bg-[var(--surface-2)] px-3 py-1 text-xs font-medium text-[var(--aqua-deep)]">
          <span>Interactive lab</span>
          <span className="text-[var(--muted)]">Game: sourced cases. Annual receipt: fictional example.</span>
        </div>
        <h1 className="font-serif mt-3 max-w-[26ch] text-[24px] font-semibold leading-[30px] tracking-[-0.02em] text-[var(--ink)] sm:text-[30px] sm:leading-[36px]">
          Can you spot the shrunken pack, and what does it cost you a year?
        </h1>
      </header>

      <SpotTheShrink />

      <ThermalReceipt />

      <nav
        aria-label="Next steps"
        className="flex flex-wrap items-center justify-between gap-4 border-t border-[var(--hairline)] pt-6"
      >
        <p className="text-sm text-[var(--muted)]">
          Continue to recorded public price histories or compare your own packages in Shopping tools.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <Link href="/about" className="btn-flat">
            <span>Read the method</span>
          </Link>
          <Link href="/wall" className="btn-flat btn-accent">
            <span>Open recorded price changes</span>
            <Icon name="arrowRight" size={16} />
          </Link>
        </div>
      </nav>
    </div>
  );
}
