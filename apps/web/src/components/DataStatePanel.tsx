"use client";

import { useI18n } from "@/i18n/context";
import { Icon } from "@/components/Icon";

interface DataStatePanelProps {
  state: "loading" | "empty" | "error" | "stale";
  title: string;
  description: string;
  onRetry?: () => void;
}

export function DataStatePanel({ state, title, description, onRetry }: DataStatePanelProps) {
  const { t } = useI18n();
  if (state === "loading") {
    return (
      <div className="panel p-6" role="status" aria-live="polite">
        <div className="flex items-center gap-2 text-sm font-medium text-[var(--aqua-deep)]">
          <Icon name="activity" size={16} />
          <span>{title}</span>
        </div>
        <p className="mt-2 text-xs text-[var(--muted)]">{description}</p>
        <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-3">
          <div className="h-8 rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)]" />
          <div className="h-8 rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)]" />
          <div className="h-8 rounded-[2px] border border-[var(--hairline)] bg-[var(--surface-2)]" />
        </div>
      </div>
    );
  }

  const iconName = state === "error" ? "alert" : state === "stale" ? "clock" : "info";
  const accentClass =
    state === "error"
      ? "text-[var(--alert)] border-[var(--alert)]/40"
      : state === "stale"
        ? "text-[var(--warn)] border-[var(--warn)]/40"
        : "text-[var(--aqua-deep)] border-[var(--hairline-strong)]";

  return (
    <div className={`panel p-5 ${accentClass}`} role={state === "error" ? "alert" : "status"}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <Icon name={iconName} size={20} className="mt-0.5 shrink-0" />
          <div>
            <p className="text-sm font-medium text-[var(--ink)]">{title}</p>
            <p className="mt-1 text-xs text-[var(--muted)]">{description}</p>
          </div>
        </div>
        {onRetry ? (
          <button type="button" onClick={onRetry} className="btn-flat">
            {t("state.retry")}
          </button>
        ) : null}
      </div>
    </div>
  );
}
