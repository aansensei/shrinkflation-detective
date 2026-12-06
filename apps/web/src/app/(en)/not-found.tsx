"use client";

import Link from "next/link";
import { OPEN_PALETTE_EVENT } from "@/components/CommandPalette";
import { Icon } from "@/components/Icon";

export default function NotFound() {
  return (
    <section className="mx-auto max-w-2xl py-10 sm:py-16">
      <div className="panel p-6 sm:p-10">
        <div className="flex flex-col items-start gap-6 sm:flex-row sm:items-center">
          <div className="shrink-0">
            <svg
              viewBox="0 0 120 120"
              width="104"
              height="104"
              role="img"
              aria-label="Empty specimen under a jeweller's loupe"
              className="block"
            >
              <rect
                x="14"
                y="18"
                width="68"
                height="84"
                rx="3"
                fill="var(--surface-2)"
                stroke="var(--aqua-deep)"
                strokeWidth="1.5"
                strokeDasharray="5 4"
              />
              <rect
                x="15"
                y="19"
                width="66"
                height="16"
                fill="var(--alert-fill)"
                opacity="0.22"
              />
              <text
                x="48"
                y="62"
                textAnchor="middle"
                fill="var(--muted)"
                fontSize="12"
                fontFamily="var(--font-mono), monospace"
              >
                404
              </text>
              <circle
                cx="66"
                cy="62"
                r="26"
                fill="var(--bg)"
                fillOpacity="0.72"
                stroke="var(--ink)"
                strokeWidth="3"
              />
              <circle
                cx="66"
                cy="62"
                r="23.5"
                fill="none"
                stroke="var(--aqua)"
                strokeWidth="1.75"
              />
              <line
                x1="85"
                y1="81"
                x2="106"
                y2="102"
                stroke="var(--ink)"
                strokeWidth="5"
                strokeLinecap="square"
              />
              <line
                x1="85"
                y1="81"
                x2="105"
                y2="101"
                stroke="var(--aqua)"
                strokeWidth="2.5"
                strokeLinecap="square"
              />
            </svg>
          </div>

          <div className="min-w-0">
            <p className="num text-xs uppercase tracking-wider text-[var(--aqua-deep)]">
              Error 404
            </p>
            <h1 className="font-serif mt-2 text-2xl font-semibold text-[var(--ink)] sm:text-3xl">
              Case file not found under the lens
            </h1>
            <p className="mt-3 max-w-[54ch] text-sm leading-6 text-[var(--muted)]">
              This route or SKU identifier is not in the active tray. Return to the
              opening story, inspect recorded price changes, or open another case with{" "}
              <kbd className="num rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)] px-1.5 py-0.5 text-xs text-[var(--aqua-deep)]">
                Ctrl+K
              </kbd>
              .
            </p>

            <div className="mt-6 flex flex-wrap items-center gap-3">
              <Link href="/" className="btn-flat btn-accent">
                <Icon name="arrowLeft" size={16} />
                <span>Back to Story</span>
              </Link>
              <Link href="/wall" className="btn-flat">
                <Icon name="table" size={16} />
                <span>Recorded price changes</span>
              </Link>
              <button
                type="button"
                onClick={() => window.dispatchEvent(new CustomEvent(OPEN_PALETTE_EVENT))}
                className="btn-flat"
              >
                <Icon name="search" size={16} />
                <span>Open a case</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
