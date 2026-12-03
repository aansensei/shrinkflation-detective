import { Icon, type IconName } from "@/components/Icon";
import type { FreshnessStatus } from "@/lib/types";

interface FreshnessChipProps {
  freshness: FreshnessStatus;
}

const CONFIG: Record<
  FreshnessStatus["status"],
  { icon: IconName; label: string; colorClass: string }
> = {
  ok: {
    icon: "check",
    label: "Fresh",
    colorClass: "text-[var(--aqua-deep)] border-[var(--hairline-strong)]",
  },
  sample: {
    icon: "info",
    label: "Sample seed",
    colorClass: "text-[var(--aqua-deep)] border-[var(--hairline-strong)]",
  },
  stale: {
    icon: "clock",
    label: "Stale data",
    colorClass: "text-[var(--warn)] border-[var(--warn)]/40",
  },
  error: {
    icon: "alert",
    label: "Feed error",
    colorClass: "text-[var(--alert)] border-[var(--alert)]/40",
  },
};

export function FreshnessChip({ freshness }: FreshnessChipProps) {
  const meta = CONFIG[freshness.status];
  const shortDate = freshness.as_of_utc.slice(0, 16).replace("T", " ") + " UTC";

  return (
    <span
      title={freshness.message}
      className={`inline-flex items-center gap-1.5 rounded-[2px] border bg-[var(--surface)] px-2.5 py-1 text-xs ${meta.colorClass}`}
    >
      <Icon name={meta.icon} size={16} />
      <span className="font-medium">{meta.label}</span>
      <span className="num text-[var(--muted)]">{shortDate}</span>
    </span>
  );
}
