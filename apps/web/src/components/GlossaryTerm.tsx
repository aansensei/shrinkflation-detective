"use client";

import { useState } from "react";

const GLOSSARY: Record<string, string> = {
  P10: "10th percentile forecast: expected lower bound (likely promotional floor) over the next 14 days.",
  P50: "50th percentile forecast: median expected unit price over the next 14 days.",
  P90: "90th percentile forecast: calibrated upper bound; observed prices above P90 trigger a Price Integrity Anomaly.",
  CQR: "Conformalized Quantile Regression: adjusts raw LightGBM quantiles on a holdout set to guarantee finite-sample coverage.",
  TreeSHAP: "Exact game-theoretic attribution for tree ensembles, splitting unit-price movement into macro, shrinkage, and repricing drivers.",
  SCD2: "Slowly Changing Dimension Type 2: stores versioned package sizes with valid_from and valid_to windows in PostgreSQL.",
  SFI: "Shrinkflation Index: share of evaluated SKU pairs in a category and month with a weight drop above 1 percent and non-falling shelf price.",
};

interface GlossaryTermProps {
  term: keyof typeof GLOSSARY;
  label?: string;
}

export function GlossaryTerm({ term, label }: GlossaryTermProps) {
  const [open, setOpen] = useState(false);

  return (
    <span className="relative inline-block">
      <button
        type="button"
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        className="underline decoration-dotted underline-offset-4 cursor-help text-[var(--accent)] focus-visible:outline-1 focus-visible:outline-[var(--accent)]"
        aria-describedby={`glossary-${term}`}
      >
        {label ?? term}
      </button>
      {open ? (
        <span
          id={`glossary-${term}`}
          role="tooltip"
          className="absolute left-0 top-full z-40 mt-1 w-64 rounded-[2px] border border-[var(--border-strong)] bg-[var(--bg)] p-2.5 text-left text-xs font-normal leading-relaxed text-[var(--text)]"
        >
          <strong className="block text-[var(--accent)]">{term}</strong>
          <span className="text-[var(--text-muted)]">{GLOSSARY[term]}</span>
        </span>
      ) : null}
    </span>
  );
}
