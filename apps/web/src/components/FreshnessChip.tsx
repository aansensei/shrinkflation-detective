"use client";

import { useI18n } from "@/i18n/context";
import { Icon, type IconName } from "@/components/Icon";
import type { FreshnessStatus } from "@/lib/types";

interface FreshnessChipProps {
  freshness: FreshnessStatus;
}

const CONFIG: Record<
  FreshnessStatus["status"],
  { icon: IconName; colorClass: string }
> = {
  ok: {
    icon: "check",
    colorClass: "text-[var(--aqua-deep)] border-[var(--hairline-strong)]",
  },
  sample: {
    icon: "info",
    colorClass: "text-[var(--aqua-deep)] border-[var(--hairline-strong)]",
  },
  stale: {
    icon: "clock",
    colorClass: "text-[var(--warn)] border-[var(--warn)]/40",
  },
  error: {
    icon: "alert",
    colorClass: "text-[var(--alert)] border-[var(--alert)]/40",
  },
};

export function FreshnessChip({ freshness }: FreshnessChipProps) {
  const meta = CONFIG[freshness.status];
  const { t, formatUtcTimestamp, locale } = useI18n();
  const shortDate = formatUtcTimestamp(freshness.as_of_utc);

  return (
    <span
      title={locale === "vi" && freshness.status === "sample" ? t("freshness.sampleMessage") : freshness.message}
      className={`inline-flex items-center gap-1.5 rounded-[2px] border bg-[var(--surface)] px-2.5 py-1 text-xs ${meta.colorClass}`}
    >
      <Icon name={meta.icon} size={16} />
      <span className="font-medium">{t(`freshness.${freshness.status}`)}</span>
      <span className="num text-[var(--muted)]">{shortDate}</span>
    </span>
  );
}
