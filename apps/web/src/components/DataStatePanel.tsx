import { Icon } from "@/components/Icon";

interface DataStatePanelProps {
  state: "loading" | "empty" | "error" | "stale";
  title: string;
  description: string;
  onRetry?: () => void;
}

export function DataStatePanel({ state, title, description, onRetry }: DataStatePanelProps) {
  if (state === "loading") {
    return (
      <div className="panel p-6" role="status" aria-live="polite">
        <div className="flex items-center gap-2 text-sm text-[var(--accent)]">
          <Icon name="activity" size={16} />
          <span>{title}</span>
        </div>
        <p className="mt-2 text-xs text-[var(--text-muted)]">{description}</p>
        <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-3">
          <div className="h-8 rounded-[2px] border border-[var(--border)] bg-[var(--bg)]" />
          <div className="h-8 rounded-[2px] border border-[var(--border)] bg-[var(--bg)]" />
          <div className="h-8 rounded-[2px] border border-[var(--border)] bg-[var(--bg)]" />
        </div>
      </div>
    );
  }

  const iconName = state === "error" ? "alert" : state === "stale" ? "clock" : "info";
  const accentClass =
    state === "error"
      ? "text-[var(--alert)] border-[var(--alert)]/40"
      : state === "stale"
        ? "text-[#F6AD55] border-[#F6AD55]/40"
        : "text-[var(--accent)] border-[var(--border)]";

  return (
    <div className={`panel p-5 ${accentClass}`} role={state === "error" ? "alert" : "status"}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <Icon name={iconName} size={20} className="shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-medium text-[var(--text)]">{title}</p>
            <p className="mt-1 text-xs text-[var(--text-muted)]">{description}</p>
          </div>
        </div>
        {onRetry ? (
          <button type="button" onClick={onRetry} className="btn-flat">
            Retry
          </button>
        ) : null}
      </div>
    </div>
  );
}
