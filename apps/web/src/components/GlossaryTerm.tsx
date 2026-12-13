"use client";

import { useI18n } from "@/i18n/context";
import { useEffect, useId, useRef, useState } from "react";

const GLOSSARY: Record<string, string> = {
  P10: "10th percentile forecast: expected lower bound (likely promotional floor) over the next 14 days.",
  P50: "50th percentile forecast: median expected unit price over the next 14 days.",
  P90: "90th percentile forecast. An observed price above P90 can be flagged for review; it is not proof of an anomaly or deception.",
  CQR: "Conformalized Quantile Regression adjusts quantile forecasts using a calibration set. Finite-sample marginal coverage depends on exchangeability and does not automatically apply to changing time series.",
  TreeSHAP: "Attributes a tree model's predicted unit price (relative to its baseline) across input features. Feature attribution describes model predictions only; it does not establish causal effects or prove what caused an observed price change.",
  SCD2: "Slowly Changing Dimension Type 2: stores versioned package sizes with valid_from and valid_to windows in PostgreSQL.",
  SFI: "Shrinkflation Index: share of evaluated SKU pairs in a category and month with a weight drop above 1 percent and non falling shelf price.",
  ODbL: "Open Database License: share-alike license used by Open Food Facts and Open Prices. The real-price workspace provides a dated snapshot with source attribution.",
};

interface GlossaryTermProps {
  term: keyof typeof GLOSSARY;
  label?: string;
}

/**
 * Interactive technical term definition supporting hover, focus, and tap/click
 * with Escape and outside-click dismissal for mobile accessibility.
 */
export function GlossaryTerm({ term, label }: GlossaryTermProps) {
  const { t, locale } = useI18n();
  const [pinned, setPinned] = useState(false);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const rootRef = useRef<HTMLSpanElement | null>(null);
  const pointerDownRef = useRef(false);
  const tooltipId = useId();

  const open = pinned || hovered || focused;

  useEffect(() => {
    if (!open) return;
    function closeAll() {
      setPinned(false);
      setHovered(false);
      setFocused(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        closeAll();
      }
    }
    function onPointerDown(event: PointerEvent) {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) {
        closeAll();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("pointerdown", onPointerDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("pointerdown", onPointerDown);
    };
  }, [open]);

  return (
    <span
      ref={rootRef}
      className="relative inline-block"
      onPointerEnter={(event) => {
        if (event.pointerType === "mouse") {
          setHovered(true);
        }
      }}
      onPointerLeave={(event) => {
        if (event.pointerType === "mouse") {
          setHovered(false);
        }
      }}
    >
      <button
        type="button"
        onPointerDown={() => {
          pointerDownRef.current = true;
        }}
        onClick={() => {
          pointerDownRef.current = false;
          setHovered(false);
          setFocused(false);
          setPinned((prev) => !prev);
        }}
        onFocus={() => {
          if (pointerDownRef.current) {
            pointerDownRef.current = false;
            return;
          }
          setFocused(true);
        }}
        onBlur={(event) => {
          if (!rootRef.current?.contains(event.relatedTarget as Node | null)) {
            setFocused(false);
          }
        }}
        className="inline-flex min-h-[44px] -my-2.5 items-center py-2.5 px-0.5 font-medium underline decoration-dotted underline-offset-4 cursor-help text-[var(--aqua-deep)] focus-visible:outline-2 focus-visible:outline-[var(--aqua-deep)]"
        aria-expanded={open}
        aria-controls={tooltipId}
      >
        {label ?? term}
      </button>
      {open ? (
        <span
          id={tooltipId}
          role="tooltip"
          className="absolute left-0 top-full z-40 mt-1 w-64 max-w-[min(17rem,calc(100vw-2rem))] rounded-[4px] border border-[var(--hairline-strong)] bg-[var(--surface)] p-3 text-left text-xs font-normal leading-relaxed text-[var(--ink)] shadow-sm"
        >
          <strong className="block text-[var(--aqua-deep)]">{term}</strong>
          <span className="mt-1 block text-[var(--muted)]">{locale === "vi" ? t(`glossary.${term}` as import("@/i18n/types").TranslationKey) : GLOSSARY[term]}</span>
        </span>
      ) : null}
    </span>
  );
}
